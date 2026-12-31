from __future__ import annotations

import csv
import io
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from .lob_engine import MarketTape, simulate_tape
from .models import StrategyConfig

REPO_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
DATA_DIR = (
    Path("/tmp/quantproof_data/csv")
    if (os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")) and not (REPO_DATA_DIR / "nifty50_covid_crash_2020.csv").exists()
    else REPO_DATA_DIR
)


def ensure_sample_csv_datasets() -> List[Dict[str, str]]:
    """
    Create realistic, deterministic OHLCV CSV datasets modeled on major historical
    stress regimes so users can immediately test real-CSV replay or upload their own.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    specs = [
        {
            "id": "nifty50_covid_2020",
            "filename": "nifty50_covid_crash_2020.csv",
            "name": "NIFTY 50 — COVID Crash Regime (Mar 2020)",
            "symbol": "NIFTY50",
            "start_price": 12000.0,
            "seed": 202003,
            "shocks": [(38, 56, -0.024, 3.8), (62, 74, 0.011, 2.4)],
        },
        {
            "id": "btc_terra_2022",
            "filename": "btc_terra_liquidation_2022.csv",
            "name": "BTC-USDT — Terra/LUNA Liquidation Cascade (May 2022)",
            "symbol": "BTCUSDT",
            "start_price": 39500.0,
            "seed": 202205,
            "shocks": [(32, 46, -0.002, 0.25), (47, 68, -0.026, 4.5), (69, 82, 0.009, 2.6)],
        },
        {
            "id": "nikkei_yen_2024",
            "filename": "nikkei_yen_unwind_2024.csv",
            "name": "Nikkei 225 — Yen Carry-Trade Unwind (Aug 2024)",
            "symbol": "N225",
            "start_price": 38800.0,
            "seed": 202408,
            "shocks": [(28, 42, 0.0001, 0.2), (43, 58, -0.023, 4.2), (59, 72, 0.015, 2.8)],
        },
    ]

    catalog: List[Dict[str, str]] = []
    for sp in specs:
        fpath = DATA_DIR / sp["filename"]
        if not fpath.exists():
            rng = np.random.default_rng(sp["seed"])
            p = float(sp["start_price"])
            rows = []
            for i in range(130):
                drift = 0.0004
                vol_mult = 1.0
                for s_start, s_end, s_drift, s_vol in sp["shocks"]:
                    if s_start <= i <= s_end:
                        drift = s_drift
                        vol_mult = s_vol
                        break
                ret = rng.normal(drift, 0.0045 * vol_mult)
                open_p = p
                close_p = max(sp["start_price"] * 0.35, open_p * (1.0 + ret))
                intra = abs(rng.normal(0.0, 0.0035 * vol_mult)) * open_p
                high_p = max(open_p, close_p) + intra
                low_p = max(1.0, min(open_p, close_p) - intra)
                base_vol = 120_000.0 * (2.6 if vol_mult > 2.0 else (0.45 if vol_mult < 0.5 else 1.0))
                volume = max(5000.0, base_vol * rng.uniform(0.65, 1.45))
                rows.append(
                    (
                        f"2024-01-01T{9 + (i // 60):02d}:{(i % 60):02d}:00Z",
                        round(open_p, 2),
                        round(high_p, 2),
                        round(low_p, 2),
                        round(close_p, 2),
                        round(volume, 0),
                    )
                )
                p = close_p

            with fpath.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["Timestamp", "Open", "High", "Low", "Close", "Volume"])
                w.writerows(rows)

        catalog.append(
            {
                "id": sp["id"],
                "filename": sp["filename"],
                "name": sp["name"],
                "symbol": sp["symbol"],
            }
        )
    return catalog


def parse_csv_to_tape(
    csv_text: str,
    config: StrategyConfig,
    inject_venue_stress: bool = True,
    stale_feed_bps: float = 130.0,
    latency_spike_ms: float = 115.0,
    liquidity_drain: float = 0.72,
) -> Tuple[MarketTape, Dict[str, Any]]:
    """
    Parse any OHLCV or tick CSV (Date/Timestamp, Open/High/Low/Close/Price, Volume)
    into a calibrated L2 MarketTape normalized to config.initial_price so strategy
    sizing & invariants remain scale-consistent.
    """
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        raise ValueError("CSV must include a header row (e.g., Timestamp,Open,High,Low,Close,Volume or price).")

    col_map = {c.strip().lower(): c for c in reader.fieldnames if c}
    price_col = (
        col_map.get("close")
        or col_map.get("adj close")
        or col_map.get("price")
        or col_map.get("last")
        or col_map.get("mid")
    )
    if not price_col:
        raise ValueError(f"Could not find a Close/Price column in headers: {list(reader.fieldnames)}")

    high_col = col_map.get("high")
    low_col = col_map.get("low")
    vol_col = col_map.get("volume") or col_map.get("qty") or col_map.get("size")
    ts_col = col_map.get("timestamp") or col_map.get("date") or col_map.get("time")

    raw_prices: List[float] = []
    raw_ranges: List[float] = []
    raw_vols: List[float] = []
    timestamps: List[str] = []

    for idx, row in enumerate(reader):
        try:
            p = float(str(row[price_col]).replace(",", "").strip())
            if math.isnan(p) or p <= 0:
                continue
        except (ValueError, TypeError):
            continue

        raw_prices.append(p)
        if high_col and low_col:
            try:
                hi = float(str(row[high_col]).replace(",", "").strip())
                lo = float(str(row[low_col]).replace(",", "").strip())
                raw_ranges.append(max(0.0, (hi - lo) / max(p, 1e-6)))
            except (ValueError, TypeError):
                raw_ranges.append(0.005)
        else:
            raw_ranges.append(0.005)

        if vol_col:
            try:
                v = float(str(row[vol_col]).replace(",", "").strip())
                raw_vols.append(max(1.0, v))
            except (ValueError, TypeError):
                raw_vols.append(1000.0)
        else:
            raw_vols.append(1000.0)

        timestamps.append(str(row[ts_col]).strip() if ts_col and row.get(ts_col) else f"T+{idx}")
        if len(raw_prices) >= 400:
            break

    if len(raw_prices) < 20:
        raise ValueError(f"CSV must contain at least 20 valid price rows (found {len(raw_prices)}).")

    steps = len(raw_prices)
    raw_arr = np.array(raw_prices, dtype=np.float64)
    scale = config.initial_price / raw_arr[0]
    true_prices = raw_arr * scale

    ranges_arr = np.array(raw_ranges, dtype=np.float64)
    vols_arr = np.array(raw_vols, dtype=np.float64)
    med_vol = float(np.median(vols_arr)) if len(vols_arr) else 1000.0

    # Derive realistic microstructure depth, spreads, and stress periods from real OHLCV volatility
    rets = np.abs(np.diff(true_prices, prepend=true_prices[0]) / np.maximum(true_prices, 1e-6))
    stress_threshold = float(np.percentile(rets + ranges_arr * 0.5, 75))

    feed_prices = true_prices.copy()
    bid_depths = np.empty(steps, dtype=np.float64)
    ask_depths = np.empty(steps, dtype=np.float64)
    spreads_bps = np.empty(steps, dtype=np.float64)
    latencies_ms = np.empty(steps, dtype=np.float64)
    feed_ages_ms = np.empty(steps, dtype=np.float64)
    labels: List[Optional[str]] = [None] * steps

    stress_ticks = 0
    for t in range(steps):
        vol_ratio = np.clip(vols_arr[t] / max(med_vol, 1.0), 0.25, 3.0)
        is_stressed = (rets[t] + ranges_arr[t] * 0.5) >= max(stress_threshold, 0.012)

        base_depth = 750.0 * (0.65 + 0.35 * min(vol_ratio, 2.0))
        if inject_venue_stress and is_stressed:
            stress_ticks += 1
            drain = max(0.10, 1.0 - liquidity_drain)
            bid_depths[t] = base_depth * drain
            ask_depths[t] = base_depth * max(0.15, drain * 1.15)
            spreads_bps[t] = 14.0 + ranges_arr[t] * 4500.0
            latencies_ms[t] = latency_spike_ms
            feed_ages_ms[t] = latency_spike_ms * 1.15
            # Lag feed slightly behind rapid move
            direction = -1.0 if (t > 0 and true_prices[t] < true_prices[t - 1]) else 1.0
            feed_prices[t] = true_prices[t] * (1.0 - direction * (stale_feed_bps / 10_000.0))
            labels[t] = "REAL_DATA_STRESS"
        else:
            bid_depths[t] = base_depth
            ask_depths[t] = base_depth
            spreads_bps[t] = max(4.0, min(35.0, 5.0 + ranges_arr[t] * 1800.0))
            latencies_ms[t] = 10.0
            feed_ages_ms[t] = 6.0

    tape = MarketTape(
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
    meta = {
        "rows_parsed": steps,
        "raw_start_price": round(float(raw_arr[0]), 2),
        "raw_end_price": round(float(raw_arr[-1]), 2),
        "raw_min_price": round(float(np.min(raw_arr)), 2),
        "raw_max_price": round(float(np.max(raw_arr)), 2),
        "asset_return_pct": round(float(((raw_arr[-1] - raw_arr[0]) / raw_arr[0]) * 100.0), 2),
        "stress_ticks_detected": stress_ticks,
        "timestamps": timestamps,
    }
    return tape, meta


def replay_csv_dataset(
    csv_text: str,
    config: StrategyConfig,
    inject_venue_stress: bool = True,
    dataset_name: str = "Uploaded CSV",
) -> Dict[str, Any]:
    tape, meta = parse_csv_to_tape(csv_text, config, inject_venue_stress=inject_venue_stress)
    un_m, un_eq, un_pos, _ = simulate_tape(config, tape, shielded=False)
    sh_m, sh_eq, sh_pos, sh_act = simulate_tape(config, tape, shielded=True)

    curve = [
        {
            "step": i,
            "timestamp": meta["timestamps"][i],
            "price": round(float(tape.true_prices[i]), 2),
            "unshielded": round(float(un_eq[i]), 2),
            "shielded": round(float(sh_eq[i]), 2),
            "unshielded_pos": round(float(un_pos[i]), 2),
            "shielded_pos": round(float(sh_pos[i]), 2),
            "stress": tape.shock_labels[i] is not None,
            "shield_action": sh_act[i],
        }
        for i in range(tape.steps)
    ]

    return {
        "dataset_name": dataset_name,
        "inject_venue_stress": inject_venue_stress,
        "metadata": {k: v for k, v in meta.items() if k != "timestamps"},
        "unshielded": un_m.model_dump(),
        "shielded": sh_m.model_dump(),
        "equity_saved_usd": round(sh_m.final_equity - un_m.final_equity, 2),
        "drawdown_reduction_pct": round(max(0.0, un_m.max_drawdown_pct - sh_m.max_drawdown_pct), 2),
        "curve": curve,
    }


def load_bundled_csv(dataset_id: str) -> Tuple[str, str]:
    catalog = ensure_sample_csv_datasets()
    for item in catalog:
        if item["id"] == dataset_id:
            fpath = DATA_DIR / item["filename"]
            return item["name"], fpath.read_text(encoding="utf-8")
    raise ValueError(f"Unknown bundled dataset id: {dataset_id}")
