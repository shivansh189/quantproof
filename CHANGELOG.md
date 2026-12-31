# Changelog

All notable milestone releases of **QuantProof** are documented in this file.

## [v2.0.0] — Frontier Research Lab, Full E2EE & Institutional Terminal Overhaul
### Added
- **End-to-End Encryption (E2EE):** Ephemeral **ECDH P-256 (`secp256r1`) + HKDF-SHA256 + AES-256-GCM** encrypted RPC tunnel (`crypto_e2ee.py`, `frontend/src/lib/e2ee.ts`) protecting proprietary trading strategies, CSV datasets, and audit results in transit.
- **Ed25519 Digital Signatures & Tamper Detection:** All compliance certificates are signed with Ed25519 and verifiable via `/api/crypto/verify-certificate` (with live 1-bit tamper simulation in the E2EE Inspector Modal).
- **Encrypted-at-Rest SQLite Vault:** Strategy configs stored in `quantproof_vault.db` are encrypted with AES-256-GCM (`ENC:v1:...`).
- **Frontier Research Lab (9 Peer-Reviewed Papers Implemented Live):**
  - 5-Qubit Statevector Grover/IQAE Quantum Risk Engine (Woerner & Egger 2019; Grinko et al. 2021)
  - Exact Vietoris-Rips $H_0/H_1$ Persistent Homology Crash Radar (Gidea & Katz 2018)
  - Online Adaptive Conformal Inference (ACI) VaR & Wasserstein-1 DRO Worst-Case CVaR (Gibbs & Candès 2021; Mohajerin Esfahani & Kuhn 2018)
  - Cont-Kukanov-Stoikov OFI OLS impact regression & 2-state Markov-Modulated Hawkes burst detector (Cont et al. 2014; Fabre & Muni Toke 2025)
- **Institutional UI Overhaul:** Grouped fixed left sidebar, uncluttered command header, collapsible Risk Bounds ribbon, 6-step Guided Judge Tour, and live E2EE Ciphertext Inspector.
- **Packaging & CI:** Installable Python wheel (`.whl`), source tarball (`.tar.gz`), Shield SDK bundle (`.zip`), GitHub Actions CI/Release workflows, MIT License, Security Policy, and 5 executable walkthrough tests + 9-stage live E2E script.

## [v1.0.0] — Institutional Hardening, True Symbolic AST→Z3 & WebSocket Battle Arena
### Added
- **True Python AST → Z3 Symbolic Transpiler (`symbolic_ast_z3.py`):** Translates user Python `on_tick(...)` expressions directly into Z3 Real/Bool constraints (catching off-by-one threshold bugs like `251` vs `250`), plus 1-click Auto-Patching flipping `4/4 SAT → 4/4 UNSAT`.
- **10-Level Price-Time L2 Order Book (`orderbook_l2.py`):** Exact book-walking VWAP execution, Hawkes self-exciting flow, VPIN toxicity, and Kyle's Lambda.
- **6 Institutional Z3 Invariants:** Added *Multi-Asset Correlation-Spike ($\rho \to 0.99$)* and *Options Short-Gamma/Vega Volatility-Explosion* proofs.
- **Server-Authoritative WebSocket Live Battle Arena (`/ws/arena`)** with interactive shock buttons.
- **Real CSV & Live Public Ticker Replay** (`^NSEI`, `BTCUSDT`, `RELIANCE.NS`, `SPY`) with seamless offline fallback + **4 Calibrated Historical Market Crises**.
- **Anti-Overfitting Audit (`quant_analytics.py`):** Deflated Sharpe Ratio (DSR), Probability of Backtest Overfitting (PBO), and MinTRL.
- **DevSecOps CLI (`quantproof_cli.py`)**, SQLite Audit Vault (`vault.py`), and hardened anti-DoS Python sandbox.

## [v0.1.0] — Core Formal Verification & Adversarial LOB MVP
### Added
- Initial Z3 SMT 4-invariant formal verifier (`Cancel-Replace Race`, `Zero-Vol Fat-Finger`, `Stale-Feed Leverage Solvency`, `4-Step Drawdown BMC`).
- Built-in quantitative strategies (*Avellaneda-Stoikov MM*, *Stat-Arb Mean-Reversion*, *Volatility-Targeted Momentum*).
- Evolutionary Adversarial LOB Predator Fuzzer comparing Normal Backtest vs. Unshielded Collapse vs. Shielded Survival.
- Deterministic Pre-Trade Risk-Shield Compiler emitting microsecond-benchmarked Python & Rust (`.rs`) sidecars and SMT-LIB2 certificates.
