# QuantProof — Research Literature Review, Gap Analysis & Mathematical Implementation

This document maps the **9 foundational & 2024–2026 frontier research papers** across **Quantitative Finance, Market Microstructure, Formal Methods, Distribution-Free Risk, and Quantum Finance** directly to the algorithms implemented inside **QuantProof**.

---

## 1. The Global State of Research vs. The Unsolved Gap

| # | Research Area | Key Peer-Reviewed Papers | Existing Solution | Remaining Open Problem | How **QuantProof** Solves It |
| :- | :--- | :--- | :--- | :--- | :--- |
| **1** | **Formal Verification of Financial Algorithms** | Passmore & Ignatovich (*CADE 2017*, Imandra); Alshiekh et al. (*AAAI 2018*, Safe RL Shielding) | Formal logic auditing of matching engines & RL action shields in OCaml/temporal logic | Requires custom formal DSLs; mainstream Python trading code is never formally verified pre-trade | **True Python AST → Z3 Symbolic Transpiler** (`symbolic_ast_z3.py`) + 6 institutional Z3 invariants + auto-compiled Rust/Python pre-trade shields |
| **2** | **Adversarial Market Making & Stress Testing** | Spooner & Savani (*IJCAI 2020*, arXiv:2003.01820) | Zero-sum adversarial RL training of Avellaneda-Stoikov market makers | Empirical stress testing alone cannot emit machine-checkable safety certificates | Combines **Evolutionary LOB Predator Fuzzer** (`fuzzer.py`) with **Z3 UNSAT formal proofs** & signed SHA-256 certificates |
| **3** | **Order Flow Imbalance & Hawkes Microstructure** | Cont, Kukanov & Stoikov (*JFE 2014*); Anantha & Jain (*2024*, arXiv:2408.03594, NSE Hawkes OFI); Fabre & Muni Toke (*2025*, arXiv:2502.04027, Markov-Modulated Hawkes) | Linear OFI price-impact laws + multivariate/Markov-switched Hawkes crash & manipulation detection | Rarely unified with real-time 10-level book walking and automated pre-trade circuit breakers | **10-Level L2 OrderBook** + exact **CKS OFI regression** + **Markov-Modulated Hawkes Burst Posterior** (`research_engines.py`, `orderbook_l2.py`) |
| **4** | **Topological Crash Early-Warning (TDA)** | Gidea & Katz (*Physica A 2018*, arXiv:1703.04385, *Landscapes of Crashes*) | Vietoris-Rips persistent homology & Persistence Landscape $L^p$-norms detect market crashes early | Offline academic analysis; not integrated into live risk monitoring dashboards | Live sliding-window **Vietoris-Rips $H_0/H_1$ Persistent Homology** & **Persistence Landscape $L^1/L^2$ Norms** computing exact early-warning lead time vs. volatility |
| **5** | **Distribution-Free Adaptive Tail Risk (ACI)** | Gibbs & Candès (*NeurIPS 2021*, Adaptive Conformal Inference); Temporal Conformal Prediction (*arXiv 2025*) | Online quantile calibration $\alpha_{t+1} = \alpha_t + \gamma(\alpha - \text{err}_t)$ guarantees VaR coverage under arbitrary distribution shift | Parametric Gaussian/GARCH VaR fails violently in flash crashes; ACI isn't paired with execution shields | Live **Online ACI VaR** vs. **Static Parametric VaR** side-by-side breach & coverage audit (`research_engines.py`) |
| **6** | **Distributionally Robust Optimization (Wasserstein DRO)** | Mohajerin Esfahani & Kuhn (*Mathematical Programming 2018*) | Exact convex reformulation of worst-case expected shortfall inside a Wasserstein-1 ambiguity ball $W_1(\mathbb{Q}, \hat{\mathbb{P}}) \le \varepsilon$ | Empirical backtests ignore distribution shift between historical tape and live crisis | Exact **Wasserstein-1 Worst-Case CVaR Frontier** $\text{W-CVaR}_\varepsilon = \text{CVaR}_\alpha + \varepsilon / \alpha$ comparing Unshielded vs. Shielded robustness |
| **7** | **Quantum Risk Analysis (IQAE for VaR & CVaR)** | Woerner & Egger (*npj Quantum Information 2019*); Grinko et al. (*npj Quantum Information 2021*, arXiv:1912.05559, **IQAE**); Stamatopoulos et al. (*arXiv:2404.10088*, 2024) | Quadratic convergence speedup $\mathcal{O}(M^{-1})$ vs. Classical Monte Carlo $\mathcal{O}(M^{-1/2})$ for rare tail-event VaR/CVaR via phase-estimation-free Grover iterations | Standalone quantum circuits disconnected from real strategy execution & adversarial stress testing | Exact **5-Qubit Statevector Grover/IQAE Engine** (`research_engines.py`) computing Quantum VaR/CVaR + live $\mathcal{O}(M^{-1})$ vs. $\mathcal{O}(M^{-1/2})$ convergence proof directly on the audited strategy's loss distribution |
| **8** | **Anti-Overfitting Backtest Statistics** | Bailey & López de Prado (*Journal of Portfolio Management 2014*, Deflated Sharpe Ratio & PBO) | Adjusts Sharpe ratio for skewness, excess kurtosis, sample size, and multiple-testing selection bias | Quant bots with high backtest Sharpe fail out-of-sample due to data snooping | Live **Deflated Sharpe Ratio (DSR)**, **Probability of Backtest Overfitting (PBO)** & **MinTRL** on every audit (`quant_analytics.py`) |

---

## 2. Core Implemented Equations (Direct From Literature)

### A. Iterative Quantum Amplitude Estimation (Woerner-Egger 2019; Grinko et al. 2021)
Encode discretized portfolio losses $L_i$ into $n=5$ qubits ($2^5 = 32$ bins) plus 1 indicator ancilla:
$$\mathcal{A}|0\rangle_n|0\rangle = \sum_{i=0}^{2^n-1} \sqrt{p_i}|i\rangle_n \left(\cos\theta_i|0\rangle + \sin\theta_i|1\rangle\right)$$
With Grover operator $\mathcal{Q} = -\mathcal{A} S_0 \mathcal{A}^\dagger S_\chi$, measuring the ancilla after $k$ applications yields:
$$\mathbb{P}(|1\rangle \mid k) = \sin^2\big((2k+1)\theta_a\big), \quad a = \sin^2(\theta_a)$$
Iterating powers $k_j$ with Chernoff-Hoeffding confidence refinement achieves quadratic error scaling $\epsilon = \mathcal{O}(M^{-1})$ vs. classical Monte Carlo $\mathcal{O}(M^{-1/2})$.

### B. Persistent Homology Landscapes for Crash Detection (Gidea & Katz 2018)
Embed market state vectors $x_t = (r_t, \sigma_t, \text{OFI}_t, \text{Spread}_t) \in \mathbb{R}^4$ over sliding windows $W_t$. Build Vietoris-Rips filtration $\text{VR}_\epsilon(W_t)$, extract exact $H_0$ (MST edge deaths) and $H_1$ (cycle birth-death pairs $(b_i, d_i)$), and evaluate the $L^2$ Persistence Landscape norm:
$$\|\Lambda_t\|_2 = \left(\sum_i \int_{b_i}^{d_i} \left(\min(x - b_i, d_i - x)\right)^2 dx\right)^{1/2} = \left(\sum_i \frac{(d_i - b_i)^3}{12}\right)^{1/2}$$
A sharp spike in $\|\Lambda_t\|_2$ signals a geometric phase transition in market liquidity before price collapse accelerates.

### C. Adaptive Conformal Inference (Gibbs & Candès 2021) & Wasserstein-1 DRO CVaR (Mohajerin Esfahani & Kuhn 2018)
Online conformal VaR level updates after every bar:
$$\alpha_{t+1} = \text{clip}\Big(\alpha_t + \gamma \cdot (\alpha_{\text{target}} - \mathbf{1}\{\ell_t > \widehat{\text{VaR}}_t\}),\ 0.005,\ 0.45\Big)$$
Worst-case Expected Shortfall over all distributions $\mathbb{Q}$ within Wasserstein-1 distance $\varepsilon$ of empirical losses $\hat{\mathbb{P}}_N$:
$$\sup_{\mathbb{Q} : W_1(\mathbb{Q}, \hat{\mathbb{P}}_N) \le \varepsilon} \text{CVaR}_\alpha^{\mathbb{Q}}(L) = \text{CVaR}_\alpha^{\hat{\mathbb{P}}_N}(L) + \frac{\varepsilon}{\alpha}$$

### D. Cont-Kukanov-Stoikov Order Flow Imbalance (2014) & Markov-Modulated Hawkes (Fabre & Muni Toke 2025)
$$e_t = \mathbf{1}_{P_t^B \ge P_{t-1}^B} q_t^B - \mathbf{1}_{P_t^B \le P_{t-1}^B} q_{t-1}^B - \mathbf{1}_{P_t^A \le P_{t-1}^A} q_t^A + \mathbf{1}_{P_t^A \ge P_{t-1}^A} q_{t-1}^A$$
$$\Delta P_t = \beta_{\text{OFI}} \cdot e_t + \epsilon_t, \qquad P(S_t = \text{Manipulative/Burst} \mid \lambda_t, e_t) = \text{HMM-Bayes}(\lambda_t, |e_t|)$$
