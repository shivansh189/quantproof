<div align="center">

# QuantProof

**End-to-End Encrypted Formal Verification (Z3 SMT), Adversarial 10-Level LOB Fuzzing, Frontier Quantum/Quant Research Lab & Microsecond Pre-Trade Risk-Shield Compiler**

[![License: MIT](https://img.shields.io/badge/License-MIT-10B981.svg?style=flat-square)](./LICENSE)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-quantproof--gold.vercel.app-10B981.svg?style=flat-square&logo=vercel)](https://quantproof-gold.vercel.app)
[![Release](https://img.shields.io/github/v/release/shivansh189/quantproof?style=flat-square&color=06B6D4)](https://github.com/shivansh189/quantproof/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/shivansh189/quantproof/ci.yml?branch=main&style=flat-square&label=CI%20%2B%20Z3%20Proofs)](https://github.com/shivansh189/quantproof/actions)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3B82F6.svg?style=flat-square)](https://www.python.org/)
[![Z3 SMT](https://img.shields.io/badge/Theorem%20Prover-Microsoft%20Z3-8B5CF6.svg?style=flat-square)](https://github.com/Z3Prover/z3)
[![E2EE](https://img.shields.io/badge/E2EE-ECDH%20P--256%20%2B%20AES--256--GCM%20%2B%20Ed25519-10B981.svg?style=flat-square)](./SECURITY.md)

*We mathematically prove whether an algorithmic trading strategy can blow up—discover the cheapest market-microstructure attack that breaks it—and auto-compile a formally verified microsecond pre-trade shield that makes failure states unreachable.*

[Features](#-10-module-institutional-platform) · [Architecture](#-system-architecture) · [Research Papers](#-frontier-research-implemented-9-papers) · [Quick Start](#-quick-start--installation) · [Test Suite Guide](#-executable-walkthrough-test-suite) · [Releases & Packages](#-releases--packages) · [Licenses](#-open-source-licenses--disclosure)

</div>

---

## The Problem: Why Backtests Lie & Desks Blow Up

Algorithmic trading firms validate strategies by replaying **past** historical data. Yet catastrophic losses—like Knight Capital's **$440M loss in 45 minutes**, flash-crash liquidity vacuums, and crypto market-maker liquidations—come from **unseen edge cases**:

1. **Cancel-Replace Concurrency Races** (optimistic order replacement before cancel-ack arrives → double inventory fills)
2. **Zero-Volatility Sizing Singularities** (inverse-volatility sizing `target / sigma` exploding during quiet tape → fat-finger orders)
3. **Stale-Feed Adverse Selection & Post-Gap Margin Insolvency**
4. **Crisis Correlation Spikes ($\rho \to 0.99$) & Short-Gamma/Vega Convexity Blowups**
5. **Arrow's Information Paradox:** Desks cannot send proprietary alpha code over plaintext APIs for external auditing.

**Software security has formal verification & penetration testing. Algorithmic trading had neither—until QuantProof.**

---

## System Architecture

```mermaid
flowchart LR
    UI["React Institutional Terminal\n(WebCrypto ECDH P-256 + AES-256-GCM)"]
    E2EE["E2EE Gateway\n/api/crypto/handshake\n/api/e2ee/invoke"]
    Z3["Z3 SMT Formal Prover\n6 Invariants + True Python\nAST -> Z3 Transpiler"]
    LOB["10-Level L2 Order Book\nHawkes Flow + VPIN +\nEvolutionary Predator Fuzzer"]
    RES["Frontier Research Lab\n5-Qubit IQAE · Vietoris-Rips TDA\nConformal ACI · W1-DRO · CKS OFI"]
    SHIELD["Risk-Shield Compiler\nRust (.rs) · Python (.py) · SMT2\nEd25519 Signed Cert · CI YAML"]
    VAULT["Encrypted SQLite Vault\nAES-256-GCM at Rest\n+ Version Diffing"]

    UI <== "AES-256-GCM\nEnvelopes" ==> E2EE
    UI <== "WebSocket\n/ws/arena" ==> LOB
    E2EE --> Z3
    E2EE --> LOB
    E2EE --> RES
    Z3 --> SHIELD
    LOB --> SHIELD
    SHIELD --> VAULT
```

---

## Verified Benchmark Results (`Avellaneda-Stoikov MM`)

| Verification Stage | Unshielded Strategy | With QuantProof Shield | Proof / Impact |
| :--- | :---: | :---: | :--- |
| **Normal Market Backtest** | `+4.77%` Return, `0.0%` DD | `+4.77%` Return | Exposes the "Backtest Illusion" |
| **Z3 Formal Invariants (6/6)** | **6 / 6 Violated (`SAT`)** | **6 / 6 Proven Safe (`UNSAT`)** | Machine-checkable `.smt2` proof (`~325 ms`) |
| **Adversarial LOB Predator Attack** | **-54.8% Max Drawdown** | **-10.6% Max Drawdown** | **\$39,946 saved** · `0` breaches · `0` fat-fingers |
| **4 Historical Disasters Suite** | Catastrophic cascades | Strictly bounded | **\$51,673 total capital preserved** |
| **5-Qubit Quantum IQAE CVaR₉₅** | `16.55%` tail CVaR | **`3.57%` tail CVaR** | **286.5x** quadratic query efficiency vs. MC |
| **TDA Persistent Homology Radar** | Rolling Vol alerts @ Tick #82 | TDA $L^2$ alerts @ Tick #60 | **+22 ticks early-warning lead** |
| **Online Conformal ACI VaR (95%)** | Static VaR: `80.8%` coverage | **Online ACI: `93.6%` coverage** | Adapts automatically under flash shift |
| **Pre-Trade Runtime Overhead** | — | **`p50 = 1.7 μs` · `p99 < 4 μs`** | **>300,000** order checks/sec |

---

## 10-Module Institutional Platform

1. **Executive Overview** — Normal Backtest vs. Adversarial Attack vs. Shielded Survival + **Deflated Sharpe Ratio (DSR)** & **Probability of Backtest Overfitting (PBO)**.
2. **Live Battle Arena (`/ws/arena`)** — Server-authoritative WebSocket stream powered by a real Python **10-Level Price-Time L2 Order Book**, **Hawkes Self-Exciting Intensity**, **VPIN Toxicity**, and **Kyle's Lambda** with live judge-triggered attack buttons (*COMBO MELTDOWN*, *180ms Stale Quote*, *85% L2 Drain*, *Zero-Vol Lull*, *-8% Flash Sweep*, *Cancel-Replace Race*).
3. **Z3 Formal Prover (6 Invariants)** — Synthesizes exact **SAT counterexample traces** and proves **6/6 UNSAT** across *Cancel-Replace Races*, *Zero-Vol Fat-Fingers*, *Stale-Feed Post-Gap Solvency*, *4-Step Flash Cascades*, *Correlation-Spike ($\rho \to 0.99$)*, and *Options Short-Gamma/Vega Volatility Explosions*.
4. **Adversarial LOB Fuzzer** — Evolutionary Predator Agent minimizing attack cost while maximizing drawdown and breach damage.
5. **Frontier Research Lab (9 Peer-Reviewed Papers)** — Exact implementations of Quantum IQAE, Vietoris-Rips TDA, Conformal ACI, Wasserstein-1 DRO, and CKS OFI / MM-Hawkes.
6. **Real CSV & Live Ticker Replay** — Upload any Yahoo Finance / NSE / Binance OHLCV CSV over E2EE or fetch live tickers (`BTCUSDT`, `^NSEI`, `RELIANCE.NS`, `SPY`) with automatic offline fallback.
7. **Historical Crises Suite** — Calibrated 10-level L2 replays of the *2010 Flash Crash*, *2020 COVID Shock*, *2022 Terra Spiral*, and *2024 Yen Carry Unwind*.
8. **Custom Python Code Lab (True Symbolic AST → Z3 + Auto-Patcher)** — Symbolically compiles user Python AST expressions directly into Z3 Real/Bool constraints (catching even off-by-one bugs like `251` vs `250`) inside an anti-DoS sandbox, with **1-click Auto-Patching** flipping `4/4 SAT → 4/4 UNSAT`.
9. **Shield SDK & Ed25519 Compliance Certificate** — One-click export of **Rust Sidecar (`.rs`)**, **Python SDK (`.py`)**, **Z3 SMT-LIB2 Proof (`.smt2`)**, **GitHub Actions CI (`.yml`)**, and **Ed25519-Signed Printable SEBI/SEC Rule 15c3-5 HTML Certificate**.
10. **End-to-End Encryption & Encrypted Audit Vault** — Live **ECDH P-256 + HKDF-SHA256 + AES-256-GCM** Ciphertext Inspector, **Ed25519** signature verifier + 1-bit tamper simulator, and **AES-256-GCM** encrypted SQLite audit history with run-to-run diffing.

---

## Frontier Research Implemented (9 Papers)

Full mathematical derivations and gap analysis live in [RESEARCH_LITERATURE_REVIEW.md](./RESEARCH_LITERATURE_REVIEW.md).

| Paper | Venue / Year | Implemented Module |
| :--- | :--- | :--- |
| **Passmore & Ignatovich** — *Formal Verification of Financial Algorithms* | CADE 2017 | [verifier.py](./backend/quantproof/verifier.py), [symbolic_ast_z3.py](./backend/quantproof/symbolic_ast_z3.py) |
| **Alshiekh et al.** — *Safe Reinforcement Learning via Shielding* | AAAI 2018 | [shield_compiler.py](./backend/quantproof/shield_compiler.py) |
| **Spooner & Savani** — *Robust Market Making via Adversarial RL* | IJCAI 2020 | [fuzzer.py](./backend/quantproof/fuzzer.py), [lob_engine.py](./backend/quantproof/lob_engine.py) |
| **Woerner & Egger** — *Quantum Risk Analysis* | *npj Quantum Info* 2019 | [research_engines.py](./backend/quantproof/research_engines.py) |
| **Grinko et al.** — *Iterative Quantum Amplitude Estimation (IQAE)* | *npj Quantum Info* 2021 | [research_engines.py](./backend/quantproof/research_engines.py) |
| **Gidea & Katz** — *Topological Data Analysis: Landscapes of Crashes* | *Physica A* 2018 | [research_engines.py](./backend/quantproof/research_engines.py) |
| **Gibbs & Candès** — *Adaptive Conformal Inference Under Distribution Shift* | NeurIPS 2021 | [research_engines.py](./backend/quantproof/research_engines.py) |
| **Mohajerin Esfahani & Kuhn** — *Wasserstein Distributionally Robust Optimization* | *Math. Prog.* 2018 | [research_engines.py](./backend/quantproof/research_engines.py) |
| **Cont, Kukanov & Stoikov** (2014) + **Fabre & Muni Toke** (2025) — *OFI & MM-Hawkes* | *JFE* / arXiv:2502.04027 | [orderbook_l2.py](./backend/quantproof/orderbook_l2.py), [research_engines.py](./backend/quantproof/research_engines.py) |

---

## Quick Start & Installation

### Option A — Install From GitHub Release Package (`.whl`)
Download `quantproof-2.0.0-py3-none-any.whl` from [GitHub Releases](https://github.com/shivansh189/quantproof/releases) and run:
```bash
pip install quantproof-2.0.0-py3-none-any.whl
quantproof audit --strategy avellaneda_stoikov --verify-shield --export-dir ./audit_out
```

### Option B — Run Full Web Platform Locally (Offline-Ready)
```bash
git clone https://github.com/shivansh189/quantproof.git
cd quantproof
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

# Build production React UI (zero external CDN calls)
cd frontend && npm install && npm run build && cd ..

# Launch FastAPI + WebSocket + Production UI
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000** (or double-click `start_quantproof.bat` on Windows).

### Option C — DevSecOps CI/CD CLI
```bash
python quantproof_cli.py audit --strategy avellaneda_stoikov --export-dir ./out --verify-shield
python quantproof_cli.py audit --file my_strategy.py --fail-on-unshielded-violation
```

---

## Executable Walkthrough & Test Suite (26 Tests + 9-Stage E2E)

Our test suite serves as both automated QA and an **executable tour of QuantProof's architecture**:

| Test File | What It Verifies & Explains |
| :--- | :--- |
| [tests/test_showcase_walkthrough.py](./tests/test_showcase_walkthrough.py) | **5 self-documenting walkthrough tests** explaining the Backtest Illusion, 6-Invariant Z3 `SAT→UNSAT`, True Symbolic AST→Z3 threshold detection, 9-Paper Research Lab, and E2EE + Ed25519 signing |
| [tests/test_quantproof.py](./tests/test_quantproof.py) | Core verification, LOB fuzzer, shield latency benchmark, historical crises, custom AST Auto-Patcher, CSV replay, and compliance certificates |
| [tests/test_hardening.py](./tests/test_hardening.py) | Off-by-one symbolic proof (`251` vs `250`), sandbox DoS protection (`while True`, `9**9**9`, >2MB CSV), 10-level L2 exact VWAP, DSR/PBO, offline ticker fallback, SQLite Vault encryption-at-rest, and AES-256-GCM tamper rejection |
| [tests/e2e_live_journey.py](./tests/e2e_live_journey.py) | **9-stage live server verification**: SPA assets, ECDH P-256 handshake, E2EE encrypted RPCs, Ed25519 verify + 1-bit tamper check, encrypted Vault, and live WebSocket `/ws/arena` `COMBO MELTDOWN` |

```bash
python -m pytest -v
python tests/e2e_live_journey.py
```

---

## Releases & Packages

See [CHANGELOG.md](./CHANGELOG.md) and the [GitHub Releases](https://github.com/shivansh189/quantproof/releases) page for versioned milestones and pre-built packages:
- **`v0.1.0`** — Core Z3 Formal Prover (4 Invariants), Adversarial LOB Fuzzer & Rust/Python Shield Compiler
- **`v1.0.0`** — True Python AST → Z3 Symbolic Transpiler, 10-Level L2 Book + Hawkes/VPIN, 6 Z3 Invariants, WebSocket Battle Arena, Real CSV/Ticker Replay, DSR/PBO & SQLite Audit Vault
- **`v2.0.0`** — Frontier 9-Paper Research Lab (5-Qubit Quantum IQAE, Vietoris-Rips TDA, Conformal ACI + W₁-DRO, CKS OFI), Full E2EE (`ECDH P-256 + AES-256-GCM + Ed25519`), Encrypted Vault & Institutional UI Overhaul *(includes `.whl`, `.tar.gz`, and Shield SDK `.zip` release packages)*

---

## Open-Source Licenses & Disclosure

This project is licensed under the **[MIT License](./LICENSE)**.

In compliance with open-source attribution and hackathon disclosure standards, all third-party libraries used by QuantProof are listed below:

| Component | License | Role in QuantProof |
| :--- | :--- | :--- |
| [Z3 Theorem Prover (`z3-solver`)](https://github.com/Z3Prover/z3) | MIT | SMT formal invariant proving & symbolic AST model checking |
| [Python `cryptography`](https://cryptography.io/) | Apache-2.0 / BSD-3-Clause | ECDH P-256, HKDF-SHA256, AES-256-GCM & Ed25519 cryptography |
| [FastAPI](https://fastapi.tiangolo.com/) / [Uvicorn](https://www.uvicorn.org/) / [Pydantic](https://docs.pydantic.dev/) | MIT / BSD-3-Clause | Async REST & WebSocket server, schema validation |
| [WebSockets](https://websockets.readthedocs.io/) | BSD-3-Clause | Server-authoritative Live Battle Arena streaming |
| [NumPy](https://numpy.org/) | BSD-3-Clause | 10-level L2 LOB arrays, 5-qubit IQAE statevector, Vietoris-Rips TDA |
| [React](https://react.dev/) / [Vite](https://vite.dev/) / [Tailwind CSS](https://tailwindcss.com/) | MIT | Offline-ready institutional terminal UI |
| [Recharts](https://recharts.org/) / [Lucide React](https://lucide.dev/) | MIT / ISC | Quantitative charts & iconography |
| [Pytest](https://pytest.org/) | MIT | Automated formal, security & E2E verification suite |
