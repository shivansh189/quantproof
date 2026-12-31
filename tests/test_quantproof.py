from __future__ import annotations

import pytest

from backend.main import (
    CsvReplayRequest,
    CustomAuditRequest,
    audit_custom_code,
    compliance_certificate,
    health,
    historical_crises,
    list_csv_datasets,
    list_strategies,
    replay_csv,
    run_full_audit,
)
from backend.quantproof.ast_analyzer import DEFAULT_CUSTOM_CODE, analyze_strategy_ast
from backend.quantproof.fuzzer import run_adversarial_fuzzer
from backend.quantproof.models import InvariantStatus, StrategyConfig, StrategyType
from backend.quantproof.shield_compiler import compile_shield_artifact
from backend.quantproof.verifier import run_formal_verification


@pytest.mark.parametrize(
    "strategy_type",
    [
        StrategyType.AVELLANEDA_STOIKOV,
        StrategyType.STAT_ARB_PAIRS,
        StrategyType.MOMENTUM_BREAKOUT,
    ],
)
def test_z3_formal_verification_finds_violations_and_proves_shield_safe(strategy_type: StrategyType):
    cfg = StrategyConfig(strategy_type=strategy_type)
    report = run_formal_verification(cfg)

    assert report.total_invariants == 6
    # Unshielded strategy must expose genuine SAT violations with counterexamples
    assert report.unshielded_violations >= 5
    for inv in report.invariants:
        if inv.unshielded_status == InvariantStatus.VIOLATION_FOUND:
            assert inv.counterexample is not None
            assert len(inv.counterexample_steps) >= 2
        # Compiled shield must make EVERY invariant UNSAT / PROVEN_SAFE
        assert inv.shielded_status == InvariantStatus.PROVEN_SAFE, f"Shield failed invariant {inv.id}"

    assert report.all_proven_safe_with_shield is True
    assert "(assert" in report.combined_smtlib2


@pytest.mark.parametrize(
    "strategy_type",
    [
        StrategyType.AVELLANEDA_STOIKOV,
        StrategyType.STAT_ARB_PAIRS,
        StrategyType.MOMENTUM_BREAKOUT,
    ],
)
def test_adversarial_fuzzer_discovers_attack_and_shield_protects_capital(strategy_type: StrategyType):
    cfg = StrategyConfig(strategy_type=strategy_type)
    fuzz = run_adversarial_fuzzer(cfg, generations=4, population_size=8)

    assert fuzz.fragility_score > 10.0
    assert len(fuzz.generations) == 4
    assert len(fuzz.replay_ticks) == 150
    # Shielded run must have strictly lower or equal drawdown and preserve equity under the discovered attack
    assert fuzz.shielded_attack_metrics.max_drawdown_pct <= fuzz.unshielded_attack_metrics.max_drawdown_pct + 0.5
    assert fuzz.shielded_attack_metrics.inventory_breaches == 0
    assert fuzz.shielded_attack_metrics.fat_finger_events == 0


def test_shield_compiler_generates_artifacts_and_microsecond_benchmark():
    cfg = StrategyConfig(strategy_type=StrategyType.AVELLANEDA_STOIKOV)
    ver = run_formal_verification(cfg)
    artifact = compile_shield_artifact(cfg, ver)

    assert len(artifact.active_guards) == 6
    assert "pub struct QuantProofShield" in artifact.rust_code
    assert "class QuantProofShield" in artifact.python_code
    assert artifact.latency_benchmark.p99_us < 500.0  # Well under sub-millisecond even in pure Python
    assert artifact.latency_benchmark.throughput_checks_per_sec > 10_000


def test_fastapi_endpoints():
    r_health = health()
    assert r_health["status"] == "ok"

    r_strat = list_strategies()
    assert len(r_strat["strategies"]) == 3

    audit = run_full_audit(StrategyConfig(strategy_type=StrategyType.AVELLANEDA_STOIKOV))
    assert audit.verification.all_proven_safe_with_shield is True
    assert audit.fuzzing.fragility_score > 0
    assert audit.shield.latency_benchmark.p50_us > 0


def test_custom_ast_analyzer_and_sandbox_security():
    ast_res = analyze_strategy_ast(DEFAULT_CUSTOM_CODE)
    assert ast_res["valid"] is True
    assert ast_res["findings_count"] >= 3

    # Sandbox must block unsafe imports/builtins
    with pytest.raises(ValueError):
        analyze_strategy_ast("import os\ndef on_tick(*a): return []")
    with pytest.raises(ValueError):
        analyze_strategy_ast("def on_tick(*a): return eval('1+1')")

    custom_audit = audit_custom_code(CustomAuditRequest(code=DEFAULT_CUSTOM_CODE, config=StrategyConfig()))
    assert custom_audit["ast_analysis"]["findings_count"] >= 3
    assert custom_audit["shielded_attack_metrics"]["inventory_breaches"] == 0
    assert custom_audit["shielded_attack_metrics"]["fat_finger_events"] == 0


def test_historical_crises_suite():
    suite = historical_crises(StrategyConfig(strategy_type=StrategyType.AVELLANEDA_STOIKOV))
    assert suite["crises_tested"] == 4
    for c in suite["crises"]:
        assert c["shielded"]["inventory_breaches"] == 0
        assert c["shielded"]["fat_finger_events"] == 0
        assert len(c["curve"]) == 120


def test_autopatch_flips_custom_code_to_zero_z3_violations():
    cfg = StrategyConfig()
    raw_res = audit_custom_code(CustomAuditRequest(code=DEFAULT_CUSTOM_CODE, config=cfg))
    assert raw_res["verification"]["unshielded_violations"] == 4

    patched_code = raw_res["autopatched_code"]
    patched_res = audit_custom_code(CustomAuditRequest(code=patched_code, config=cfg))
    assert patched_res["ast_analysis"]["findings_count"] == 0
    assert patched_res["verification"]["unshielded_violations"] == 0
    assert patched_res["unshielded_attack_metrics"]["inventory_breaches"] == 0
    assert patched_res["unshielded_attack_metrics"]["fat_finger_events"] == 0


def test_real_csv_datasets_and_custom_csv_replay():
    ds = list_csv_datasets()["datasets"]
    assert len(ds) == 3

    rep = replay_csv(CsvReplayRequest(dataset_id="nifty50_covid_2020", inject_venue_stress=True))
    assert rep["metadata"]["rows_parsed"] == 130
    assert rep["shielded"]["inventory_breaches"] == 0
    assert rep["shielded"]["fat_finger_events"] == 0

    # Custom uploaded CSV text
    rows = ["Date,Open,High,Low,Close,Volume"]
    p = 200.0
    for i in range(35):
        p = p * (0.97 if 14 <= i <= 22 else 1.003)
        rows.append(f"2026-01-{i+1:02d},{p:.2f},{p*1.01:.2f},{p*0.98:.2f},{p:.2f},50000")
    custom_rep = replay_csv(CsvReplayRequest(csv_text="\n".join(rows), dataset_name="CustomTest.csv"))
    assert custom_rep["metadata"]["rows_parsed"] == 35
    assert custom_rep["shielded"]["inventory_breaches"] == 0


def test_compliance_certificate_and_sha256_digest():
    cert = compliance_certificate(StrategyConfig(strategy_type=StrategyType.AVELLANEDA_STOIKOV))
    assert cert["certificate_id"].startswith("QP-")
    assert len(cert["sha256_digest"]) == 64
    assert len(cert["controls"]) == 4
    assert "quantproof_cli.py" in cert["ci_yaml"]
    assert "6/6 Z3 UNSAT CERTIFIED" in cert["html_report"]
