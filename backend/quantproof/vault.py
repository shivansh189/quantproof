from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .crypto_e2ee import crypto_manager

DB_PATH = (
    Path("/tmp/quantproof_data/quantproof_vault.db")
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    else Path(__file__).resolve().parent.parent.parent / "data" / "quantproof_vault.db"
)


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS audit_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            run_kind TEXT NOT NULL,
            strategy_type TEXT NOT NULL,
            certificate_id TEXT NOT NULL,
            sha256_digest TEXT NOT NULL,
            total_invariants INTEGER NOT NULL,
            unshielded_violations INTEGER NOT NULL,
            shielded_violations INTEGER NOT NULL,
            fragility_score REAL NOT NULL,
            unshielded_dd_pct REAL NOT NULL,
            shielded_dd_pct REAL NOT NULL,
            equity_saved_usd REAL NOT NULL,
            p99_us REAL NOT NULL,
            config_json TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def record_audit_run(
    *,
    run_kind: str,
    strategy_type: str,
    certificate_id: str,
    sha256_digest: str,
    total_invariants: int,
    unshielded_violations: int,
    shielded_violations: int,
    fragility_score: float,
    unshielded_dd_pct: float,
    shielded_dd_pct: float,
    equity_saved_usd: float,
    p99_us: float,
    config_dict: Dict[str, Any],
) -> int:
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO audit_runs (
                created_at, run_kind, strategy_type, certificate_id, sha256_digest,
                total_invariants, unshielded_violations, shielded_violations,
                fragility_score, unshielded_dd_pct, shielded_dd_pct,
                equity_saved_usd, p99_us, config_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                run_kind,
                strategy_type,
                certificate_id,
                sha256_digest,
                int(total_invariants),
                int(unshielded_violations),
                int(shielded_violations),
                float(fragility_score),
                float(unshielded_dd_pct),
                float(shielded_dd_pct),
                float(equity_saved_usd),
                float(p99_us),
                crypto_manager.encrypt_vault_text(json.dumps(config_dict, sort_keys=True)),
            ),
        )
        conn.commit()
        return int(cur.lastrowid or 0)


def list_audit_history(limit: int = 25) -> List[Dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_runs ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 100)),),
        ).fetchall()
    out: List[Dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        raw_cfg = item.pop("config_json")
        item["encrypted_at_rest"] = raw_cfg.startswith("ENC:v1:")
        item["config"] = json.loads(crypto_manager.decrypt_vault_text(raw_cfg))
        out.append(item)
    return out


def diff_audit_runs(run_a_id: int, run_b_id: int) -> Optional[Dict[str, Any]]:
    with _connect() as conn:
        ra = conn.execute("SELECT * FROM audit_runs WHERE id = ?", (run_a_id,)).fetchone()
        rb = conn.execute("SELECT * FROM audit_runs WHERE id = ?", (run_b_id,)).fetchone()
    if not ra or not rb:
        return None
    a = dict(ra)
    b = dict(rb)
    a["config"] = json.loads(crypto_manager.decrypt_vault_text(a.pop("config_json")))
    b["config"] = json.loads(crypto_manager.decrypt_vault_text(b.pop("config_json")))
    return {
        "run_a": a,
        "run_b": b,
        "deltas": {
            "unshielded_violations_delta": b["unshielded_violations"] - a["unshielded_violations"],
            "fragility_delta": round(b["fragility_score"] - a["fragility_score"], 2),
            "unshielded_dd_delta_pct": round(b["unshielded_dd_pct"] - a["unshielded_dd_pct"], 2),
            "shielded_dd_delta_pct": round(b["shielded_dd_pct"] - a["shielded_dd_pct"], 2),
            "equity_saved_delta_usd": round(b["equity_saved_usd"] - a["equity_saved_usd"], 2),
            "p99_us_delta": round(b["p99_us"] - a["p99_us"], 2),
        },
    }
