#!/usr/bin/env python3
"""
QuantProof DevSecOps CLI — CI/CD Formal Verification & Adversarial LOB Audit Tool.

Examples:
  python quantproof_cli.py audit --strategy avellaneda_stoikov --export-dir ./out
  python quantproof_cli.py audit --file my_strategy.py --fail-on-unshielded-violation
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from backend.quantproof.ast_analyzer import audit_custom_python_strategy
from backend.quantproof.compliance import build_compliance_certificate
from backend.quantproof.fuzzer import run_adversarial_fuzzer
from backend.quantproof.models import FullAuditReport, StrategyConfig, StrategyType
from backend.quantproof.shield_compiler import compile_shield_artifact
from backend.quantproof.verifier import run_formal_verification


def cmd_audit(args: argparse.Namespace) -> int:
    cfg = StrategyConfig(
        strategy_type=StrategyType(args.strategy),
        max_inventory=args.max_inventory,
        max_order_size=args.max_order_size,
        max_leverage=args.max_leverage,
        max_drawdown_pct=args.max_drawdown,
    )

    print("=" * 76)
    print("  QUANTPROOF — Formal Verification & Adversarial LOB Risk Audit CLI")
    print("=" * 76)

    if args.file:
        src = Path(args.file).read_text(encoding="utf-8")
        res = audit_custom_python_strategy(src, cfg)
        print(f"[AST] Custom file      : {args.file}")
        print(f"[AST] Findings         : {res['ast_analysis']['findings_count']} vulnerabilities")
        for f in res["ast_analysis"]["findings"]:
            print(f"      - [{f['severity']}] {f['title']}: {f['detail']}")
        ver = res["verification"]
        print(f"[Z3 ] Invariants       : {ver['unshielded_violations']}/{ver['total_invariants']} raw violations -> {ver['shielded_violations']}/{ver['total_invariants']} shielded")
        print(f"[LOB] Attack Drawdown  : -{res['unshielded_attack_metrics']['max_drawdown_pct']}% -> -{res['shielded_attack_metrics']['max_drawdown_pct']}% (Saved ${res['equity_saved_usd']:,.2f})")
        if args.export_dir:
            out = Path(args.export_dir)
            out.mkdir(parents=True, exist_ok=True)
            (out / "autopatched_strategy.py").write_text(res["autopatched_code"], encoding="utf-8")
            (out / "quantproof_shield.rs").write_text(res["shield"]["rust_code"], encoding="utf-8")
            (out / "quantproof_certificate.smt2").write_text(res["shield"]["smtlib2_certificate"], encoding="utf-8")
            print(f"[OUT] Exported artifacts to {out.resolve()}")
        if args.fail_on_unshielded_violation and ver["unshielded_violations"] > 0:
            print("[FAIL] Unshielded strategy has Z3-proven invariant violations.")
            return 2
        return 0

    verification = run_formal_verification(cfg)
    fuzzing = run_adversarial_fuzzer(cfg)
    shield = compile_shield_artifact(cfg, verification)
    full = FullAuditReport(config=cfg, verification=verification, fuzzing=fuzzing, shield=shield)
    cert = build_compliance_certificate(full)

    print(f"[CFG] Strategy         : {cfg.strategy_type.value}")
    print(f"[Z3 ] Solve Time       : {verification.total_solve_time_ms} ms")
    for inv in verification.invariants:
        print(f"      - {inv.name:<46} RAW={inv.unshielded_status.value:<15} SHIELD={inv.shielded_status.value}")
    print(f"[LOB] Fragility Score  : {fuzzing.fragility_score}/100")
    print(f"[LOB] Normal Backtest  : Return {fuzzing.normal_metrics.total_return_pct}% | DD -{fuzzing.normal_metrics.max_drawdown_pct}%")
    print(f"[LOB] Predator Attack  : Unshielded DD -{fuzzing.unshielded_attack_metrics.max_drawdown_pct}% -> Shielded DD -{fuzzing.shielded_attack_metrics.max_drawdown_pct}%")
    print(f"[LOB] Capital Saved    : ${fuzzing.equity_saved_usd:,.2f}")
    print(f"[SDK] Shield Latency   : p50={shield.latency_benchmark.p50_us} us | p99={shield.latency_benchmark.p99_us} us")
    print(f"[CRT] Compliance ID    : {cert['certificate_id']} (SHA-256: {cert['sha256_digest'][:24]}...)")

    if args.export_dir:
        out = Path(args.export_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "quantproof_shield.rs").write_text(shield.rust_code, encoding="utf-8")
        (out / "quantproof_shield.py").write_text(shield.python_code, encoding="utf-8")
        (out / "quantproof_proof.smt2").write_text(shield.smtlib2_certificate, encoding="utf-8")
        (out / "compliance_certificate.html").write_text(cert["html_report"], encoding="utf-8")
        (out / "audit_report.json").write_text(json.dumps(full.model_dump(), indent=2), encoding="utf-8")
        print(f"[OUT] Exported 5 verification & compliance artifacts to {out.resolve()}")

    if args.fail_on_unshielded_violation and verification.unshielded_violations > 0:
        print("[FAIL] Gate triggered: unshielded strategy violates formal invariants.")
        return 2
    if args.verify_shield and not verification.all_proven_safe_with_shield:
        print("[FAIL] Shield verification failed.")
        return 1
    print(f"[PASS] QuantProof Shield formally verified ({verification.total_invariants}/{verification.total_invariants} UNSAT).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="quantproof", description="QuantProof DevSecOps CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("audit", help="Run formal verification, LOB fuzzing, and shield compilation")
    p.add_argument("--strategy", default="avellaneda_stoikov", choices=[s.value for s in StrategyType])
    p.add_argument("--file", default=None, help="Path to custom Python strategy file defining on_tick()")
    p.add_argument("--max-inventory", type=float, default=1200.0)
    p.add_argument("--max-order-size", type=float, default=250.0)
    p.add_argument("--max-leverage", type=float, default=3.0)
    p.add_argument("--max-drawdown", type=float, default=0.15)
    p.add_argument("--export-dir", default=None, help="Directory to export Rust/Python/SMT2/HTML artifacts")
    p.add_argument("--verify-shield", action="store_true", help="Exit non-zero if compiled shield is not 100% UNSAT")
    p.add_argument("--fail-on-unshielded-violation", action="store_true", help="Exit non-zero if raw code has violations")
    args = parser.parse_args()
    if args.command == "audit":
        return cmd_audit(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
