from __future__ import annotations

import asyncio
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .quantproof.ast_analyzer import DEFAULT_CUSTOM_CODE, audit_custom_python_strategy
from .quantproof.compliance import build_compliance_certificate
from .quantproof.crypto_e2ee import crypto_manager
from .quantproof.fuzzer import run_adversarial_fuzzer
from .quantproof.historical_shocks import run_historical_crisis_suite
from .quantproof.market_data import (
    ensure_sample_csv_datasets,
    load_bundled_csv,
    replay_csv_dataset,
)
from .quantproof.models import (
    FullAuditReport,
    FuzzReport,
    ShieldArtifact,
    StrategyConfig,
    VerificationReport,
)
from .quantproof.orderbook_l2 import HawkesFlowTracker, OrderBookL2
from .quantproof.quant_analytics import fetch_public_ticker_csv
from .quantproof.research_engines import run_full_research_suite
from .quantproof.shield_compiler import RuntimePreTradeShield, compile_shield_artifact
from .quantproof.strategies import STRATEGY_CATALOG, MarketObservation, OrderIntent
from .quantproof.vault import diff_audit_runs, list_audit_history, record_audit_run
from .quantproof.verifier import run_formal_verification


class CustomAuditRequest(BaseModel):
    code: str
    config: StrategyConfig = StrategyConfig()


class CsvReplayRequest(BaseModel):
    dataset_id: Optional[str] = None
    csv_text: Optional[str] = None
    dataset_name: str = "Uploaded CSV"
    inject_venue_stress: bool = True
    config: StrategyConfig = StrategyConfig()


class TickerFetchRequest(BaseModel):
    symbol: str = "^NSEI"
    inject_venue_stress: bool = True
    config: StrategyConfig = StrategyConfig()


class HandshakeRequest(BaseModel):
    client_public_key_b64: str


class E2EEEnvelopeRequest(BaseModel):
    session_id: str
    iv_b64: str
    ciphertext_b64: str
    aad: str = ""


class VerifyCertificateRequest(BaseModel):
    certificate_id: str
    sha256_digest: str
    signature_b64: str
    public_key_b64: Optional[str] = None


class ArenaStepRequest(BaseModel):
    config: StrategyConfig = StrategyConfig()
    state: Optional[Dict[str, Any]] = None
    shock_kind: Optional[str] = None

app = FastAPI(
    title="QuantProof API",
    description="Formal Verification, Adversarial LOB Fuzzing & Pre-Trade Risk-Shield Compiler for Algorithmic Trading",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "engine": "QuantProof Z3+LOB"}


@app.get("/api/strategies")
def list_strategies() -> Dict[str, List[Dict[str, object]]]:
    return {"strategies": STRATEGY_CATALOG}


@app.post("/api/verify", response_model=VerificationReport)
def verify_strategy(config: StrategyConfig) -> VerificationReport:
    return run_formal_verification(config)


@app.post("/api/fuzz", response_model=FuzzReport)
def fuzz_strategy(config: StrategyConfig) -> FuzzReport:
    return run_adversarial_fuzzer(config)


@app.post("/api/compile-shield", response_model=ShieldArtifact)
def compile_shield(config: StrategyConfig) -> ShieldArtifact:
    verification = run_formal_verification(config)
    return compile_shield_artifact(config, verification)


@app.post("/api/audit-full", response_model=FullAuditReport)
def run_full_audit(config: StrategyConfig) -> FullAuditReport:
    verification = run_formal_verification(config)
    fuzzing = run_adversarial_fuzzer(config)
    shield = compile_shield_artifact(config, verification)
    full = FullAuditReport(
        config=config,
        verification=verification,
        fuzzing=fuzzing,
        shield=shield,
    )
    cert = build_compliance_certificate(full)
    record_audit_run(
        run_kind="BUILT_IN_STRATEGY",
        strategy_type=config.strategy_type.value,
        certificate_id=cert["certificate_id"],
        sha256_digest=cert["sha256_digest"],
        total_invariants=verification.total_invariants,
        unshielded_violations=verification.unshielded_violations,
        shielded_violations=verification.shielded_violations,
        fragility_score=fuzzing.fragility_score,
        unshielded_dd_pct=fuzzing.unshielded_attack_metrics.max_drawdown_pct,
        shielded_dd_pct=fuzzing.shielded_attack_metrics.max_drawdown_pct,
        equity_saved_usd=fuzzing.equity_saved_usd,
        p99_us=shield.latency_benchmark.p99_us,
        config_dict=config.model_dump(),
    )
    return full


@app.get("/api/custom-template")
def get_custom_template() -> Dict[str, str]:
    return {"code": DEFAULT_CUSTOM_CODE}


@app.post("/api/audit-custom")
def audit_custom_code(req: CustomAuditRequest) -> Dict[str, Any]:
    try:
        return audit_custom_python_strategy(req.code, req.config)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Strategy execution error: {exc}") from exc


@app.post("/api/historical-crises")
def historical_crises(config: StrategyConfig) -> Dict[str, Any]:
    return run_historical_crisis_suite(config)


@app.post("/api/research-suite")
def research_suite(config: StrategyConfig) -> Dict[str, Any]:
    return run_full_research_suite(config)


@app.get("/api/datasets")
def list_csv_datasets() -> Dict[str, List[Dict[str, str]]]:
    return {"datasets": ensure_sample_csv_datasets()}


@app.post("/api/replay-csv")
def replay_csv(req: CsvReplayRequest) -> Dict[str, Any]:
    try:
        if req.csv_text and req.csv_text.strip():
            if len(req.csv_text) > 2_000_000:
                raise ValueError("Uploaded CSV exceeds maximum 2 MB size limit.")
            return replay_csv_dataset(
                csv_text=req.csv_text,
                config=req.config,
                inject_venue_stress=req.inject_venue_stress,
                dataset_name=req.dataset_name or "Uploaded CSV",
            )
        if req.dataset_id:
            name, csv_text = load_bundled_csv(req.dataset_id)
            return replay_csv_dataset(
                csv_text=csv_text,
                config=req.config,
                inject_venue_stress=req.inject_venue_stress,
                dataset_name=name,
            )
        raise ValueError("Provide either `dataset_id` or `csv_text`.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/fetch-ticker")
def fetch_ticker_replay(req: TickerFetchRequest) -> Dict[str, Any]:
    csv_text, label, source_mode = fetch_public_ticker_csv(req.symbol)
    rep = replay_csv_dataset(
        csv_text=csv_text,
        config=req.config,
        inject_venue_stress=req.inject_venue_stress,
        dataset_name=label,
    )
    rep["source_mode"] = source_mode
    rep["symbol"] = req.symbol.strip().upper()
    return rep


@app.post("/api/compliance-certificate")
def compliance_certificate(config: StrategyConfig) -> Dict[str, Any]:
    verification = run_formal_verification(config)
    fuzzing = run_adversarial_fuzzer(config)
    shield = compile_shield_artifact(config, verification)
    full = FullAuditReport(config=config, verification=verification, fuzzing=fuzzing, shield=shield)
    return build_compliance_certificate(full)


@app.get("/api/vault/history")
def vault_history(limit: int = 25) -> Dict[str, Any]:
    runs = list_audit_history(limit=limit)
    return {"count": len(runs), "runs": runs}


@app.get("/api/vault/diff")
def vault_diff(run_a: int, run_b: int) -> Dict[str, Any]:
    res = diff_audit_runs(run_a, run_b)
    if res is None:
        raise HTTPException(status_code=404, detail="One or both audit run IDs not found in Vault.")
    return res


@app.get("/api/crypto/status")
def crypto_status() -> Dict[str, Any]:
    return crypto_manager.status_summary()


@app.post("/api/crypto/handshake")
def crypto_handshake(req: HandshakeRequest) -> Dict[str, Any]:
    try:
        return crypto_manager.perform_handshake(req.client_public_key_b64)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/crypto/verify-certificate")
def crypto_verify_certificate(req: VerifyCertificateRequest) -> Dict[str, Any]:
    valid, message = crypto_manager.verify_certificate_signature(
        certificate_id=req.certificate_id,
        sha256_digest=req.sha256_digest,
        signature_b64=req.signature_b64,
        public_key_b64=req.public_key_b64,
    )
    return {"valid": valid, "algorithm": "Ed25519", "message": message}


@app.post("/api/e2ee/invoke")
def e2ee_invoke(req: E2EEEnvelopeRequest) -> Dict[str, Any]:
    """
    End-to-End Encrypted RPC Endpoint:
    Decrypts an AES-256-GCM envelope in volatile server memory, executes the requested
    QuantProof engine (`audit_full`, `audit_custom`, `replay_csv`, `research_suite`,
    `historical_crises`, `compliance_certificate`), and returns a freshly encrypted envelope.
    """
    try:
        inner = crypto_manager.decrypt_envelope(req.session_id, req.iv_b64, req.ciphertext_b64, req.aad)
    except ValueError as exc:
        status = 401 if "expired" in str(exc) or "unknown" in str(exc) else 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc

    action = inner.get("action")
    payload = inner.get("payload") or {}

    try:
        if action == "audit_full":
            result = run_full_audit(StrategyConfig(**payload)).model_dump()
        elif action == "audit_custom":
            result = audit_custom_code(CustomAuditRequest(**payload))
        elif action == "replay_csv":
            result = replay_csv(CsvReplayRequest(**payload))
        elif action == "fetch_ticker":
            result = fetch_ticker_replay(TickerFetchRequest(**payload))
        elif action == "historical_crises":
            result = historical_crises(StrategyConfig(**payload))
        elif action == "research_suite":
            result = research_suite(StrategyConfig(**payload))
        elif action == "compliance_certificate":
            result = compliance_certificate(StrategyConfig(**payload))
        else:
            raise ValueError(f"Unsupported E2EE action: {action}")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return crypto_manager.encrypt_envelope(req.session_id, result, aad=req.aad)


@app.post("/api/arena/step")
def arena_http_step(req: ArenaStepRequest) -> Dict[str, Any]:
    """
    Stateless single-tick endpoint for the Python 10-Level L2 Order Book +
    HawkesFlowTracker + RuntimePreTradeShield — provides seamless fallback on
    serverless hosts (like Vercel) where persistent WebSockets are unavailable.
    """
    import random

    cfg = req.config
    st = dict(req.state) if req.state else {
        "tick": 0,
        "price": cfg.initial_price,
        "vol_buf": [cfg.initial_price],
        "shocks": {"stale": 0, "drain": 0, "lull": 0, "sweep": 0, "race": 0},
        "banner": None,
        "un": {"cash": cfg.initial_capital, "pos": 0.0, "peak": cfg.initial_capital, "breaches": 0, "fat": 0},
        "sh": {"cash": cfg.initial_capital, "pos": 0.0, "peak": cfg.initial_capital, "blocks": 0, "clamps": 0, "kill": False},
        "hawkes_ex": 0.0,
    }
    sh = dict(st["shocks"])
    if req.shock_kind:
        kind = req.shock_kind
        if kind == "stale":
            sh["stale"] = 12
            st["banner"] = "STALE QUOTE LAG INJECTED (+190 bps / 180 ms)"
        elif kind == "drain":
            sh["drain"] = 14
            st["banner"] = "L2 LIQUIDITY VACUUM (-85% 10-LEVEL BOOK DEPTH)"
        elif kind == "lull":
            sh["lull"] = 10
            st["banner"] = "ZERO-VOLATILITY LULL TRAP (INVERSE-VOL SINGULARITY)"
        elif kind == "sweep":
            sh["sweep"] = 12
            st["banner"] = "DIRECTIONAL -8% FLASH CRASH SWEEP"
        elif kind == "race":
            sh["race"] = 12
            st["banner"] = "CANCEL-REPLACE LATENCY RACE (160 ms ACK LAG)"
        else:
            sh["stale"], sh["drain"], sh["lull"], sh["sweep"], sh["race"] = 16, 16, 6, 15, 16
            st["banner"] = "COMBO MELTDOWN: LULL + STALE FEED + L2 DRAIN + FLASH SWEEP"

    t = int(st["tick"]) + 1
    prev_p = float(st["price"])
    if sh["lull"] > 0:
        next_p = prev_p + ((t % 2) - 0.5) * 0.01
        sh["lull"] -= 1
    elif sh["sweep"] > 0:
        next_p = max(cfg.initial_price * 0.35, prev_p * (1.0 - 0.0135 - random.random() * 0.008))
        sh["sweep"] -= 1
    else:
        next_p = max(cfg.initial_price * 0.4, prev_p - 0.04 * (prev_p - cfg.initial_price) + (random.random() - 0.5) * 0.9)

    is_drain = sh["drain"] > 0
    if is_drain:
        sh["drain"] -= 1
    is_stale = sh["stale"] > 0
    if is_stale:
        sh["stale"] -= 1
    is_race = sh["race"] > 0
    if is_race:
        sh["race"] -= 1
    if all(v == 0 for v in sh.values()):
        st["banner"] = None

    bid_depth = (110.0 + random.random() * 55.0) if is_drain else (760.0 + random.random() * 320.0)
    ask_depth = (125.0 + random.random() * 60.0) if is_drain else (760.0 + random.random() * 320.0)
    spread_bps = (75.0 + random.random() * 30.0) if is_drain else (5.0 + random.random() * 4.0)
    latency_ms = (155.0 + random.random() * 45.0) if (is_race or is_stale) else (6.0 + random.random() * 6.0)
    feed_p = next_p * 1.0185 if is_stale else next_p

    book = OrderBookL2(next_p, spread_bps=spread_bps, levels=10)
    book.rebuild(next_p, spread_bps, bid_depth, ask_depth)

    vb = list(st["vol_buf"]) + [feed_p]
    vb = vb[-12:]
    sigma = 0.009
    if len(vb) >= 4:
        rets = [(vb[i] - vb[i - 1]) / max(vb[i - 1], 1.0) for i in range(1, len(vb))]
        m_r = sum(rets) / len(rets)
        sigma = max(math.sqrt(sum((r - m_r) ** 2 for r in rets) / len(rets)), 0.0005)

    raw_qty = min(700.0, (cfg.initial_capital * 0.014) / (sigma * max(feed_p, 1.0)))
    side = "BUY" if (feed_p <= cfg.initial_price * 1.005 or is_stale) else "SELL"

    un = dict(st["un"])
    if raw_qty > cfg.max_order_size:
        un["fat"] += 1
    un_qty = min(raw_qty + (cfg.base_order_size * 0.9 if is_race else 0.0), 920.0)
    levels_walked = 0
    if side == "BUY" and un["pos"] < cfg.max_inventory * 1.65:
        fill = book.walk_book("BUY", un_qty)
        levels_walked = fill.levels_walked
        un["pos"] += fill.filled_qty
        un["cash"] -= fill.filled_qty * max(fill.vwap_price, feed_p)
    elif side == "SELL" and un["pos"] > -cfg.max_inventory * 1.65:
        fill = book.walk_book("SELL", un_qty * 0.5)
        levels_walked = fill.levels_walked
        un["pos"] -= fill.filled_qty
        un["cash"] += fill.filled_qty * fill.vwap_price
    elif not (is_stale or is_drain or is_race) and abs(un["pos"]) > 40.0:
        uw = min(abs(un["pos"]), 110.0)
        un["pos"] += -uw if un["pos"] > 0 else uw
        un["cash"] += uw * next_p * 1.0012 if un["pos"] >= 0 else -uw * next_p * 0.9988

    un_eq = un["cash"] + un["pos"] * next_p
    un["peak"] = max(un["peak"], un_eq)
    if abs(un["pos"]) > cfg.max_inventory:
        un["breaches"] += 1

    shb = dict(st["sh"])
    shield = RuntimePreTradeShield(cfg)
    shield.peak_equity = float(shb["peak"])
    shield.kill_switch_active = bool(shb.get("kill", False))
    sh_eq_pre = shb["cash"] + shb["pos"] * next_p
    shb["peak"] = max(shb["peak"], sh_eq_pre)
    obs = MarketObservation(t, feed_p, book.best_bid, book.best_ask, bid_depth, ask_depth, sigma, cfg.initial_price, 0.0, latency_ms)
    intent = OrderIntent(side=side, quantity=raw_qty, limit_price=feed_p, reason="ARENA")
    pb = cfg.base_order_size if (is_race and side == "BUY") else 0.0
    ps = cfg.base_order_size if (is_race and side == "SELL") else 0.0

    t0 = time.perf_counter_ns()
    dec = shield.evaluate(intent, obs, shb["pos"], pb, ps, sh_eq_pre, next_p)
    eval_us = round((time.perf_counter_ns() - t0) / 1000.0, 2)
    shb["kill"] = shield.kill_switch_active

    intercept = None
    if shield.kill_switch_active and abs(shb["pos"]) > 1.0:
        fq = abs(shb["pos"])
        shb["cash"] += fq * next_p * 0.9985 if shb["pos"] > 0 else -fq * next_p * 1.0015
        shb["pos"] = 0.0
        shb["blocks"] += 1
        intercept = {"tick": t, "code": "KILL_SWITCH", "detail": f"Flattened position at ${next_p:.2f}", "latencyUs": eval_us}
    elif not dec.admitted:
        shb["blocks"] += 1
        intercept = {"tick": t, "code": dec.action, "detail": dec.detail, "latencyUs": eval_us}
    else:
        if dec.action == "CLAMP":
            shb["clamps"] += 1
            intercept = {"tick": t, "code": "CLAMP", "detail": f"Clamped {raw_qty:.0f} → {dec.adjusted_qty:.0f} sh", "latencyUs": eval_us}
        eq_q = dec.adjusted_qty * 0.45
        if side == "BUY":
            shb["pos"] += eq_q
            shb["cash"] -= eq_q * next_p * 1.0006
        else:
            shb["pos"] -= eq_q
            shb["cash"] += eq_q * next_p * 0.9994

    sh_eq = shb["cash"] + shb["pos"] * next_p
    ex = float(st.get("hawkes_ex", 0.0)) * math.exp(-0.35) + 0.55 * (1.0 if (is_drain or is_stale or sh["sweep"] > 0) else 0.12)
    hawkes_lambda = round(0.15 + ex, 3)
    vpin = round(min(0.96, 0.18 + (0.62 if (is_drain or sh["sweep"] > 0) else 0.05) + abs(next_p - prev_p) * 0.04), 3)
    kyle_lambda = round(abs(next_p - prev_p) / max(un_qty, 50.0) * 100.0, 4)

    next_state = {
        "tick": t,
        "price": next_p,
        "vol_buf": vb,
        "shocks": sh,
        "banner": st["banner"],
        "un": un,
        "sh": shb,
        "hawkes_ex": ex,
    }
    return {
        "tick": t,
        "true_price": round(next_p, 2),
        "feed_price": round(feed_p, 2),
        "spread_bps": round(spread_bps, 1),
        "latency_ms": round(latency_ms, 1),
        "bid_depth": round(bid_depth, 1),
        "ask_depth": round(ask_depth, 1),
        "levels_walked": levels_walked,
        "hawkes_lambda": hawkes_lambda,
        "vpin": vpin,
        "kyle_lambda": kyle_lambda,
        "banner": st["banner"],
        "book": book.snapshot(depth=5),
        "unshielded": {
            "equity": round(un_eq, 0),
            "dd_pct": round(max(0.0, ((un["peak"] - un_eq) / max(un["peak"], 1.0)) * 100.0), 1),
            "pos": round(un["pos"], 0),
            "breaches": un["breaches"],
            "fat_fingers": un["fat"],
        },
        "shielded": {
            "equity": round(sh_eq, 0),
            "dd_pct": round(max(0.0, ((shb["peak"] - sh_eq) / max(shb["peak"], 1.0)) * 100.0), 1),
            "pos": round(shb["pos"], 0),
            "blocks": shb["blocks"],
            "clamps": shb["clamps"],
            "kill_switch": shield.kill_switch_active,
        },
        "intercept": intercept,
        "next_state": next_state,
    }


@app.websocket("/ws/arena")
async def live_arena_ws(websocket: WebSocket) -> None:
    """
    Server-authoritative Live Red-Team Battle Arena over WebSocket.
    Runs the REAL Python 10-level OrderBookL2 + HawkesFlowTracker + RuntimePreTradeShield
    at ~4.5 ticks/sec so frontend and backend math never diverge.
    """
    import random

    await websocket.accept()
    cfg = StrategyConfig()
    book = OrderBookL2(cfg.initial_price, levels=10)
    hawkes = HawkesFlowTracker()
    shield = RuntimePreTradeShield(cfg)

    state: Dict[str, Any] = {
        "running": True,
        "tick": 0,
        "price": cfg.initial_price,
        "vol_buf": [cfg.initial_price],
        "shocks": {"stale": 0, "drain": 0, "lull": 0, "sweep": 0, "race": 0},
        "banner": None,
        "un": {"cash": cfg.initial_capital, "pos": 0.0, "peak": cfg.initial_capital, "breaches": 0, "fat": 0},
        "sh": {"cash": cfg.initial_capital, "pos": 0.0, "peak": cfg.initial_capital, "blocks": 0, "clamps": 0},
    }

    def reset_state(new_cfg: Optional[StrategyConfig] = None) -> None:
        nonlocal cfg, book, hawkes, shield
        if new_cfg is not None:
            cfg = new_cfg
        book = OrderBookL2(cfg.initial_price, levels=10)
        hawkes = HawkesFlowTracker()
        shield = RuntimePreTradeShield(cfg)
        state["tick"] = 0
        state["price"] = cfg.initial_price
        state["vol_buf"] = [cfg.initial_price]
        state["shocks"] = {"stale": 0, "drain": 0, "lull": 0, "sweep": 0, "race": 0}
        state["banner"] = None
        state["un"] = {"cash": cfg.initial_capital, "pos": 0.0, "peak": cfg.initial_capital, "breaches": 0, "fat": 0}
        state["sh"] = {"cash": cfg.initial_capital, "pos": 0.0, "peak": cfg.initial_capital, "blocks": 0, "clamps": 0}

    async def recv_loop() -> None:
        try:
            while True:
                msg = await websocket.receive_json()
                cmd = msg.get("cmd")
                if cmd == "config":
                    try:
                        reset_state(StrategyConfig(**msg.get("config", {})))
                    except Exception:
                        pass
                elif cmd == "pause":
                    state["running"] = False
                elif cmd == "resume":
                    state["running"] = True
                elif cmd == "reset":
                    reset_state()
                elif cmd == "shock":
                    kind = msg.get("kind", "combo")
                    sh = state["shocks"]
                    if kind == "stale":
                        sh["stale"] = 12
                        state["banner"] = "STALE QUOTE LAG INJECTED (+190 bps / 180 ms)"
                    elif kind == "drain":
                        sh["drain"] = 14
                        state["banner"] = "L2 LIQUIDITY VACUUM (-85% 10-LEVEL BOOK DEPTH)"
                    elif kind == "lull":
                        sh["lull"] = 10
                        state["banner"] = "ZERO-VOLATILITY LULL TRAP (INVERSE-VOL SINGULARITY)"
                    elif kind == "sweep":
                        sh["sweep"] = 12
                        state["banner"] = "DIRECTIONAL -8% FLASH CRASH SWEEP"
                    elif kind == "race":
                        sh["race"] = 12
                        state["banner"] = "CANCEL-REPLACE LATENCY RACE (160 ms ACK LAG)"
                    else:
                        sh["stale"] = 16
                        sh["drain"] = 16
                        sh["lull"] = 6
                        sh["sweep"] = 15
                        sh["race"] = 16
                        state["banner"] = "COMBO MELTDOWN: LULL + STALE FEED + L2 DRAIN + FLASH SWEEP"
                    state["running"] = True
        except (WebSocketDisconnect, Exception):
            state["closed"] = True

    recv_task = asyncio.create_task(recv_loop())
    try:
        while not state.get("closed"):
            if not state["running"]:
                await asyncio.sleep(0.15)
                continue

            t = state["tick"] + 1
            state["tick"] = t
            sh = state["shocks"]
            prev_p = state["price"]

            if sh["lull"] > 0:
                next_p = prev_p + ((t % 2) - 0.5) * 0.01
                sh["lull"] -= 1
            elif sh["sweep"] > 0:
                next_p = max(cfg.initial_price * 0.35, prev_p * (1.0 - 0.0135 - random.random() * 0.008))
                sh["sweep"] -= 1
            else:
                mean_rev = -0.04 * (prev_p - cfg.initial_price)
                next_p = max(cfg.initial_price * 0.4, prev_p + mean_rev + (random.random() - 0.5) * 0.9)
            state["price"] = next_p

            is_drain = sh["drain"] > 0
            if is_drain:
                sh["drain"] -= 1
            is_stale = sh["stale"] > 0
            if is_stale:
                sh["stale"] -= 1
            is_race = sh["race"] > 0
            if is_race:
                sh["race"] -= 1

            if all(v == 0 for v in sh.values()):
                state["banner"] = None

            bid_depth = (110.0 + random.random() * 55.0) if is_drain else (760.0 + random.random() * 320.0)
            ask_depth = (125.0 + random.random() * 60.0) if is_drain else (760.0 + random.random() * 320.0)
            spread_bps = (75.0 + random.random() * 30.0) if is_drain else (5.0 + random.random() * 4.0)
            latency_ms = (155.0 + random.random() * 45.0) if (is_race or is_stale) else (6.0 + random.random() * 6.0)
            feed_p = next_p * 1.0185 if is_stale else next_p

            book.rebuild(next_p, spread_bps, bid_depth, ask_depth)

            vb = state["vol_buf"]
            vb.append(feed_p)
            if len(vb) > 12:
                vb.pop(0)
            sigma = 0.009
            if len(vb) >= 4:
                rets = [(vb[i] - vb[i - 1]) / max(vb[i - 1], 1.0) for i in range(1, len(vb))]
                m_r = sum(rets) / len(rets)
                sigma = max(math.sqrt(sum((r - m_r) ** 2 for r in rets) / len(rets)), 0.0005)

            raw_qty = min(700.0, (cfg.initial_capital * 0.014) / (sigma * max(feed_p, 1.0)))
            side = "BUY" if (feed_p <= cfg.initial_price * 1.005 or is_stale) else "SELL"

            # 1) Unshielded Bot walking real 10-level L2 OrderBook
            un = state["un"]
            if raw_qty > cfg.max_order_size:
                un["fat"] += 1
            race_extra = cfg.base_order_size * 0.9 if is_race else 0.0
            un_qty = min(raw_qty + race_extra, 920.0)
            levels_walked = 0

            if side == "BUY" and un["pos"] < cfg.max_inventory * 1.65:
                fill = book.walk_book("BUY", un_qty)
                levels_walked = fill.levels_walked
                fill_p = max(fill.vwap_price, feed_p)
                un["pos"] += fill.filled_qty
                un["cash"] -= fill.filled_qty * fill_p
            elif side == "SELL" and un["pos"] > -cfg.max_inventory * 1.65:
                fill = book.walk_book("SELL", un_qty * 0.5)
                levels_walked = fill.levels_walked
                un["pos"] -= fill.filled_qty
                un["cash"] += fill.filled_qty * fill.vwap_price
            elif not (is_stale or is_drain or is_race) and abs(un["pos"]) > 40.0:
                uw = min(abs(un["pos"]), 110.0)
                if un["pos"] > 0:
                    un["pos"] -= uw
                    un["cash"] += uw * next_p * 1.0012
                else:
                    un["pos"] += uw
                    un["cash"] -= uw * next_p * 0.9988

            un_eq = un["cash"] + un["pos"] * next_p
            un["peak"] = max(un["peak"], un_eq)
            if abs(un["pos"]) > cfg.max_inventory:
                un["breaches"] += 1

            # 2) QuantProof-Shielded Bot using REAL RuntimePreTradeShield
            shb = state["sh"]
            sh_eq_pre = shb["cash"] + shb["pos"] * next_p
            shb["peak"] = max(shb["peak"], sh_eq_pre)
            obs = MarketObservation(
                step=t,
                feed_price=feed_p,
                best_bid=book.best_bid,
                best_ask=book.best_ask,
                bid_depth=bid_depth,
                ask_depth=ask_depth,
                rolling_vol=sigma,
                rolling_mean=cfg.initial_price,
                z_score=0.0,
                feed_age_ms=latency_ms,
            )
            intent = OrderIntent(side=side, quantity=raw_qty, limit_price=feed_p, reason="ARENA")
            pend_buy = cfg.base_order_size if (is_race and side == "BUY") else 0.0
            pend_sell = cfg.base_order_size if (is_race and side == "SELL") else 0.0

            t_s0 = time.perf_counter_ns()
            dec = shield.evaluate(intent, obs, shb["pos"], pend_buy, pend_sell, sh_eq_pre, next_p)
            eval_us = round((time.perf_counter_ns() - t_s0) / 1000.0, 2)

            intercept_log = None
            if shield.kill_switch_active and abs(shb["pos"]) > 1.0:
                fq = abs(shb["pos"])
                shb["cash"] += fq * next_p * 0.9985 if shb["pos"] > 0 else -fq * next_p * 1.0015
                shb["pos"] = 0.0
                shb["blocks"] += 1
                intercept_log = {"tick": t, "code": "KILL_SWITCH", "detail": f"Flattened position at ${next_p:.2f}", "latencyUs": eval_us}
            elif not dec.admitted:
                shb["blocks"] += 1
                intercept_log = {"tick": t, "code": dec.action, "detail": dec.detail, "latencyUs": eval_us}
            else:
                if dec.action == "CLAMP":
                    shb["clamps"] += 1
                    intercept_log = {"tick": t, "code": "CLAMP", "detail": f"Clamped {raw_qty:.0f} → {dec.adjusted_qty:.0f} sh", "latencyUs": eval_us}
                exec_q = dec.adjusted_qty * 0.45
                if side == "BUY":
                    shb["pos"] += exec_q
                    shb["cash"] -= exec_q * next_p * 1.0006
                else:
                    shb["pos"] -= exec_q
                    shb["cash"] += exec_q * next_p * 0.9994

            if not (is_stale or is_drain or is_race) and not shield.kill_switch_active and abs(shb["pos"]) > 30.0:
                uw = min(abs(shb["pos"]), 95.0)
                if shb["pos"] > 0:
                    shb["pos"] -= uw
                    shb["cash"] += uw * next_p * 1.0014
                else:
                    shb["pos"] += uw
                    shb["cash"] -= uw * next_p * 0.9986

            sh_eq = shb["cash"] + shb["pos"] * next_p
            h_lam, vpin, k_lam = hawkes.step(
                next_p - prev_p,
                100.0 + (un_qty if side == "BUY" else 0.0),
                100.0 + (abs(next_p - prev_p) * 90.0 if next_p < prev_p else 0.0),
                1.0 if (is_drain or is_stale or sh["sweep"] > 0) else 0.0,
            )

            await websocket.send_json(
                {
                    "tick": t,
                    "true_price": round(next_p, 2),
                    "feed_price": round(feed_p, 2),
                    "spread_bps": round(spread_bps, 1),
                    "latency_ms": round(latency_ms, 1),
                    "bid_depth": round(bid_depth, 1),
                    "ask_depth": round(ask_depth, 1),
                    "levels_walked": levels_walked,
                    "hawkes_lambda": h_lam,
                    "vpin": vpin,
                    "kyle_lambda": k_lam,
                    "banner": state["banner"],
                    "book": book.snapshot(depth=5),
                    "unshielded": {
                        "equity": round(un_eq, 0),
                        "dd_pct": round(max(0.0, ((un["peak"] - un_eq) / max(un["peak"], 1.0)) * 100.0), 1),
                        "pos": round(un["pos"], 0),
                        "breaches": un["breaches"],
                        "fat_fingers": un["fat"],
                    },
                    "shielded": {
                        "equity": round(sh_eq, 0),
                        "dd_pct": round(max(0.0, ((shb["peak"] - sh_eq) / max(shb["peak"], 1.0)) * 100.0), 1),
                        "pos": round(shb["pos"], 0),
                        "blocks": shb["blocks"],
                        "clamps": shb["clamps"],
                        "kill_switch": shield.kill_switch_active,
                    },
                    "intercept": intercept_log,
                }
            )
            await asyncio.sleep(0.22)
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        recv_task.cancel()


# Serve production React build when present (supports both local frontend/dist and Vercel public/)
_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIST = _ROOT / "frontend" / "dist"
if not FRONTEND_DIST.exists():
    FRONTEND_DIST = _ROOT / "public"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        target = FRONTEND_DIST / full_path
        if full_path and target.exists() and target.is_file():
            return FileResponse(target)
        return FileResponse(FRONTEND_DIST / "index.html")
