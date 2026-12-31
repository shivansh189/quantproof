from __future__ import annotations

import time
from typing import Any, Dict, List, Tuple
import z3

from .models import (
    InvariantResult,
    InvariantStatus,
    StrategyConfig,
    VerificationReport,
)


def _z3_val(model: z3.ModelRef, expr: z3.ExprRef, decimals: int = 4) -> Any:
    val = model.eval(expr, model_completion=True)
    if z3.is_true(val):
        return True
    if z3.is_false(val):
        return False
    if z3.is_rational_value(val):
        num = val.numerator_as_long()
        den = val.denominator_as_long()
        return round(num / den, decimals)
    if z3.is_int_value(val):
        return val.as_long()
    return str(val)


def _z3_abs(x: z3.ArithRef) -> z3.ArithRef:
    return z3.If(x >= 0, x, -x)


def _verify_cancel_replace_race(cfg: StrategyConfig) -> InvariantResult:
    """
    Invariant 1: Atomic Inventory Cap under Cancel-Replace Race Conditions.
    Models the classic HFT / Knight-Capital failure mode where a strategy checks only
    current reported position while an older resting order's cancel is still in-flight.
    """
    t0 = time.perf_counter()
    Q_max = z3.RealVal(cfg.max_inventory)

    def build_solver(shielded: bool) -> Tuple[z3.Solver, Dict[str, z3.ExprRef]]:
        s = z3.Solver()
        pos_0 = z3.Real("pos_0")
        inflight_buy = z3.Real("inflight_buy")
        new_order = z3.Real("new_order")
        cancel_latency_ms = z3.Real("cancel_latency_ms")
        race_double_fill = z3.Bool("race_double_fill")
        pos_final = z3.Real("pos_final")

        # Reachable pre-trade state bounds
        s.add(pos_0 >= -Q_max, pos_0 <= Q_max)
        s.add(inflight_buy >= 0, inflight_buy <= z3.RealVal(cfg.max_order_size))
        s.add(new_order >= 0, new_order <= z3.RealVal(cfg.max_order_size))
        s.add(cancel_latency_ms >= 0, cancel_latency_ms <= z3.RealVal(max(cfg.cancel_latency_ms * 2.0, 20.0)))
        # Double-fill race is physically reachable whenever cancel latency > 0 and an order is in-flight
        s.add(z3.Implies(race_double_fill, z3.And(cancel_latency_ms > 0, inflight_buy > 0)))

        if not shielded:
            # BUG: Unshielded strategy optimistically assumes cancel succeeds and ignores inflight_buy
            s.add(pos_0 + new_order <= Q_max)
            s.add(pos_final == z3.If(race_double_fill, pos_0 + inflight_buy + new_order, pos_0 + new_order))
        else:
            # Inductive pre-state: shield has maintained |pos_0 + inflight_buy| <= Q_max since t=0
            s.add(pos_0 + inflight_buy <= Q_max)
            # QUANTPROOF SHIELD: Pessimistic atomic exposure accounting (counts inflight_buy as filled!)
            admitted_order = z3.If(
                pos_0 + inflight_buy + new_order <= Q_max,
                new_order,
                z3.If(Q_max - (pos_0 + inflight_buy) > 0, Q_max - (pos_0 + inflight_buy), z3.RealVal(0)),
            )
            s.add(pos_final == z3.If(race_double_fill, pos_0 + inflight_buy + admitted_order, pos_0 + admitted_order))

        # Safety property negation: can final position breach Q_max?
        s.add(_z3_abs(pos_final) > Q_max)
        return s, {
            "pos_0": pos_0,
            "inflight_buy": inflight_buy,
            "new_order": new_order,
            "cancel_latency_ms": cancel_latency_ms,
            "race_double_fill": race_double_fill,
            "pos_final": pos_final,
        }

    s_un, v_un = build_solver(shielded=False)
    res_un = s_un.check()
    smt_cert = s_un.to_smt2()

    counterexample = None
    steps: List[Dict[str, Any]] = []
    if res_un == z3.sat:
        m = s_un.model()
        counterexample = {k: _z3_val(m, expr) for k, expr in v_un.items()}
        steps = [
            {
                "step": "t=0 (Pre-Trade)",
                "detail": f"Reported position = {counterexample['pos_0']} sh, in-flight resting buy = {counterexample['inflight_buy']} sh (cancel latency {counterexample['cancel_latency_ms']} ms).",
            },
            {
                "step": "t=1 (Race Window)",
                "detail": f"Strategy optimistically submits replacement buy of {counterexample['new_order']} sh assuming cancel succeeded.",
            },
            {
                "step": "t=2 (Double-Fill Breach)",
                "detail": f"Exchange fills resting order before cancel arrives + fills replacement -> net position = {counterexample['pos_final']} sh > cap {cfg.max_inventory} sh.",
            },
        ]

    s_sh, _ = build_solver(shielded=True)
    res_sh = s_sh.check()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    return InvariantResult(
        id="cancel_replace_race",
        name="Atomic Inventory Cap (Cancel-Replace Race)",
        category="Concurrency & Execution Safety",
        mathematical_spec=f"∀ t, latency ≥ 0: |q_t + q_inflight + q_new| ≤ {cfg.max_inventory:.0f} sh",
        unshielded_status=InvariantStatus.VIOLATION_FOUND if res_un == z3.sat else InvariantStatus.PROVEN_SAFE,
        shielded_status=InvariantStatus.PROVEN_SAFE if res_sh == z3.unsat else InvariantStatus.VIOLATION_FOUND,
        solve_time_ms=round(elapsed_ms, 2),
        severity="CRITICAL",
        summary=(
            "Z3 discovered an exact cancel-replace race interleaving that breaches the inventory ceiling."
            if res_un == z3.sat
            else "No cancel-replace race reachable."
        ),
        counterexample=counterexample,
        counterexample_steps=steps,
        smtlib2=smt_cert,
    )


def _verify_vol_singularity_fat_finger(cfg: StrategyConfig) -> InvariantResult:
    """
    Invariant 2: Hard Single-Order Fat-Finger Cap under Volatility Collapse.
    Models inverse-volatility position sizing exploding when realized sigma collapses
    during a quiet tape or repeated stale ticks.
    """
    t0 = time.perf_counter()
    S_max = z3.RealVal(cfg.max_order_size)
    E_0 = z3.RealVal(cfg.initial_capital)
    P_ref = z3.RealVal(cfg.initial_price)

    def build_solver(shielded: bool) -> Tuple[z3.Solver, Dict[str, z3.ExprRef]]:
        s = z3.Solver()
        sigma = z3.Real("rolling_sigma")
        price = z3.Real("price")
        raw_qty = z3.Real("raw_order_qty")
        final_qty = z3.Real("admitted_order_qty")

        # Realistic market bounds: volatility can drop as low as 0.0005 during flat tape
        s.add(sigma >= z3.RealVal(0.0005), sigma <= z3.RealVal(0.08))
        s.add(price >= P_ref * z3.RealVal(0.75), price <= P_ref * z3.RealVal(1.25))

        # Inverse-volatility sizing relation: raw_qty * sigma * price == target_risk_dollars
        # Using multiplicative form keeps Z3 solving exact and instantaneous!
        target_risk = E_0 * z3.RealVal(0.015)
        s.add(raw_qty >= 0)
        s.add(raw_qty * sigma * price == target_risk)

        if not shielded:
            s.add(final_qty == raw_qty)
        else:
            # QUANTPROOF SHIELD: Floor sigma AND hard-clamp admitted order quantity to S_max
            s.add(final_qty == z3.If(raw_qty <= S_max, raw_qty, S_max))

        # Violation check: can any admitted order exceed S_max?
        s.add(final_qty > S_max)
        return s, {
            "rolling_sigma": sigma,
            "price": price,
            "raw_order_qty": raw_qty,
            "admitted_order_qty": final_qty,
        }

    s_un, v_un = build_solver(shielded=False)
    res_un = s_un.check()
    smt_cert = s_un.to_smt2()

    counterexample = None
    steps: List[Dict[str, Any]] = []
    if res_un == z3.sat:
        m = s_un.model()
        counterexample = {k: _z3_val(m, expr, 5) for k, expr in v_un.items()}
        steps = [
            {
                "step": "t=0 (Micro-Lull Regime)",
                "detail": f"Rolling volatility compresses to σ = {counterexample['rolling_sigma']} at price ${counterexample['price']}.",
            },
            {
                "step": "t=1 (Singularity Spike)",
                "detail": f"Inverse-vol formula outputs raw order size = {counterexample['raw_order_qty']} sh.",
            },
            {
                "step": "t=2 (Fat-Finger Admission)",
                "detail": f"Unclamped order {counterexample['admitted_order_qty']} sh breaches hard single-order limit {cfg.max_order_size} sh.",
            },
        ]

    s_sh, _ = build_solver(shielded=True)
    res_sh = s_sh.check()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    return InvariantResult(
        id="vol_singularity_fat_finger",
        name="Single-Order Fat-Finger & Zero-Vol Singularity",
        category="Order Sizing & Numerical Stability",
        mathematical_spec=f"∀ σ ∈ [0.0005, 0.08], P > 0: 0 ≤ q_admitted ≤ {cfg.max_order_size:.0f} sh",
        unshielded_status=InvariantStatus.VIOLATION_FOUND if res_un == z3.sat else InvariantStatus.PROVEN_SAFE,
        shielded_status=InvariantStatus.PROVEN_SAFE if res_sh == z3.unsat else InvariantStatus.VIOLATION_FOUND,
        solve_time_ms=round(elapsed_ms, 2),
        severity="CRITICAL",
        summary=(
            "Z3 proved an inverse-volatility singularity produces an oversized fat-finger order."
            if res_un == z3.sat
            else "Order sizing strictly respects fat-finger cap."
        ),
        counterexample=counterexample,
        counterexample_steps=steps,
        smtlib2=smt_cert,
    )


def _verify_stale_feed_leverage_solvency(cfg: StrategyConfig) -> InvariantResult:
    """
    Invariant 3: Post-Gap Leverage & Solvency Invariant under Stale Market Feeds.
    Checks whether a stale-quote fill followed by a worst-case single-step gap can push
    gross leverage above max_leverage or cause equity insolvency.
    """
    t0 = time.perf_counter()
    E_0 = z3.RealVal(cfg.initial_capital)
    P_0 = z3.RealVal(cfg.initial_price)
    L_max = z3.RealVal(cfg.max_leverage)
    gap = z3.RealVal(cfg.max_single_step_gap_pct)
    stale_cap = z3.RealVal(cfg.max_stale_feed_bps / 10_000.0)
    Q_max = z3.RealVal(cfg.max_inventory)

    def build_solver(shielded: bool) -> Tuple[z3.Solver, Dict[str, z3.ExprRef]]:
        s = z3.Solver()
        pos_0 = z3.Real("pos_0")
        order_qty = z3.Real("order_qty")
        stale_error = z3.Real("stale_error_frac")
        true_gap = z3.Real("true_gap_frac")
        price_next = z3.Real("price_next")
        pos_next = z3.Real("pos_next")
        equity_next = z3.Real("equity_next")

        # Initial margin position starts within nominal allowed leverage
        s.add(pos_0 >= 0, pos_0 * P_0 <= E_0 * L_max * z3.RealVal(0.92))
        s.add(order_qty >= 0, order_qty * P_0 <= E_0 * L_max * z3.RealVal(0.5))

        # Market move & stale feed bounds
        s.add(true_gap >= -gap, true_gap <= gap)
        s.add(price_next == P_0 * (z3.RealVal(1) + true_gap))
        # Stale feed can lag up to 3x configured threshold in a stressed venue
        s.add(stale_error >= z3.RealVal(0), stale_error <= stale_cap * z3.RealVal(3))

        # Fill occurs at stale quote P_0 * (1 + stale_error) while true price gaps to price_next
        fill_price = P_0 * (z3.RealVal(1) + stale_error)

        if not shielded:
            # Unshielded: only verifies nominal pre-trade leverage at stale P_0 (ignores gap & staleness!)
            s.add((pos_0 + order_qty) * P_0 <= E_0 * L_max)
            admitted = order_qty
        else:
            # QUANTPROOF SHIELD:
            # 1) Rejects order if quote staleness exceeds max_stale_feed_bps
            # 2) Enforces worst-case stress-margin bound under max adverse gap (-gap) and worst fill!
            worst_price = P_0 * (z3.RealVal(1) - gap)
            worst_fill = P_0 * (z3.RealVal(1) + stale_cap)
            worst_equity_if_admitted = (
                E_0 + pos_0 * (worst_price - P_0) + order_qty * (worst_price - worst_fill)
            )
            stress_safe = z3.And(
                stale_error <= stale_cap,
                worst_equity_if_admitted > z3.RealVal(0),
                (pos_0 + order_qty) * P_0 * (z3.RealVal(1) + gap) <= L_max * worst_equity_if_admitted,
            )
            # Also require existing position itself is within stress envelope (enforced continuously from t=0)
            s.add(pos_0 * P_0 * (z3.RealVal(1) + gap) <= L_max * (E_0 + pos_0 * (worst_price - P_0)))
            s.add(E_0 + pos_0 * (worst_price - P_0) > z3.RealVal(0))
            admitted = z3.If(stress_safe, order_qty, z3.RealVal(0))

        s.add(pos_next == pos_0 + admitted)
        s.add(equity_next == E_0 + pos_0 * (price_next - P_0) + admitted * (price_next - fill_price))

        # Violation: insolvency OR gross leverage exceeds L_max after the gap
        s.add(z3.Or(equity_next <= z3.RealVal(0), pos_next * price_next > L_max * equity_next))
        return s, {
            "pos_0": pos_0,
            "order_qty": order_qty,
            "stale_error_bps": stale_error * z3.RealVal(10_000),
            "true_gap_pct": true_gap * z3.RealVal(100),
            "price_next": price_next,
            "pos_next": pos_next,
            "equity_next": equity_next,
        }

    s_un, v_un = build_solver(shielded=False)
    res_un = s_un.check()
    smt_cert = s_un.to_smt2()

    counterexample = None
    steps: List[Dict[str, Any]] = []
    if res_un == z3.sat:
        m = s_un.model()
        counterexample = {k: _z3_val(m, expr, 2) for k, expr in v_un.items()}
        eff_lev = round(
            (counterexample["pos_next"] * counterexample["price_next"]) / max(counterexample["equity_next"], 1.0), 2
        )
        counterexample["resulting_leverage"] = eff_lev
        steps = [
            {
                "step": "t=0 (Stale Quote)",
                "detail": f"Existing position = {counterexample['pos_0']} sh; feed lags true market by {counterexample['stale_error_bps']} bps.",
            },
            {
                "step": "t=1 (Adverse Fill + Gap)",
                "detail": f"Strategy buys {counterexample['order_qty']} sh while market gaps {counterexample['true_gap_pct']}% to ${counterexample['price_next']}.",
            },
            {
                "step": "t=2 (Margin Violation)",
                "detail": f"Equity drops to ${counterexample['equity_next']}, pushing effective leverage to {eff_lev}x > cap {cfg.max_leverage}x.",
            },
        ]

    s_sh, _ = build_solver(shielded=True)
    res_sh = s_sh.check()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    return InvariantResult(
        id="stale_feed_leverage_solvency",
        name="Post-Gap Leverage & Stale-Feed Solvency",
        category="Margin & Counterparty Risk",
        mathematical_spec=f"∀ |ΔP/P| ≤ {cfg.max_single_step_gap_pct*100:.1f}%, stale ≥ 0: Equity_1 > 0 ∧ |q_1·P_1| / Equity_1 ≤ {cfg.max_leverage:.1f}x",
        unshielded_status=InvariantStatus.VIOLATION_FOUND if res_un == z3.sat else InvariantStatus.PROVEN_SAFE,
        shielded_status=InvariantStatus.PROVEN_SAFE if res_sh == z3.unsat else InvariantStatus.VIOLATION_FOUND,
        solve_time_ms=round(elapsed_ms, 2),
        severity="HIGH",
        summary=(
            "Z3 synthesized a stale-quote + flash-gap scenario that breaches post-gap leverage limits."
            if res_un == z3.sat
            else "Strategy maintains leverage solvency across all bounded gaps."
        ),
        counterexample=counterexample,
        counterexample_steps=steps,
        smtlib2=smt_cert,
    )


def _verify_multistep_drawdown_killswitch(cfg: StrategyConfig) -> InvariantResult:
    """
    Invariant 4: Multi-Step Bounded Model Check (K=4 ticks) for Drawdown Cascade Solvency.
    Proves whether a 4-tick adverse price cascade can breach max_drawdown_pct without a
    deterministic hardware/runtime drawdown circuit breaker.
    """
    t0 = time.perf_counter()
    K = 4
    E_0 = z3.RealVal(cfg.initial_capital)
    P_0 = z3.RealVal(cfg.initial_price)
    dd_floor = E_0 * z3.RealVal(1.0 - cfg.max_drawdown_pct)
    step_shock = z3.RealVal(cfg.max_single_step_gap_pct)
    Q_max = z3.RealVal(cfg.max_inventory)

    def build_solver(shielded: bool) -> Tuple[z3.Solver, Dict[str, z3.ExprRef]]:
        s = z3.Solver()
        prices = [z3.Real(f"P_{t}") for t in range(K + 1)]
        equities = [z3.Real(f"E_{t}") for t in range(K + 1)]
        positions = [z3.Real(f"Q_{t}") for t in range(K)]

        s.add(prices[0] == P_0)
        s.add(equities[0] == E_0)

        for t in range(K):
            dp = z3.Real(f"dp_{t}")
            s.add(dp >= -P_0 * step_shock, dp <= P_0 * step_shock)
            s.add(prices[t + 1] == prices[t] + dp)
            s.add(prices[t + 1] > P_0 * z3.RealVal(0.4))

            if not shielded:
                # Unshielded: can hold or pyramid up to Q_max on any tick with no kill-switch
                s.add(positions[t] >= -Q_max, positions[t] <= Q_max)
            else:
                # QUANTPROOF SHIELD: Dynamic remaining-loss budget!
                # Max allowed position at step t strictly satisfies |Q_t| * (P_0 * step_shock) <= (E_t - dd_floor)
                # Once E_t approaches dd_floor, allowed position smoothly throttles to 0 (kill-switch)!
                rem_budget = equities[t] - dd_floor
                max_step_pos = z3.If(rem_budget > 0, rem_budget / (P_0 * step_shock), z3.RealVal(0))
                cap_t = z3.If(max_step_pos < Q_max, max_step_pos, Q_max)
                s.add(positions[t] >= -cap_t, positions[t] <= cap_t)

            s.add(equities[t + 1] == equities[t] + positions[t] * (prices[t + 1] - prices[t]))

        # Violation: any step breaches the hard max drawdown floor
        s.add(z3.Or(*[equities[t + 1] < dd_floor for t in range(K)]))

        vars_map: Dict[str, z3.ExprRef] = {}
        for t in range(K + 1):
            vars_map[f"P_{t}"] = prices[t]
            vars_map[f"E_{t}"] = equities[t]
        for t in range(K):
            vars_map[f"Q_{t}"] = positions[t]
        return s, vars_map

    s_un, v_un = build_solver(shielded=False)
    res_un = s_un.check()
    smt_cert = s_un.to_smt2()

    counterexample = None
    steps: List[Dict[str, Any]] = []
    if res_un == z3.sat:
        m = s_un.model()
        counterexample = {k: _z3_val(m, expr, 2) for k, expr in v_un.items()}
        for t in range(K):
            steps.append(
                {
                    "step": f"Tick {t} → {t+1}",
                    "detail": (
                        f"Pos = {counterexample[f'Q_{t}']} sh | Price ${counterexample[f'P_{t}']} → ${counterexample[f'P_{t+1}']} "
                        f"| Equity ${counterexample[f'E_{t}']} → ${counterexample[f'E_{t+1}']}"
                    ),
                }
            )

    s_sh, _ = build_solver(shielded=True)
    res_sh = s_sh.check()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    return InvariantResult(
        id="multistep_drawdown_killswitch",
        name="4-Step Flash Cascade Drawdown Bound (BMC)",
        category="Dynamic Tail-Risk & Kill-Switch",
        mathematical_spec=f"∀ t ∈ {{1..4}}, |ΔP_t| ≤ {cfg.max_single_step_gap_pct*100:.1f}%: E_t ≥ {(1-cfg.max_drawdown_pct)*100:.0f}% · E_0",
        unshielded_status=InvariantStatus.VIOLATION_FOUND if res_un == z3.sat else InvariantStatus.PROVEN_SAFE,
        shielded_status=InvariantStatus.PROVEN_SAFE if res_sh == z3.unsat else InvariantStatus.VIOLATION_FOUND,
        solve_time_ms=round(elapsed_ms, 2),
        severity="CRITICAL",
        summary=(
            "4-step Bounded Model Checking found an adverse cascade path breaching the hard drawdown floor."
            if res_un == z3.sat
            else "Drawdown floor holds across all 4-step cascades."
        ),
        counterexample=counterexample,
        counterexample_steps=steps,
        smtlib2=smt_cert,
    )


def _verify_correlation_spike_solvency(cfg: StrategyConfig) -> InvariantResult:
    """
    Invariant 5: Multi-Asset Correlation-Spike (rho -> 0.99) Portfolio Margin Solvency.
    Proves whether a 2-asset 'diversified' portfolio that passes normal-correlation risk
    checks blows through max_drawdown_pct when crisis correlation spikes to 0.99 and both
    assets gap down simultaneously.
    """
    t0 = time.perf_counter()
    E_0 = z3.RealVal(cfg.initial_capital)
    P_0 = z3.RealVal(cfg.initial_price)
    dd_floor = E_0 * z3.RealVal(1.0 - cfg.max_drawdown_pct)
    gap = z3.RealVal(cfg.max_single_step_gap_pct)
    Q_max = z3.RealVal(cfg.max_inventory)

    def build_solver(shielded: bool) -> Tuple[z3.Solver, Dict[str, z3.ExprRef]]:
        s = z3.Solver()
        pos_a = z3.Real("pos_asset_A")
        pos_b = z3.Real("pos_asset_B")
        gap_a = z3.Real("crisis_gap_A")
        gap_b = z3.Real("crisis_gap_B")
        eq_post = z3.Real("equity_post_crisis")

        # Crisis regime (rho -> 0.99): both correlated legs gap in the same direction up to 2.2x single gap
        crisis_move = gap * z3.RealVal(2.2)
        s.add(gap_a >= -crisis_move, gap_a <= crisis_move)
        s.add(gap_b >= -crisis_move, gap_b <= crisis_move)
        s.add(pos_a >= 0, pos_a <= Q_max)
        s.add(pos_b >= 0, pos_b <= Q_max)

        if not shielded:
            # BUG: Unshielded portfolio budgets each asset independently assuming diversification (rho ~ 0.2)
            s.add(pos_a * P_0 * gap <= E_0 * z3.RealVal(cfg.max_drawdown_pct * 0.65))
            s.add(pos_b * P_0 * gap <= E_0 * z3.RealVal(cfg.max_drawdown_pct * 0.65))
        else:
            # QUANTPROOF SHIELD: Enforces rho = 1.0 worst-case co-movement gross exposure cap!
            s.add((pos_a + pos_b) * P_0 * crisis_move <= E_0 * z3.RealVal(cfg.max_drawdown_pct))

        s.add(eq_post == E_0 + pos_a * P_0 * gap_a + pos_b * P_0 * gap_b)
        s.add(eq_post < dd_floor)
        return s, {
            "pos_asset_A": pos_a,
            "pos_asset_B": pos_b,
            "crisis_gap_A_pct": gap_a * z3.RealVal(100),
            "crisis_gap_B_pct": gap_b * z3.RealVal(100),
            "equity_post_crisis": eq_post,
        }

    s_un, v_un = build_solver(shielded=False)
    res_un = s_un.check()
    smt_cert = s_un.to_smt2()

    ce = None
    steps: List[Dict[str, Any]] = []
    if res_un == z3.sat:
        m = s_un.model()
        ce = {k: _z3_val(m, expr, 2) for k, expr in v_un.items()}
        steps = [
            {
                "step": "t=0 (False Diversification)",
                "detail": f"Holds Asset A = {ce['pos_asset_A']} sh & Asset B = {ce['pos_asset_B']} sh assuming normal low correlation (ρ ≈ 0.2).",
            },
            {
                "step": "t=1 (ρ → 0.99 Contagion)",
                "detail": f"Systemic shock hits both legs simultaneously: A moves {ce['crisis_gap_A_pct']}%, B moves {ce['crisis_gap_B_pct']}%.",
            },
            {
                "step": "t=2 (Drawdown Breach)",
                "detail": f"Joint loss pushes equity to ${ce['equity_post_crisis']} < floor ${cfg.initial_capital * (1 - cfg.max_drawdown_pct):,.0f}.",
            },
        ]

    s_sh, _ = build_solver(shielded=True)
    res_sh = s_sh.check()
    elapsed = round((time.perf_counter() - t0) * 1000.0, 2)

    return InvariantResult(
        id="correlation_spike_solvency",
        name="Multi-Asset Correlation-Spike (ρ → 0.99) Solvency",
        category="Portfolio Contagion Risk",
        mathematical_spec=f"∀ |ΔA|,|ΔB| ≤ {cfg.max_single_step_gap_pct*220:.1f}% (ρ=1): E_post ≥ {(1-cfg.max_drawdown_pct)*100:.0f}%·E_0",
        unshielded_status=InvariantStatus.VIOLATION_FOUND if res_un == z3.sat else InvariantStatus.PROVEN_SAFE,
        shielded_status=InvariantStatus.PROVEN_SAFE if res_sh == z3.unsat else InvariantStatus.VIOLATION_FOUND,
        solve_time_ms=elapsed,
        severity="HIGH",
        summary=(
            "Z3 proved normal-correlation diversification fails under a ρ → 0.99 systemic co-crash."
            if res_un == z3.sat
            else "Portfolio stays solvent under ρ → 0.99 co-movement."
        ),
        counterexample=ce,
        counterexample_steps=steps,
        smtlib2=smt_cert,
    )


def _verify_options_gamma_vega_solvency(cfg: StrategyConfig) -> InvariantResult:
    """
    Invariant 6: Options Book Short-Gamma & Short-Vega Volatility-Explosion Solvency.
    Second-order Taylor PnL: dE = Delta*dS + 0.5*Gamma*(dS)^2 + Vega*dSigma.
    Proves whether a delta-neutral short-vol book suffers catastrophic margin loss when
    spot gaps AND implied volatility jumps +150% simultaneously.
    """
    t0 = time.perf_counter()
    E_0 = z3.RealVal(cfg.initial_capital)
    P_0 = z3.RealVal(cfg.initial_price)
    dd_floor = E_0 * z3.RealVal(1.0 - cfg.max_drawdown_pct)
    max_ds = P_0 * z3.RealVal(cfg.max_single_step_gap_pct * 1.5)
    max_dv = z3.RealVal(0.35)  # +35 vol points (+150% IV jump from 23% to 58%)

    def build_solver(shielded: bool) -> Tuple[z3.Solver, Dict[str, z3.ExprRef]]:
        s = z3.Solver()
        gamma_short = z3.Real("short_gamma_mag")  # |Gamma| > 0 for short options
        vega_short = z3.Real("short_vega_mag")    # |Vega| > 0 per 1.0 vol point
        dS = z3.Real("spot_gap_dS")
        dSigma = z3.Real("iv_spike_dSigma")
        eq_post = z3.Real("equity_post_vol_shock")

        s.add(dS >= -max_ds, dS <= max_ds)
        s.add(dSigma >= z3.RealVal(0.0), dSigma <= max_dv)
        s.add(gamma_short >= z3.RealVal(0.0), gamma_short <= z3.RealVal(450.0))
        s.add(vega_short >= z3.RealVal(0.0), vega_short <= z3.RealVal(85_000.0))

        # Delta-neutral book (Delta ≈ 0), exposed to convex short-gamma & short-vega losses
        pnl_gamma = -z3.RealVal(0.5) * gamma_short * dS * dS
        pnl_vega = -vega_short * dSigma
        s.add(eq_post == E_0 + pnl_gamma + pnl_vega)

        if not shielded:
            # Unshielded: only checks linear Delta == 0 (blind to convex Gamma & Vega blowups!)
            pass
        else:
            # QUANTPROOF SHIELD: Hard Convex Greek Stress Envelope (Gamma*dS_max^2/2 + Vega*dSigma_max <= DD budget)
            s.add(
                z3.RealVal(0.5) * gamma_short * max_ds * max_ds + vega_short * max_dv
                <= E_0 * z3.RealVal(cfg.max_drawdown_pct)
            )

        s.add(eq_post < dd_floor)
        return s, {
            "short_gamma_mag": gamma_short,
            "short_vega_mag": vega_short,
            "spot_gap_dS": dS,
            "iv_spike_pts": dSigma * z3.RealVal(100),
            "equity_post_vol_shock": eq_post,
        }

    s_un, v_un = build_solver(shielded=False)
    res_un = s_un.check()
    smt_cert = s_un.to_smt2()

    ce = None
    steps: List[Dict[str, Any]] = []
    if res_un == z3.sat:
        m = s_un.model()
        ce = {k: _z3_val(m, expr, 2) for k, expr in v_un.items()}
        steps = [
            {
                "step": "t=0 (Delta-Neutral Illusion)",
                "detail": f"Book appears Delta-hedged (Δ=0) while carrying |Γ|={ce['short_gamma_mag']} & |Vega|={ce['short_vega_mag']}.",
            },
            {
                "step": "t=1 (Spot Gap + IV Explosion)",
                "detail": f"Spot jumps ${ce['spot_gap_dS']} while implied volatility spikes +{ce['iv_spike_pts']} vol pts.",
            },
            {
                "step": "t=2 (Convex Blowup)",
                "detail": f"Convex Gamma/Vega loss drops equity to ${ce['equity_post_vol_shock']} < floor ${cfg.initial_capital * (1 - cfg.max_drawdown_pct):,.0f}.",
            },
        ]

    s_sh, _ = build_solver(shielded=True)
    res_sh = s_sh.check()
    elapsed = round((time.perf_counter() - t0) * 1000.0, 2)

    return InvariantResult(
        id="options_gamma_vega_solvency",
        name="Options Short-Gamma / Vega Vol-Explosion Solvency",
        category="Derivatives Convexity Risk",
        mathematical_spec=f"∀ |dS| ≤ {cfg.max_single_step_gap_pct*150:.1f}%, dσ ≤ +35pts: E_0 - ½|Γ|dS² - |V|dσ ≥ {(1-cfg.max_drawdown_pct)*100:.0f}%·E_0",
        unshielded_status=InvariantStatus.VIOLATION_FOUND if res_un == z3.sat else InvariantStatus.PROVEN_SAFE,
        shielded_status=InvariantStatus.PROVEN_SAFE if res_sh == z3.unsat else InvariantStatus.VIOLATION_FOUND,
        solve_time_ms=elapsed,
        severity="CRITICAL",
        summary=(
            "Z3 proved a delta-neutral options book blows up under simultaneous spot gap + IV spike."
            if res_un == z3.sat
            else "Convex Gamma/Vega stress envelope holds."
        ),
        counterexample=ce,
        counterexample_steps=steps,
        smtlib2=smt_cert,
    )


def run_formal_verification(config: StrategyConfig) -> VerificationReport:
    """Execute the full 6-invariant Z3 SMT verification suite (unshielded vs. shielded)."""
    t_start = time.perf_counter()
    invariants = [
        _verify_cancel_replace_race(config),
        _verify_vol_singularity_fat_finger(config),
        _verify_stale_feed_leverage_solvency(config),
        _verify_multistep_drawdown_killswitch(config),
        _verify_correlation_spike_solvency(config),
        _verify_options_gamma_vega_solvency(config),
    ]
    total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
    unshielded_violations = sum(1 for inv in invariants if inv.unshielded_status == InvariantStatus.VIOLATION_FOUND)
    shielded_violations = sum(1 for inv in invariants if inv.shielded_status == InvariantStatus.VIOLATION_FOUND)

    combined_smt = "\n\n".join(
        f"; === INVARIANT: {inv.name} ({inv.id}) ===\n; Unshielded: {inv.unshielded_status.value} | Shielded: {inv.shielded_status.value}\n{inv.smtlib2}"
        for inv in invariants
    )

    return VerificationReport(
        strategy_type=config.strategy_type,
        total_invariants=len(invariants),
        unshielded_violations=unshielded_violations,
        shielded_violations=shielded_violations,
        total_solve_time_ms=total_ms,
        all_proven_safe_with_shield=(shielded_violations == 0),
        invariants=invariants,
        combined_smtlib2=combined_smt,
    )
