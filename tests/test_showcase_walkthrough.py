"""
QuantProof Executable Project Walkthrough & Educational Test Suite.

Each test in this module doubles as a self-documenting, executable explanation of a
core QuantProof capability—showing *what problem exists in algorithmic trading*,
*how QuantProof mathematically proves or exposes it*, and *how the compiled shield fixes it*.
"""

from __future__ import annotations

import base64
import json
import os
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from backend.main import (
    E2EEEnvelopeRequest,
    HandshakeRequest,
    VerifyCertificateRequest,
    compliance_certificate,
    crypto_handshake,
    crypto_verify_certificate,
    e2ee_invoke,
)
from backend.quantproof.crypto_e2ee import HKDF_INFO
from backend.quantproof.fuzzer import run_adversarial_fuzzer
from backend.quantproof.models import InvariantStatus, StrategyConfig, StrategyType
from backend.quantproof.research_engines import run_full_research_suite
from backend.quantproof.symbolic_ast_z3 import verify_custom_ast_symbolically
from backend.quantproof.verifier import run_formal_verification


def test_walkthrough_01_the_backtest_illusion_vs_adversarial_lob_fuzzer():
    """
    EXPLAINS: Why historical backtesting fails trading desks.
    An Avellaneda-Stoikov market maker looks profitable and safe in a calm normal tape
    (positive return, ~0% drawdown). Yet QuantProof's evolutionary Predator Agent discovers
    a realistic microstructure shock (vol lull + liquidity drain + stale feed + sweep)
    that collapses the unshielded bot by >35%—while QuantProof's compiled Pre-Trade Shield
    keeps drawdown strictly bounded and preserves tens of thousands of dollars.
    """
    cfg = StrategyConfig(strategy_type=StrategyType.AVELLANEDA_STOIKOV)
    fuzz = run_adversarial_fuzzer(cfg, generations=6, population_size=10)

    # 1. Normal market looks completely safe ("The Backtest Illusion")
    assert fuzz.normal_metrics.total_return_pct > 0.0
    assert fuzz.normal_metrics.max_drawdown_pct < 5.0

    # 2. Predator Agent exposes severe fragility on the exact same strategy
    assert fuzz.unshielded_attack_metrics.max_drawdown_pct > 25.0

    # 3. QuantProof Shield protects equity with zero inventory or fat-finger breaches
    assert fuzz.shielded_attack_metrics.max_drawdown_pct < fuzz.unshielded_attack_metrics.max_drawdown_pct
    assert fuzz.equity_saved_usd > 10_000.0
    assert fuzz.shielded_attack_metrics.inventory_breaches == 0
    assert fuzz.shielded_attack_metrics.fat_finger_events == 0


def test_walkthrough_02_six_z3_formal_invariants_flip_sat_to_unsat():
    """
    EXPLAINS: Formal verification vs. empirical testing.
    Instead of sampling random paths, QuantProof encodes 6 institutional risk invariants
    (Cancel-Replace Race, Zero-Vol Fat-Finger, Stale-Feed Solvency, 4-Step Flash Cascade,
    Multi-Asset Correlation-Spike rho->0.99, and Options Short-Gamma/Vega Explosion) into
    Microsoft Z3. Unshielded strategies return SAT (with concrete counterexamples);
    after QuantProof's Risk Shield constraints are added, Z3 proves all 6 UNSAT (PROVEN SAFE).
    """
    cfg = StrategyConfig(strategy_type=StrategyType.AVELLANEDA_STOIKOV)
    ver = run_formal_verification(cfg)

    assert ver.total_invariants == 6
    assert ver.unshielded_violations == 6
    assert ver.shielded_violations == 0
    assert ver.all_proven_safe_with_shield is True

    ids = {inv.id for inv in ver.invariants}
    assert {
        "cancel_replace_race",
        "vol_singularity_fat_finger",
        "stale_feed_leverage_solvency",
        "multistep_drawdown_killswitch",
        "correlation_spike_solvency",
        "options_gamma_vega_solvency",
    } == ids


def test_walkthrough_03_true_symbolic_python_ast_to_z3_catches_subtle_threshold_bugs():
    """
    EXPLAINS: True Symbolic Execution of User Python Code.
    QuantProof's AST->Z3 transpiler translates Python arithmetic, conditionals, and min/max
    directly into Z3 Real expressions. Here, a developer accidentally sets stale-feed cutoff
    to 120 ms when venue policy requires <= 65 ms. Z3 mathematically synthesizes the exact
    failing input (feed_age_ms in (65, 120]) and flips to UNSAT once the developer fixes it to 60 ms.
    """
    cfg = StrategyConfig(max_order_size=250.0, max_inventory=1200.0, cancel_latency_ms=40.0)

    buggy_stale_threshold = '''
def on_tick(price, best_bid, best_ask, rolling_vol, z_score, position, equity, pending_qty, feed_age_ms):
    if equity <= 85000.0:
        return []
    if feed_age_ms > 120.0:
        return []
    qty = min(200.0, 250.0)
    orders = []
    if z_score < -1.0:
        orders.append(("BUY", qty, best_ask))
    return orders
'''
    rep_bug, _ = verify_custom_ast_symbolically(buggy_stale_threshold, cfg)
    stale_inv = next(i for i in rep_bug.invariants if i.id == "sym_stale_feed")
    assert stale_inv.unshielded_status == InvariantStatus.VIOLATION_FOUND
    assert stale_inv.counterexample is not None
    assert 65.0 < float(stale_inv.counterexample["feed_age_ms"]) <= 120.0

    fixed_stale_threshold = buggy_stale_threshold.replace("120.0", "60.0")
    rep_ok, _ = verify_custom_ast_symbolically(fixed_stale_threshold, cfg)
    stale_inv_ok = next(i for i in rep_ok.invariants if i.id == "sym_stale_feed")
    assert stale_inv_ok.unshielded_status == InvariantStatus.PROVEN_SAFE


def test_walkthrough_04_frontier_research_papers_iqae_tda_conformal_dro():
    """
    EXPLAINS: Frontier Quant & Quantum Finance Papers Implemented Live.
    Runs 4 paper-exact mathematical engines on the audited strategy:
      1) 5-Qubit Statevector Grover/IQAE (Woerner-Egger 2019; Grinko et al. 2021)
      2) Vietoris-Rips H0/H1 Persistence Landscape TDA (Gidea & Katz 2018)
      3) Online Adaptive Conformal VaR & Wasserstein-1 DRO CVaR (Gibbs-Candes 2021; Esfahani-Kuhn 2018)
      4) Cont-Kukanov-Stoikov OFI & Markov-Modulated Hawkes (Cont et al. 2014; Fabre-Muni Toke 2025)
    """
    cfg = StrategyConfig(strategy_type=StrategyType.AVELLANEDA_STOIKOV)
    suite = run_full_research_suite(cfg)

    # Quantum IQAE: Shield reduces Quantum CVaR_95 and proves >10x quadratic query efficiency
    q = suite["quantum_iqae"]
    assert q["unshielded"]["statevector_norm"] == pytest.approx(1.0, abs=1e-4)
    assert q["unshielded"]["quadratic_speedup_x"] > 10.0
    assert q["shielded"]["quantum_cvar_95_pct"] < q["unshielded"]["quantum_cvar_95_pct"]

    # TDA Persistent Homology detects structural liquidity fracture
    assert suite["tda_persistence"]["peak_l2_norm"] > 1.0

    # Wasserstein-1 DRO: Shielded worst-case CVaR strictly dominates unshielded at eps=0.01
    dro_end = suite["conformal_dro"]["dro_frontier"][-1]
    assert dro_end["shielded_wcvar_pct"] < dro_end["unshielded_wcvar_pct"]

    # MM-Hawkes flags toxic burst regime with high posterior confidence
    assert suite["cks_mmhawkes"]["peak_manipulation_burst_prob_pct"] > 50.0


def test_walkthrough_05_end_to_end_encryption_protects_proprietary_alpha():
    """
    EXPLAINS: Why End-to-End Encryption (E2EE) matters for Quant Desks (Arrow's Information Paradox).
    Proprietary strategies are encrypted client-side using Ephemeral ECDH P-256 + HKDF-SHA256 +
    AES-256-GCM before crossing the network, and compliance certificates are Ed25519 signed.
    """
    client_priv = ec.generate_private_key(ec.SECP256R1())
    client_pub = client_priv.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    hs = crypto_handshake(HandshakeRequest(client_public_key_b64=base64.b64encode(client_pub).decode()))
    server_pub = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), base64.b64decode(hs["server_public_key_b64"])
    )
    aes_key = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=base64.b64decode(hs["salt_b64"]),
        info=HKDF_INFO,
    ).derive(client_priv.exchange(ec.ECDH(), server_pub))

    iv = os.urandom(12)
    aad = "qp:compliance_certificate"
    ct = AESGCM(aes_key).encrypt(
        iv,
        json.dumps({"action": "compliance_certificate", "payload": {"strategy_type": "avellaneda_stoikov"}}).encode(),
        aad.encode(),
    )
    env = e2ee_invoke(
        E2EEEnvelopeRequest(
            session_id=hs["session_id"],
            iv_b64=base64.b64encode(iv).decode(),
            ciphertext_b64=base64.b64encode(ct).decode(),
            aad=aad,
        )
    )
    cert = json.loads(
        AESGCM(aes_key)
        .decrypt(base64.b64decode(env["iv_b64"]), base64.b64decode(env["ciphertext_b64"]), aad.encode())
        .decode()
    )
    verified = crypto_verify_certificate(
        VerifyCertificateRequest(
            certificate_id=cert["certificate_id"],
            sha256_digest=cert["sha256_digest"],
            signature_b64=cert["ed25519_signature_b64"],
            public_key_b64=cert["ed25519_public_key_b64"],
        )
    )
    assert verified["valid"] is True
