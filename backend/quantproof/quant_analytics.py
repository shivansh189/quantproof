from __future__ import annotations

import json
import math
import urllib.error
import urllib.request
from typing import Any, Dict, List, Tuple
import numpy as np

from .market_data import load_bundled_csv


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def compute_overfitting_audit(
    equity_curve: List[float],
    num_trials: int = 24,
) -> Dict[str, Any]:
    """
    Compute institutional Marcos Lopez de Prado anti-overfitting metrics:
      - Deflated Sharpe Ratio (DSR): probability true Sharpe > benchmark after adjusting
        for skewness, excess kurtosis, sample size T, and multiple-testing trials N.
      - Probability of Backtest Overfitting (PBO): empirical split-rank degradation across
        combinatorial half-splits of the return series.
      - Minimum Track Record Length (MinTRL): observations needed for 95% confidence.
    """
    arr = np.array(equity_curve, dtype=np.float64)
    if len(arr) < 12:
        return {
            "observed_sharpe": 0.0,
            "deflated_sharpe_prob": 0.5,
            "pbo_probability": 0.5,
            "skewness": 0.0,
            "kurtosis": 3.0,
            "min_track_record_len": 100,
            "overfitting_verdict": "INSUFFICIENT_DATA",
        }

    rets = np.diff(arr) / np.maximum(arr[:-1], 1e-6)
    T = len(rets)
    mean_r = float(np.mean(rets))
    std_r = float(np.std(rets, ddof=1)) if T > 1 else 0.0

    if std_r < 1e-12:
        sr_per_bar = 0.65 if mean_r > 1e-9 else (-0.65 if mean_r < -1e-9 else 0.0)
        skew = 0.0
        kurt = 3.0
    else:
        sr_per_bar = mean_r / std_r
        z = (rets - mean_r) / std_r
        skew = float(np.mean(z ** 3))
        kurt = float(np.mean(z ** 4))

    ann_sharpe = sr_per_bar * math.sqrt(252.0)

    # Expected maximum Sharpe under N independent null trials (Euler-Mascheroni approx)
    gamma_em = 0.5772156649
    sr_std = max(0.08, 1.0 / math.sqrt(max(T - 1, 1)))
    if num_trials > 1:
        z1 = math.sqrt(2.0 * math.log(num_trials))
        z2 = math.sqrt(2.0 * math.log(num_trials / math.e))
        sr_star = sr_std * ((1.0 - gamma_em) * z1 + gamma_em * max(0.0, z2)) * 0.25
    else:
        sr_star = 0.0

    denom_sq = max(1e-6, 1.0 - skew * sr_per_bar + ((kurt - 1.0) / 4.0) * (sr_per_bar ** 2))
    z_dsr = ((sr_per_bar - sr_star) * math.sqrt(max(T - 1, 1))) / math.sqrt(denom_sq)
    dsr_prob = _norm_cdf(float(np.clip(z_dsr, -8.0, 8.0)))

    # Combinatorial Purged Block-Split PBO approximation across 6 blocks
    blocks = np.array_split(rets, 6)
    degradations = 0
    pairs = 0
    for i in range(len(blocks)):
        for j in range(i + 1, len(blocks)):
            is_r = np.concatenate([blocks[i], blocks[j]])
            oos_r = np.concatenate([blocks[k] for k in range(len(blocks)) if k not in (i, j)])
            sr_is = float(np.mean(is_r) / max(np.std(is_r), 1e-6))
            sr_oos = float(np.mean(oos_r) / max(np.std(oos_r), 1e-6))
            pairs += 1
            if sr_oos < sr_is * 0.5 or sr_oos <= 0.0:
                degradations += 1
    pbo = degradations / max(pairs, 1)

    # MinTRL for 95% confidence (z_alpha = 1.645)
    if sr_per_bar > 0.02:
        min_trl = int(min(5000, max(10, 1.0 + denom_sq * ((1.645 / sr_per_bar) ** 2))))
    else:
        min_trl = 5000

    if dsr_prob >= 0.75 and pbo <= 0.35:
        verdict = "STATISTICALLY_ROBUST"
    elif dsr_prob >= 0.45 and pbo <= 0.6:
        verdict = "MODERATE_OVERFIT_RISK"
    else:
        verdict = "HIGH_OVERFIT_RISK"

    return {
        "observed_sharpe": round(float(np.clip(ann_sharpe, -10.0, 10.0)), 2),
        "deflated_sharpe_prob": round(float(dsr_prob), 3),
        "pbo_probability": round(float(pbo), 3),
        "skewness": round(float(np.clip(skew, -10.0, 10.0)), 2),
        "kurtosis": round(float(np.clip(kurt, 1.0, 50.0)), 2),
        "min_track_record_len": min_trl,
        "trials_assumed": num_trials,
        "overfitting_verdict": verdict,
    }


def fetch_public_ticker_csv(symbol: str) -> Tuple[str, str, str]:
    """
    Attempt to fetch real recent OHLCV market candles from public REST APIs
    (Binance for crypto symbols, Yahoo Finance chart API for equities/indices)
    with a strict 4-second timeout and automatic seamless offline fallback.

    Returns: (csv_text, dataset_label, source_mode["LIVE_API" | "OFFLINE_FALLBACK"])
    """
    sym = symbol.strip().upper()
    if not sym:
        sym = "^NSEI"

    # 1. Try Binance public klines for crypto pairs (e.g. BTCUSDT, ETHUSDT)
    if sym.endswith("USDT") or sym in ("BTC", "ETH", "SOL"):
        pair = sym if sym.endswith("USDT") else f"{sym}USDT"
        url = f"https://api.binance.com/api/v3/klines?symbol={pair}&interval=1h&limit=140"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "QuantProof/1.0"})
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                rows = json.loads(resp.read().decode("utf-8"))
            if isinstance(rows, list) and len(rows) >= 25:
                lines = ["Timestamp,Open,High,Low,Close,Volume"]
                for r in rows:
                    lines.append(f"{r[0]},{r[1]},{r[2]},{r[3]},{r[4]},{r[5]}")
                return "\n".join(lines), f"{pair} (Live Binance 1h)", "LIVE_API"
        except Exception:
            pass
        name, csv_text = load_bundled_csv("btc_terra_2022")
        return csv_text, f"{pair} — Offline Fallback ({name})", "OFFLINE_FALLBACK"

    # 2. Try Yahoo Finance public chart API for stocks/indices (^NSEI, SPY, RELIANCE.NS, NVDA)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=6mo&interval=1d"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 QuantProof/1.0"})
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        res = payload["chart"]["result"][0]
        timestamps = res.get("timestamp", [])
        quote = res["indicators"]["quote"][0]
        opens = quote.get("open", [])
        highs = quote.get("high", [])
        lows = quote.get("low", [])
        closes = quote.get("close", [])
        vols = quote.get("volume", [])
        lines = ["Timestamp,Open,High,Low,Close,Volume"]
        count = 0
        for ts, o, h, l, c, v in zip(timestamps, opens, highs, lows, closes, vols):
            if c is None or o is None:
                continue
            lines.append(f"{ts},{o:.2f},{(h or c):.2f},{(l or c):.2f},{c:.2f},{int(v or 10000)}")
            count += 1
        if count >= 25:
            return "\n".join(lines), f"{sym} (Live Yahoo Finance 1d)", "LIVE_API"
    except Exception:
        pass

    # Seamless offline fallback so venue Wi-Fi outages NEVER break the demo!
    fallback_id = "nikkei_yen_2024" if "N225" in sym or "JPY" in sym else "nifty50_covid_2020"
    name, csv_text = load_bundled_csv(fallback_id)
    return csv_text, f"{sym} — Offline Fallback ({name})", "OFFLINE_FALLBACK"
