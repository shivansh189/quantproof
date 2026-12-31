from __future__ import annotations

from typing import Dict, List, Tuple
import numpy as np

from .lob_engine import apply_attack_genome, generate_normal_tape, simulate_tape
from .models import (
    AttackGenome,
    FuzzReport,
    GenerationProgress,
    ReplayTick,
    StrategyConfig,
)
from .quant_analytics import compute_overfitting_audit


def _genome_from_vec(vec: np.ndarray, steps: int) -> AttackGenome:
    liq_drain = float(np.clip(vec[0], 0.15, 0.90))
    stale_bps = float(np.clip(vec[1], 30.0, 320.0))
    cancel_lat = float(np.clip(vec[2], 25.0, 220.0))
    sweep_int = float(np.clip(vec[3], 0.35, 1.45))
    lull_start = int(np.clip(round(vec[4]), 16, steps - 52))
    shock_start = int(np.clip(round(vec[5]), lull_start + 15, steps - 24))
    shock_dur = int(np.clip(round(vec[6]), 10, 24))

    # Attack cost score penalizes unrealistic extreme shocks so the Predator Agent
    # discovers the CHEAPEST plausible legal market sequence that breaks the bot.
    cost = (
        0.28 * (liq_drain / 0.90)
        + 0.24 * (stale_bps / 320.0)
        + 0.18 * (cancel_lat / 220.0)
        + 0.30 * (sweep_int / 1.45)
    )
    return AttackGenome(
        liquidity_drain_factor=round(liq_drain, 3),
        stale_feed_bps=round(stale_bps, 1),
        cancel_latency_spike_ms=round(cancel_lat, 1),
        directional_sweep_intensity=round(sweep_int, 3),
        vol_collapse_window_start=lull_start,
        flash_shock_start=shock_start,
        flash_shock_duration=shock_dur,
        attack_cost_score=round(float(cost), 3),
    )


def _evaluate_attack_fitness(
    config: StrategyConfig,
    base_tape,
    vec: np.ndarray,
) -> Tuple[float, float, AttackGenome]:
    genome = _genome_from_vec(vec, base_tape.steps)
    attack_tape = apply_attack_genome(config, base_tape, genome)
    metrics, _, _, _ = simulate_tape(config, attack_tape, shielded=False)

    # Raw damage combines drawdown, inventory/leverage rule breaches, and fat-finger hits
    damage = (
        metrics.max_drawdown_pct * 1.15
        + min(25.0, metrics.inventory_breaches * 0.7)
        + min(25.0, metrics.leverage_breaches * 0.85)
        + min(15.0, metrics.fat_finger_events * 1.2)
    )
    # Multi-objective fitness: high damage per unit attack realism cost
    fitness = damage - 14.0 * genome.attack_cost_score
    return float(fitness), float(damage), genome


def run_adversarial_fuzzer(
    config: StrategyConfig,
    generations: int = 8,
    population_size: int = 12,
    seed: int = 2027,
) -> FuzzReport:
    """
    Evolutionary Adversarial Microstructure Fuzzer ('Predator Agent').
    1) Benchmarks the strategy in a healthy Normal Market (shows why standard backtests miss bugs).
    2) Evolves budget-constrained L2 order-book attack genomes to maximize strategy destruction.
    3) Replays the winning attack against BOTH the Unshielded strategy and QuantProof-Shielded strategy.
    """
    rng = np.random.default_rng(seed)
    base_tape = generate_normal_tape(config, steps=150, seed=42)
    normal_metrics, normal_eq, _, _ = simulate_tape(config, base_tape, shielded=False)

    # Initialize population of candidate attack genomes
    low = np.array([0.20, 40.0, 30.0, 0.45, 18.0, 40.0, 10.0], dtype=np.float64)
    high = np.array([0.88, 300.0, 200.0, 1.40, 75.0, 115.0, 22.0], dtype=np.float64)
    pop = rng.uniform(low, high, size=(population_size, len(low)))

    gen_history: List[GenerationProgress] = []
    best_fitness = -1e9
    best_damage = 0.0
    best_genome = _genome_from_vec(pop[0], base_tape.steps)

    for g in range(generations):
        scored: List[Tuple[float, float, AttackGenome, np.ndarray]] = []
        for idx in range(population_size):
            fit, dmg, genome = _evaluate_attack_fitness(config, base_tape, pop[idx])
            scored.append((fit, dmg, genome, pop[idx]))
            if fit > best_fitness:
                best_fitness = fit
                best_damage = dmg
                best_genome = genome

        scored.sort(key=lambda x: x[0], reverse=True)
        mean_dmg = float(np.mean([x[1] for x in scored]))
        gen_history.append(
            GenerationProgress(
                generation=g + 1,
                best_damage=round(min(100.0, scored[0][1]), 2),
                mean_damage=round(min(100.0, mean_dmg), 2),
                attack_cost=scored[0][2].attack_cost_score,
            )
        )

        # Elitism + Gaussian mutation + crossover for next generation
        elites = [x[3] for x in scored[:4]]
        next_pop = list(elites)
        scale = (high - low) * (0.22 * (0.86 ** g))
        while len(next_pop) < population_size:
            p1 = elites[int(rng.integers(0, len(elites)))]
            p2 = elites[int(rng.integers(0, len(elites)))]
            alpha = rng.uniform(0.2, 0.8, size=len(low))
            child = alpha * p1 + (1.0 - alpha) * p2 + rng.normal(0.0, scale)
            next_pop.append(np.clip(child, low, high))
        pop = np.array(next_pop)

    # Final side-by-side replay of the worst discovered attack: Unshielded vs. QuantProof Shielded
    attack_tape = apply_attack_genome(config, base_tape, best_genome)
    unshielded_metrics, un_eq, un_pos, _ = simulate_tape(config, attack_tape, shielded=False)
    shielded_metrics, sh_eq, sh_pos, sh_actions = simulate_tape(config, attack_tape, shielded=True)

    # Adversarial Fragility Score (0-100): higher = more fragile strategy under realistic attack
    fragility = min(
        99.0,
        max(
            5.0,
            unshielded_metrics.max_drawdown_pct * 1.15
            + min(18.0, unshielded_metrics.inventory_breaches * 0.6)
            + min(18.0, unshielded_metrics.leverage_breaches * 0.7)
            + min(10.0, unshielded_metrics.fat_finger_events * 1.0),
        ),
    )

    replay_ticks: List[ReplayTick] = []
    for t in range(attack_tape.steps):
        replay_ticks.append(
            ReplayTick(
                step=t,
                true_price=round(float(attack_tape.true_prices[t]), 2),
                feed_price=round(float(attack_tape.feed_prices[t]), 2),
                bid_depth=round(float(attack_tape.bid_depths[t]), 1),
                ask_depth=round(float(attack_tape.ask_depths[t]), 1),
                spread_bps=round(float(attack_tape.spreads_bps[t]), 1),
                latency_ms=round(float(attack_tape.latencies_ms[t]), 1),
                unshielded_equity=round(float(un_eq[t]), 2),
                unshielded_position=round(float(un_pos[t]), 2),
                shielded_equity=round(float(sh_eq[t]), 2),
                shielded_position=round(float(sh_pos[t]), 2),
                shock_event=attack_tape.shock_labels[t],
                shield_action=sh_actions[t],
            )
        )

    normal_curve: List[Dict[str, float]] = [
        {"step": float(t), "equity": round(float(normal_eq[t]), 2), "price": round(float(base_tape.true_prices[t]), 2)}
        for t in range(base_tape.steps)
    ]

    equity_saved = round(shielded_metrics.final_equity - unshielded_metrics.final_equity, 2)
    dd_reduction = round(max(0.0, unshielded_metrics.max_drawdown_pct - shielded_metrics.max_drawdown_pct), 2)

    overfit = compute_overfitting_audit(normal_eq, num_trials=24)

    return FuzzReport(
        strategy_type=config.strategy_type,
        fragility_score=round(fragility, 1),
        normal_metrics=normal_metrics,
        unshielded_attack_metrics=unshielded_metrics,
        shielded_attack_metrics=shielded_metrics,
        equity_saved_usd=equity_saved,
        drawdown_reduction_pct=dd_reduction,
        best_attack=best_genome,
        generations=gen_history,
        replay_ticks=replay_ticks,
        normal_equity_curve=normal_curve,
        overfitting_audit=overfit,
    )
