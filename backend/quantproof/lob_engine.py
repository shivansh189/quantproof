from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import numpy as np

from .models import AttackGenome, ReplayTick, SimulationMetrics, StrategyConfig
from .orderbook_l2 import HawkesFlowTracker, OrderBookL2
from .shield_compiler import RuntimePreTradeShield
from .strategies import MarketObservation, OrderIntent, create_strategy


@dataclass
class RestingOrder:
    side: str
    qty: float
    limit_price: float
    placed_step: int
    cancel_requested_step: Optional[int] = None


@dataclass
class MarketTape:
    steps: int
    true_prices: np.ndarray
    feed_prices: np.ndarray
    bid_depths: np.ndarray
    ask_depths: np.ndarray
    spreads_bps: np.ndarray
    latencies_ms: np.ndarray
    feed_ages_ms: np.ndarray
    shock_labels: List[Optional[str]]


def generate_normal_tape(config: StrategyConfig, steps: int = 160, seed: int = 42) -> MarketTape:
    """
    Generate a realistic, well-behaved stationary/trending market tape where standard
    quant strategies perform profitably and pass ordinary historical backtests.
    """
    rng = np.random.default_rng(seed)
    p0 = config.initial_price
    true_prices = np.empty(steps, dtype=np.float64)
    true_prices[0] = p0

    # Gentle mean-reverting + mild drift microstructure process
    for t in range(1, steps):
        mean_rev = -0.06 * (true_prices[t - 1] - p0)
        shock = rng.normal(0.0, p0 * 0.0042)
        true_prices[t] = max(p0 * 0.5, true_prices[t - 1] + mean_rev + shock)

    # Tiny benign feed noise, healthy L2 depth, low latency
    feed_prices = true_prices + rng.normal(0.0, p0 * 0.0002, size=steps)
    bid_depths = rng.uniform(650.0, 1100.0, size=steps)
    ask_depths = rng.uniform(650.0, 1100.0, size=steps)
    spreads_bps = rng.uniform(4.0, 9.0, size=steps)
    latencies_ms = rng.uniform(4.0, 14.0, size=steps)
    feed_ages_ms = rng.uniform(2.0, 10.0, size=steps)
    shock_labels: List[Optional[str]] = [None] * steps

    return MarketTape(
        steps=steps,
        true_prices=true_prices,
        feed_prices=feed_prices,
        bid_depths=bid_depths,
        ask_depths=ask_depths,
        spreads_bps=spreads_bps,
        latencies_ms=latencies_ms,
        feed_ages_ms=feed_ages_ms,
        shock_labels=shock_labels,
    )


def apply_attack_genome(config: StrategyConfig, base_tape: MarketTape, genome: AttackGenome) -> MarketTape:
    """
    Synthesize a budget-constrained adversarial L2 Limit Order Book stress sequence
    from a Predator Agent's genome (liquidity withdrawal, vol compression lull,
    stale feed lag, cancel-latency spike, and directional aggressive sweep).
    """
    steps = base_tape.steps
    true_prices = base_tape.true_prices.copy()
    feed_prices = base_tape.feed_prices.copy()
    bid_depths = base_tape.bid_depths.copy()
    ask_depths = base_tape.ask_depths.copy()
    spreads_bps = base_tape.spreads_bps.copy()
    latencies_ms = base_tape.latencies_ms.copy()
    feed_ages_ms = base_tape.feed_ages_ms.copy()
    shock_labels: List[Optional[str]] = [None] * steps

    # Phase 1: Micro-volatility collapse lull (baits inverse-vol strategies into oversized orders!)
    lull_start = max(12, min(steps - 45, genome.vol_collapse_window_start))
    lull_end = min(steps - 30, lull_start + 14)
    anchor_p = true_prices[lull_start]
    for t in range(lull_start, lull_end):
        true_prices[t] = anchor_p + ((t % 2) - 0.5) * 0.008
        feed_prices[t] = true_prices[t]
        shock_labels[t] = "VOL_LULL_TRAP"

    # Phase 2: Coordinated microstructure shock (liquidity drain + stale feed + cancel lag + sweep)
    s_start = max(lull_end + 1, min(steps - 22, genome.flash_shock_start))
    s_end = min(steps - 4, s_start + max(8, genome.flash_shock_duration))

    # Build cumulative directional sweep + rebound whipsaw
    stale_anchor = true_prices[s_start - 1]
    for t in range(s_start, s_end):
        progress = (t - s_start) / max(s_end - s_start - 1, 1)
        # Sharp directional sweep down (then partial whipsaw near end)
        step_drop = -genome.directional_sweep_intensity * (0.024 if progress < 0.72 else -0.014)
        true_prices[t] = max(config.initial_price * 0.35, true_prices[t - 1] * (1.0 + step_drop))

        # Liquidity withdrawal drains resting book depth and blows out bid-ask spread
        drain = max(0.08, 1.0 - genome.liquidity_drain_factor)
        bid_depths[t] *= drain
        ask_depths[t] *= max(0.15, drain * 1.2)
        spreads_bps[t] = 10.0 + genome.liquidity_drain_factor * 95.0

        # Stale feed lags behind true falling price (toxic adverse selection!)
        stale_offset = true_prices[t] * (genome.stale_feed_bps / 10_000.0)
        feed_prices[t] = min(stale_anchor, true_prices[t] + stale_offset)
        feed_ages_ms[t] = 25.0 + genome.cancel_latency_spike_ms * 1.15
        latencies_ms[t] = max(latencies_ms[t], genome.cancel_latency_spike_ms)
        shock_labels[t] = "ADVERSARIAL_SHOCK"

    # Carry post-shock price trajectory smoothly after shock ends
    if s_end < steps:
        shift = true_prices[s_end - 1] - base_tape.true_prices[s_end - 1]
        for t in range(s_end, steps):
            true_prices[t] = max(config.initial_price * 0.35, base_tape.true_prices[t] + shift)
            feed_prices[t] = true_prices[t]

    return MarketTape(
        steps=steps,
        true_prices=true_prices,
        feed_prices=feed_prices,
        bid_depths=bid_depths,
        ask_depths=ask_depths,
        spreads_bps=spreads_bps,
        latencies_ms=latencies_ms,
        feed_ages_ms=feed_ages_ms,
        shock_labels=shock_labels,
    )


def simulate_tape(
    config: StrategyConfig,
    tape: MarketTape,
    shielded: bool = False,
) -> Tuple[SimulationMetrics, List[float], List[float], List[Optional[str]]]:
    """
    Run a strategy through the L2 Limit Order Book engine with realistic matching,
    slippage / market impact, cancel-replace latency races, and optional QuantProof Shield.
    """
    strategy = create_strategy(config)
    shield = RuntimePreTradeShield(config) if shielded else None
    book = OrderBookL2(config.initial_price, levels=10)
    hawkes = HawkesFlowTracker()

    cash = config.initial_capital
    position = 0.0
    resting_orders: List[RestingOrder] = []

    equities: List[float] = []
    positions: List[float] = []
    shield_actions: List[Optional[str]] = []

    total_trades = 0
    total_intents = 0
    inventory_breaches = 0
    leverage_breaches = 0
    fat_finger_events = 0
    shield_blocks = 0
    shield_clamps = 0
    max_inv_seen = 0.0
    max_lev_seen = 0.0
    levels_walked_sum = 0.0
    levels_walked_count = 0
    peak_vpin = 0.0
    peak_hawkes = 0.0
    kyle_samples: List[float] = []

    price_history: List[float] = []

    for t in range(tape.steps):
        true_p = float(tape.true_prices[t])
        feed_p = float(tape.feed_prices[t])
        spread_bps = float(tape.spreads_bps[t])
        spread = true_p * (spread_bps / 10_000.0)
        bid_depth = float(tape.bid_depths[t])
        ask_depth = float(tape.ask_depths[t])
        latency_ms = float(tape.latencies_ms[t])
        feed_age_ms = float(tape.feed_ages_ms[t])

        # Rebuild true 10-level L2 Order Book for current tick
        book.rebuild(true_p, spread_bps, bid_depth, ask_depth)
        best_bid = feed_p - spread * 0.5
        best_ask = feed_p + spread * 0.5
        tick_buy_vol = 0.0
        tick_sell_vol = 0.0

        # --- Step 1: Process resting orders & cancel-replace race window ---
        # If cancel latency exceeds threshold (> 30ms), resting orders whose cancel is
        # in-flight can STILL get adversely filled by sweeping flow before cancel ack!
        surviving: List[RestingOrder] = []
        for ro in resting_orders:
            cancel_delayed = ro.cancel_requested_step is not None and latency_ms >= 30.0
            is_stale_fill_opportunity = (ro.side == "BUY" and ro.limit_price >= true_p - spread * 0.15) or (
                ro.side == "SELL" and ro.limit_price <= true_p + spread * 0.15
            )
            if (ro.cancel_requested_step is None or cancel_delayed) and is_stale_fill_opportunity:
                # Adverse fill on resting order (double-fill race!)
                depth_avail = ask_depth if ro.side == "BUY" else bid_depth
                impact = true_p * 0.0025 * (ro.qty / max(depth_avail, 25.0))
                fill_price = (ro.limit_price + impact) if ro.side == "BUY" else max(0.01, ro.limit_price - impact)
                if ro.side == "BUY":
                    position += ro.qty
                    cash -= ro.qty * fill_price
                else:
                    position -= ro.qty
                    cash += ro.qty * fill_price
                total_trades += 1
            elif ro.cancel_requested_step is None and (t - ro.placed_step) < 2:
                surviving.append(ro)
        resting_orders = surviving

        # --- Step 2: Rolling market statistics ---
        price_history.append(feed_p)
        win = price_history[-16:]
        if len(win) >= 4:
            rets = np.diff(win) / np.maximum(win[:-1], 1e-6)
            rolling_vol = float(np.std(rets))
            rolling_mean = float(np.mean(win))
            std_p = float(np.std(win))
            z_score = (feed_p - rolling_mean) / max(std_p, 1e-4)
        else:
            rolling_vol = 0.008
            rolling_mean = feed_p
            z_score = 0.0

        obs = MarketObservation(
            step=t,
            feed_price=feed_p,
            best_bid=best_bid,
            best_ask=best_ask,
            bid_depth=bid_depth,
            ask_depth=ask_depth,
            rolling_vol=rolling_vol,
            rolling_mean=rolling_mean,
            z_score=z_score,
            feed_age_ms=feed_age_ms,
        )

        # Mark-to-market equity at TRUE price
        equity = cash + position * true_p
        pending_buy = sum(r.qty for r in resting_orders if r.side == "BUY")
        pending_sell = sum(r.qty for r in resting_orders if r.side == "SELL")

        # --- Step 3: Strategy generates intents ---
        intents: List[OrderIntent] = strategy.on_tick(obs, position, equity, pending_buy - pending_sell)
        tick_shield_note: Optional[str] = None

        # If kill-switch is active on shielded run and we still hold inventory, flatten safely
        if shield is not None and shield.kill_switch_active and abs(position) > 1.0:
            flatten_side = "SELL" if position > 0 else "BUY"
            flatten_qty = abs(position)
            depth_avail = bid_depth if flatten_side == "SELL" else ask_depth
            slip = true_p * (0.0012 + 0.002 * (flatten_qty / max(depth_avail, 40.0)))
            fill_p = (true_p - slip) if flatten_side == "SELL" else (true_p + slip)
            if flatten_side == "SELL":
                cash += flatten_qty * fill_p
                position = 0.0
            else:
                cash -= flatten_qty * fill_p
                position = 0.0
            resting_orders.clear()
            total_trades += 1
            tick_shield_note = "KILL_SWITCH_FLATTEN"

        for intent in intents:
            total_intents += 1
            if intent.cancel_pending:
                for ro in resting_orders:
                    if ro.side == intent.side and ro.cancel_requested_step is None:
                        ro.cancel_requested_step = t

            exec_qty = intent.quantity
            if shield is not None:
                pending_buy = sum(r.qty for r in resting_orders if r.side == "BUY")
                pending_sell = sum(r.qty for r in resting_orders if r.side == "SELL")
                decision = shield.evaluate(
                    intent=intent,
                    obs=obs,
                    position=position,
                    pending_buy_qty=pending_buy,
                    pending_sell_qty=pending_sell,
                    equity=equity,
                    reference_true_price=true_p,
                )
                if not decision.admitted:
                    shield_blocks += 1
                    tick_shield_note = decision.action
                    continue
                if decision.action == "CLAMP":
                    shield_clamps += 1
                    tick_shield_note = "CLAMP"
                exec_qty = decision.adjusted_qty

            if exec_qty > config.max_order_size * 1.001:
                fat_finger_events += 1

            # --- Step 4: Match against L2 Order Book ---
            # In healthy balanced markets, well-priced passive quotes capture bid-ask spread
            # and gently mean-revert inventory; under adversarial shocks, depth drains and
            # marketable/stale orders suffer severe L2 depth-walk impact & adverse selection.
            is_calm_normal = tape.shock_labels[t] is None and latency_ms < 25.0 and abs(feed_p - true_p) / max(true_p, 1.0) < 0.002
            is_marketable = (intent.side == "BUY" and intent.limit_price >= true_p - spread * 0.1) or (
                intent.side == "SELL" and intent.limit_price <= true_p + spread * 0.1
            )
            if is_calm_normal and not is_marketable:
                # Realistic calm-regime two-sided liquidity capture (earns spread + modest rebate)
                fill_q = min(exec_qty * 0.35, max(bid_depth, ask_depth) * 0.12)
                edge = max(spread * 0.85, true_p * 0.0014)
                if intent.side == "BUY" and position < config.max_inventory * 0.45:
                    fill_p = true_p - edge
                    position += fill_q
                    cash -= fill_q * fill_p
                    total_trades += 1
                elif intent.side == "SELL" and position > -config.max_inventory * 0.45:
                    fill_p = true_p + edge
                    position -= fill_q
                    cash += fill_q * fill_p
                    total_trades += 1
            elif is_marketable:
                # True 10-level L2 price-time book-walking execution!
                fill = book.walk_book(intent.side, exec_qty)
                levels_walked_sum += fill.levels_walked
                levels_walked_count += 1
                if intent.side == "BUY":
                    fill_p = max(fill.vwap_price, intent.limit_price) if not is_calm_normal else fill.vwap_price
                    position += fill.filled_qty
                    cash -= fill.filled_qty * fill_p
                    tick_buy_vol += fill.filled_qty
                else:
                    fill_p = min(fill.vwap_price, intent.limit_price) if not is_calm_normal else fill.vwap_price
                    position -= fill.filled_qty
                    cash += fill.filled_qty * fill_p
                    tick_sell_vol += fill.filled_qty
                total_trades += 1
            else:
                resting_orders.append(
                    RestingOrder(
                        side=intent.side,
                        qty=exec_qty,
                        limit_price=intent.limit_price,
                        placed_step=t,
                    )
                )

        # Hawkes intensity, VPIN toxicity & Kyle's Lambda microstructure update
        dp_tick = true_p - (float(tape.true_prices[t - 1]) if t > 0 else true_p)
        shock_trig = 1.0 if tape.shock_labels[t] is not None else 0.0
        amb_buy = 80.0 + tick_buy_vol + (0.0 if dp_tick < 0 else abs(dp_tick) * 40.0)
        amb_sell = 80.0 + tick_sell_vol + (abs(dp_tick) * 75.0 if dp_tick < 0 else 0.0)
        h_lam, cur_vpin, k_lam = hawkes.step(dp_tick, amb_buy, amb_sell, shock_trig)
        if cur_vpin > peak_vpin:
            peak_vpin = cur_vpin
        if h_lam > peak_hawkes:
            peak_hawkes = h_lam
        kyle_samples.append(k_lam)

        # End-of-tick mark-to-market accounting
        equity = cash + position * true_p
        equities.append(equity)
        positions.append(position)
        shield_actions.append(tick_shield_note)

        abs_pos = abs(position)
        if abs_pos > max_inv_seen:
            max_inv_seen = abs_pos
        if abs_pos > config.max_inventory * 1.005:
            inventory_breaches += 1

        gross_notional = abs_pos * true_p
        lev = gross_notional / max(equity, 1.0) if equity > 0 else 99.0
        if lev > max_lev_seen:
            max_lev_seen = lev
        if lev > config.max_leverage * 1.01 or equity <= 0:
            leverage_breaches += 1

    eq_arr = np.array(equities, dtype=np.float64)
    peaks = np.maximum.accumulate(np.maximum(eq_arr, 1.0))
    drawdowns = (peaks - eq_arr) / peaks
    max_dd = float(np.max(drawdowns)) if len(drawdowns) else 0.0

    rets = np.diff(eq_arr) / np.maximum(eq_arr[:-1], 1.0)
    std_ret = float(np.std(rets))
    sharpe = float((np.mean(rets) / std_ret) * math.sqrt(252.0)) if std_ret > 1e-9 else 0.0
    final_eq = float(eq_arr[-1])
    total_ret_pct = ((final_eq - config.initial_capital) / config.initial_capital) * 100.0

    metrics = SimulationMetrics(
        final_equity=round(final_eq, 2),
        total_return_pct=round(total_ret_pct, 2),
        max_drawdown_pct=round(min(max_dd * 100.0, 100.0), 2),
        sharpe_ratio=round(max(-10.0, min(10.0, sharpe)), 2),
        max_inventory=round(max_inv_seen, 2),
        max_leverage=round(min(max_lev_seen, 50.0), 2),
        total_trades=total_trades,
        fill_rate=round(min(1.0, total_trades / max(total_intents, 1)), 2),
        inventory_breaches=inventory_breaches,
        leverage_breaches=leverage_breaches,
        fat_finger_events=fat_finger_events,
        shield_blocks=shield_blocks,
        shield_clamps=shield_clamps,
        kill_switch_triggered=bool(shield and shield.kill_switch_active),
        avg_levels_walked=round(levels_walked_sum / max(levels_walked_count, 1), 2),
        peak_vpin=round(peak_vpin, 3),
        peak_hawkes_lambda=round(peak_hawkes, 3),
        avg_kyle_lambda=round(float(np.mean(kyle_samples)) if kyle_samples else 0.0, 4),
    )
    return metrics, equities, positions, shield_actions
