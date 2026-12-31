#!/usr/bin/env python3
"""
QuantProof 9-Stage Live End-to-End User Journey & E2EE Verification Script.
Spins up a fresh uvicorn instance on port 8018, exercises every HTTP, E2EE (ECDH P-256 + AES-256-GCM),
Ed25519 signature/tamper check, encrypted SQLite Vault, and live WebSocket /ws/arena flow, then shuts down cleanly.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import websockets
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

ROOT = Path(__file__).resolve().parent.parent
PORT = 8018
BASE = f"http://127.0.0.1:{PORT}"


def run_journey() -> None:
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def get_raw(path: str):
        with opener.open(BASE + path, timeout=15) as r:
            return r.status, r.read().decode("utf-8")

    def post_json(path: str, obj: dict):
        req = urllib.request.Request(
            BASE + path,
            data=json.dumps(obj).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with opener.open(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    try:
        # Wait for server readiness
        for _ in range(30):
            try:
                st, _ = get_raw("/api/health")
                if st == 200:
                    break
            except Exception:
                time.sleep(0.25)

        # 1. SPA HTML & all built JS/CSS assets
        st, html = get_raw("/")
        assert st == 200 and "QuantProof" in html
        assets = re.findall(r'/assets/[^"]+', html)
        assert len(assets) >= 2
        for asset in assets:
            ast_st, _ = get_raw(asset)
            assert ast_st == 200, f"Missing asset {asset}"
        print(f"[1/9] SPA & {len(assets)} compiled offline assets: 200 OK")

        # 2. Ephemeral ECDH P-256 + HKDF-SHA256 Handshake
        c_priv = ec.generate_private_key(ec.SECP256R1())
        c_pub = c_priv.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        _, hs = post_json("/api/crypto/handshake", {"client_public_key_b64": base64.b64encode(c_pub).decode()})
        s_pub = ec.EllipticCurvePublicKey.from_encoded_point(
            ec.SECP256R1(), base64.b64decode(hs["server_public_key_b64"])
        )
        aes_key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=base64.b64decode(hs["salt_b64"]),
            info=b"quantproof-e2ee-v1",
        ).derive(c_priv.exchange(ec.ECDH(), s_pub))
        sid = hs["session_id"]
        print(f"[2/9] E2EE ECDH P-256 Handshake OK | Session: {sid} | FP: {hs['session_fingerprint']}")

        def e2ee(action: str, payload: dict) -> dict:
            aad = f"qp:{action}"
            iv = os.urandom(12)
            ct = AESGCM(aes_key).encrypt(
                iv, json.dumps({"action": action, "payload": payload}).encode("utf-8"), aad.encode("utf-8")
            )
            _, env = post_json(
                "/api/e2ee/invoke",
                {
                    "session_id": sid,
                    "iv_b64": base64.b64encode(iv).decode(),
                    "ciphertext_b64": base64.b64encode(ct).decode(),
                    "aad": aad,
                },
            )
            pt = AESGCM(aes_key).decrypt(
                base64.b64decode(env["iv_b64"]),
                base64.b64decode(env["ciphertext_b64"]),
                aad.encode("utf-8"),
            )
            return json.loads(pt.decode("utf-8"))

        # 3. E2EE Full Audit (6 Z3 Invariants + 10-Level L2 Fuzzer + Shield Benchmark)
        af = e2ee("audit_full", {"strategy_type": "avellaneda_stoikov"})
        assert af["verification"]["total_invariants"] == 6
        assert af["verification"]["all_proven_safe_with_shield"] is True
        print(
            f"[3/9] E2EE audit_full OK | 6/6 UNSAT | Saved ${af['fuzzing']['equity_saved_usd']:,.2f} | p99={af['shield']['latency_benchmark']['p99_us']} us"
        )

        # 4. E2EE Custom Code Lab -> Auto-Patch Flip (4/4 SAT -> 4/4 UNSAT)
        _, tmpl = get_raw("/api/custom-template")
        code = json.loads(tmpl)["code"]
        c1 = e2ee("audit_custom", {"code": code, "config": {"strategy_type": "avellaneda_stoikov"}})
        assert c1["verification"]["unshielded_violations"] == 4
        c2 = e2ee("audit_custom", {"code": c1["autopatched_code"], "config": {"strategy_type": "avellaneda_stoikov"}})
        assert c2["verification"]["unshielded_violations"] == 0
        print("[4/9] E2EE Code Lab Symbolic AST->Z3 Auto-Patch OK | 4/4 SAT -> 0/4 (4/4 UNSAT PROVEN)")

        # 5. E2EE Research Lab (Quantum IQAE + TDA + ACI/DRO + CKS-Hawkes)
        rs = e2ee("research_suite", {"strategy_type": "avellaneda_stoikov"})
        assert rs["quantum_iqae"]["unshielded"]["quadratic_speedup_x"] > 10
        assert rs["tda_persistence"]["peak_l2_norm"] > 0
        print(
            f"[5/9] E2EE Research Lab OK | IQAE {rs['quantum_iqae']['unshielded']['quadratic_speedup_x']}x | TDA +{rs['tda_persistence']['early_warning_lead_ticks']} ticks lead"
        )

        # 6. E2EE Real CSV Replay & 4 Historical Crises
        csv_r = e2ee(
            "replay_csv",
            {"dataset_id": "nifty50_covid_2020", "inject_venue_stress": True, "config": {"strategy_type": "avellaneda_stoikov"}},
        )
        hc = e2ee("historical_crises", {"strategy_type": "avellaneda_stoikov"})
        assert csv_r["shielded"]["inventory_breaches"] == 0 and hc["crises_tested"] == 4
        print(
            f"[6/9] E2EE Real CSV & 4 Historical Crises OK | Total saved across 4 crises: ${hc['total_equity_saved_across_crises']:,.2f}"
        )

        # 7. E2EE Compliance Certificate + Ed25519 Verify + 1-Bit Tamper Rejection
        cert = e2ee("compliance_certificate", {"strategy_type": "avellaneda_stoikov"})
        _, v_ok = post_json(
            "/api/crypto/verify-certificate",
            {
                "certificate_id": cert["certificate_id"],
                "sha256_digest": cert["sha256_digest"],
                "signature_b64": cert["ed25519_signature_b64"],
                "public_key_b64": cert["ed25519_public_key_b64"],
            },
        )
        bad_d = ("b" if cert["sha256_digest"][0] == "a" else "a") + cert["sha256_digest"][1:]
        _, v_bad = post_json(
            "/api/crypto/verify-certificate",
            {
                "certificate_id": cert["certificate_id"],
                "sha256_digest": bad_d,
                "signature_b64": cert["ed25519_signature_b64"],
                "public_key_b64": cert["ed25519_public_key_b64"],
            },
        )
        assert v_ok["valid"] is True and v_bad["valid"] is False
        print(f"[7/9] Ed25519 Certificate Valid & 1-Bit Tamper Rejected OK | {cert['certificate_id']}")

        # 8. Encrypted-at-Rest SQLite Vault
        _, vh = get_raw("/api/vault/history?limit=5")
        vhj = json.loads(vh)
        assert vhj["count"] >= 1 and vhj["runs"][0]["encrypted_at_rest"] is True
        print(f"[8/9] AES-256-GCM Encrypted SQLite Vault OK | Runs stored: {vhj['count']}")

        # 9. WebSocket Live Arena COMBO MELTDOWN
        async def test_ws() -> None:
            async with websockets.connect(f"ws://127.0.0.1:{PORT}/ws/arena", proxy=None) as ws:
                await ws.recv()
                await ws.send(json.dumps({"cmd": "shock", "kind": "combo"}))
                hits = 0
                last_m = {}
                for _ in range(6):
                    last_m = json.loads(await ws.recv())
                    if last_m.get("intercept"):
                        hits += 1
                assert hits >= 2 and len(last_m["book"]["bids"]) == 5
                print(
                    f"[9/9] WebSocket Live Arena OK | Shield Intercepts: {hits} | Hawkes: {last_m['hawkes_lambda']} | VPIN: {last_m['vpin']}"
                )

        asyncio.run(test_ws())
        print("\nALL 9 END-TO-END LIVE JOURNEY STAGES PASSED 100%!")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    run_journey()
