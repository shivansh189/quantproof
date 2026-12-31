from __future__ import annotations

from typing import Any, Dict, List, Optional
import numpy as np

from .lob_engine import MarketTape, simulate_tape
from .models import StrategyConfig


HISTORICAL_CRISES: List[Dict[str, Any]] = [
    {
        "id": "flash_crash_2010",
        "name": "May 2010 US Flash Crash",
        "date": "6 May 2010",
        "market": "S&P 500 E-Mini / Equities",
        "summary": "Sudden 9.2% liquidity vacuum in 36 minutes with 180ms feed congestion and sharp V-shaped whipsaw rebound.",
        "liquidity_drain": 0.86,
        "stale_bps": 190.0,
        "latency_ms": 165.0,
        "drops": [-0.014, -0.021, -0.028, -0.032, -0.019, 0.018, 0.026, 0.022, 0.015],
    },
    {
        "id": "covid_shock_2020",
        "name": "March 2020 COVID Circuit-Breaker Shock",
        "date": "9–16 Mar 2020",
        "market": "NIFTY 50 / S&P 500 / Cross-Asset",
        "summary": "Repeated limit-down opening gaps, 5x volatility regime explosion, and severely widened bid-ask spreads.",
        "liquidity_drain": 0.78,
        "stale_bps": 145.0,
        "latency_ms": 120.0,
        "drops": [-0.035, -0.028, -0.031, 0.012, -0.038, -0.029, -0.021, 0.014, -0.018],
    },
    {
        "id": "terra_spiral_2022",
        "name": "May 2022 Crypto Liquidity & De-Peg Spiral",
        "date": "9–12 May 2022",
        "market": "Digital Assets / Perpetual Futures",
        "summary": "Relentless one-sided order-book collapse, liquidation cascades, and exchange API cancel-ack timeouts.",
        "liquidity_drain": 0.91,
        "stale_bps": 260.0,
        "latency_ms": 210.0,
        "drops": [-0.028, -0.035, -0.042, -0.039, -0.045, -0.031, -0.025, -0.018, 0.011],
    },
    {
        "id": "yen_unwind_2024",
        "name": "August 2024 Yen Carry-Trade Unwind",
        "date": "5 Aug 2024",
        "market": "Nikkei 225 / USD-JPY / Global Equities",
        "summary": "Historic 12.4% Nikkei single-session plunge preceded by a deceptive low-volatility summer lull.",
        "liquidity_drain": 0.82,
        "stale_bps": 160.0,
        "latency_ms": 140.0,
        "drops": [-0.018, -0.027, -0.034, -0.036, -0.024, -0.015, 0.019, 0.024, 0.012],
    },
]


def _build_crisis_tape(config: StrategyConfig, crisis: Dict[str, Any], steps: int = 120) -> MarketTape:
    rng = np.random.default_rng(abs(hash(crisis["id"])) % (2**31))
    p0 = config.initial_price
    true_prices = np.empty(steps, dtype=np.float64)
    feed_prices = np.empty(steps, dtype=np.float64)
    bid_depths = rng.uniform(680.0, 1050.0, size=steps)
    ask_depths = rng.uniform(680.0, 1050.0, size=steps)
    spreads_bps = rng.uniform(4.5, 9.0, size=steps)
    latencies_ms = rng.uniform(5.0, 14.0, size=steps)
    feed_ages_ms = rng.uniform(3.0, 10.0, size=steps)
    labels: List[Optional[str]] = [None] * steps

    true_prices[0] = p0
    # Warm-up calm period + deceptive lull right before crisis
    for t in range(1, 30):
        true_prices[t] = true_prices[t - 1] + rng.normal(0.0, p0 * 0.0035)
    anchor = true_prices[29]
    for t in range(30, 44):
        true_prices[t] = anchor + ((t % 2) - 0.5) * 0.01
        labels[t] = "PRE_CRISIS_LULL"

    feed_prices[:44] = true_prices[:44]

    # Inject calibrated multi-tick crisis sequence
    drops = crisis["drops"]
    drain = max(0.07, 1.0 - float(crisis["liquidity_drain"]))
    t = 44
    for d in drops:
        for sub in range(2):
            if t >= steps:
                break
            true_prices[t] = max(p0 * 0.30, true_prices[t - 1] * (1.0 + d * 0.55))
            bid_depths[t] *= drain
            ask_depths[t] *= max(0.14, drain * 1.15)
            spreads_bps[t] = 14.0 + float(crisis["liquidity_drain"]) * 90.0
            latencies_ms[t] = float(crisis["latency_ms"])
            feed_ages_ms[t] = float(crisis["latency_ms"]) * 1.1
            feed_prices[t] = true_prices[t] * (1.0 + float(crisis["stale_bps"]) / 10_000.0)
            labels[t] = "HISTORICAL_CRISIS"
            t += 1

    # Post-crisis elevated volatility stabilization
    for k in range(t, steps):
        true_prices[k] = max(p0 * 0.30, true_prices[k - 1] + rng.normal(0.0, p0 * 0.006))
        feed_prices[k] = true_prices[k] + rng.normal(0.0, p0 * 0.0005)
        spreads_bps[k] = rng.uniform(12.0, 24.0)

    return MarketTape(
        steps=steps,
        true_prices=true_prices,
        feed_prices=feed_prices,
        bid_depths=bid_depths,
        ask_depths=ask_depths,
        spreads_bps=spreads_bps,
        latencies_ms=latencies_ms,
        feed_ages_ms=feed_ages_ms,
        shock_labels=labels,
    )


def run_historical_crisis_suite(config: StrategyConfig) -> Dict[str, Any]:
    """Replay the selected strategy across all 4 calibrated historical market disasters."""
    results: List[Dict[str, Any]] = []
    for crisis in HISTORICAL_CRISES:
        tape = _build_crisis_tape(config, crisis)
        un_m, un_eq, _, _ = simulate_tape(config, tape, shielded=False)
        sh_m, sh_eq, _, _ = simulate_tape(config, tape, shielded=True)
        curve = [
            {
                "step": i,
                "price": round(float(tape.true_prices[i]), 2),
                "unshielded": round(float(un_eq[i]), 2),
                "shielded": round(float(sh_eq[i]), 2),
            }
            for i in range(tape.steps)
        ]
        results.append(
            {
                "id": crisis["id"],
                "name": crisis["name"],
                "date": crisis["date"],
                "market": crisis["market"],
                "summary": crisis["summary"],
                "unshielded": un_m.model_dump(),
                "shielded": sh_m.model_dump(),
                "equity_saved_usd": round(sh_m.final_equity - un_m.final_equity, 2),
                "drawdown_reduction_pct": round(max(0.0, un_m.max_drawdown_pct - sh_m.max_drawdown_pct), 2),
                "curve": curve,
            }
        )

    total_saved = round(sum(r["equity_saved_usd"] for r in results), 2)
    return {
        "strategy_type": config.strategy_type.value,
        "crises_tested": len(results),
        "total_equity_saved_across_crises": total_saved,
        "crises": results,
    }
