import React, { useEffect, useState } from "react";
import {
  Activity,
  Atom,
  BookOpen,
  GitBranch,
  Layers,
  RefreshCw,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { e2eeClient } from "../lib/e2ee";
import type { StrategyConfig } from "../types";

type SubView = "quantum" | "tda" | "conformal" | "cks" | "papers";

interface ResearchSuiteData {
  strategy_type: string;
  papers: { authors: string; title: string; gap: string; implemented_in: string }[];
  quantum_iqae: {
    paper_citation: string;
    cvar_reduction_pct: number;
    unshielded: {
      qubits_register: number;
      total_qubits_with_ancilla: number;
      basis_states: number;
      statevector_norm: number;
      var_95_pct: number;
      quantum_cvar_95_pct: number;
      classical_cvar_95_pct: number;
      tail_exceedance_prob: number;
      iqae_tail_estimate: number;
      iqae_oracle_queries: number;
      equiv_classical_mc_samples: number;
      quadratic_speedup_x: number;
      convergence_curve: {
        round: number;
        grover_power_k: number;
        oracle_queries: number;
        iqae_error: number;
        iqae_bound_O1M: number;
        classical_mc_error: number;
        classical_mc_std_O1sqrtM: number;
      }[];
      quantum_histogram: { state: string; loss_pct: number; prob: number; is_tail: boolean }[];
    };
    shielded: {
      var_95_pct: number;
      quantum_cvar_95_pct: number;
      classical_cvar_95_pct: number;
      quadratic_speedup_x: number;
    };
  };
  tda_persistence: {
    paper_citation: string;
    tda_threshold: number;
    peak_l2_norm: number;
    first_tda_alert_step: number | null;
    first_vol_alert_step: number | null;
    shock_start_step: number;
    early_warning_lead_ticks: number;
    series: {
      step: number;
      tda_l2_norm: number;
      tda_l1_norm: number;
      h1_loops: number;
      rolling_vol_pct: number;
      price: number;
    }[];
  };
  conformal_dro: {
    paper_citation: string;
    target_coverage_pct: number;
    static_var_coverage_pct: number;
    aci_var_coverage_pct: number;
    static_breaches: number;
    aci_breaches: number;
    aci_curve: {
      step: number;
      realized_loss_pct: number;
      static_var_pct: number;
      aci_var_pct: number;
      alpha_t: number;
    }[];
    dro_frontier: {
      wasserstein_eps: number;
      unshielded_wcvar_pct: number;
      shielded_wcvar_pct: number;
    }[];
  };
  cks_mmhawkes: {
    paper_citation: string;
    cks_beta_per_1k_shares: number;
    cks_r_squared: number;
    peak_manipulation_burst_prob_pct: number;
    detected_burst_ticks: number;
    series: {
      step: number;
      ofi: number;
      dp: number;
      burst_regime_prob: number;
      spread_bps: number;
    }[];
  };
}

export default function ResearchLabTab({ config }: { config: StrategyConfig }) {
  const [sub, setSub] = useState<SubView>("quantum");
  const [data, setData] = useState<ResearchSuiteData | null>(null);
  const [loading, setLoading] = useState<boolean>(false);

  const loadSuite = async () => {
    setLoading(true);
    try {
      const res = await e2eeClient.invokeEncrypted<ResearchSuiteData>(
        "research_suite",
        config as unknown as Record<string, unknown>
      );
      setData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSuite();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config.strategy_type, config.max_inventory, config.max_order_size, config.max_drawdown_pct]);

  return (
    <div className="space-y-5">
      {/* Header & Research Sub-Navigation */}
      <div className="rounded-xl border border-indigo-500/35 bg-gradient-to-r from-indigo-950/35 via-[#0B1120] to-[#0B1120] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Atom className="w-5 h-5 text-indigo-400" />
              <h2 className="text-sm font-bold text-white">
                Frontier Quant &amp; Quantum Finance Research Lab (9 Peer-Reviewed Papers Live)
              </h2>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Exact mathematical implementations of Quantum Risk IQAE, Vietoris-Rips Persistent Homology TDA, Adaptive Conformal Inference (ACI), Wasserstein-1 DRO CVaR, and Cont-Kukanov-Stoikov OFI / MM-Hawkes.
            </p>
          </div>
          <button
            onClick={loadSuite}
            disabled={loading}
            className="px-3 py-1.5 rounded-lg bg-indigo-500/20 hover:bg-indigo-500/30 border border-indigo-500/40 text-xs font-semibold text-indigo-200 flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            {loading ? "Computing..." : "Re-Compute Papers"}
          </button>
        </div>

        <div className="flex flex-wrap gap-2">
          {(
            [
              { id: "quantum", label: "1. Quantum IQAE Risk", icon: Atom },
              { id: "tda", label: "2. TDA Crash Homology", icon: GitBranch },
              { id: "conformal", label: "3. Conformal ACI & W-DRO", icon: Layers },
              { id: "cks", label: "4. CKS OFI & MM-Hawkes", icon: Activity },
              { id: "papers", label: "5. Literature Gap Matrix", icon: BookOpen },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            const active = sub === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setSub(item.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all ${
                  active
                    ? "bg-indigo-500 text-white shadow-lg shadow-indigo-500/25"
                    : "bg-slate-900 text-slate-400 border border-slate-800 hover:text-white"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>
      </div>

      {!data && loading && (
        <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-14 text-center text-xs font-mono text-indigo-300">
          Executing 5-Qubit Grover IQAE · Vietoris-Rips H0/H1 Persistence · Online Conformal ACI · CKS OFI Regression...
        </div>
      )}

      {data && (
        <>
          {/* VIEW 1: QUANTUM RISK ANALYSIS (IQAE) */}
          {sub === "quantum" && (
            <div className="space-y-5">
              <div className="text-[11px] font-mono text-indigo-300 bg-indigo-950/30 border border-indigo-500/30 rounded-lg px-3.5 py-2">
                Paper Basis: {data.quantum_iqae.paper_citation}
              </div>

              <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 font-mono">
                <MetricBox
                  label="Quantum Register"
                  value={`${data.quantum_iqae.unshielded.total_qubits_with_ancilla} Qubits (${data.quantum_iqae.unshielded.basis_states} States)`}
                  sub={`||ψ||₂ = ${data.quantum_iqae.unshielded.statevector_norm} (Exact Unit)`}
                  tone="indigo"
                />
                <MetricBox
                  label="Quantum CVaR₉₅ (Raw → Shield)"
                  value={`${data.quantum_iqae.unshielded.quantum_cvar_95_pct}% → ${data.quantum_iqae.shielded.quantum_cvar_95_pct}%`}
                  sub={`-${data.quantum_iqae.cvar_reduction_pct}% tail risk cut`}
                  tone="emerald"
                />
                <MetricBox
                  label="IQAE Quadratic Speedup"
                  value={`${data.quantum_iqae.unshielded.quadratic_speedup_x}x`}
                  sub={`${data.quantum_iqae.unshielded.iqae_oracle_queries.toLocaleString()} Q-queries vs ${data.quantum_iqae.unshielded.equiv_classical_mc_samples.toLocaleString()} MC`}
                  tone="cyan"
                />
                <MetricBox
                  label="Tail Exceedance P(L > VaR)"
                  value={`${(data.quantum_iqae.unshielded.iqae_tail_estimate * 100).toFixed(2)}%`}
                  sub={`Exact: ${(data.quantum_iqae.unshielded.tail_exceedance_prob * 100).toFixed(2)}%`}
                  tone="amber"
                />
              </div>

              <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-5">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-1">
                    Quadratic Convergence Proof: IQAE O(1/M) vs. Classical Monte Carlo O(1/√M)
                  </h3>
                  <p className="text-[11px] text-slate-400 mb-3">
                    Estimation error vs. oracle query budget M using Grover powers k = 0, 1, 3, 7, ... without Quantum Phase Estimation.
                  </p>
                  <div className="h-[250px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={data.quantum_iqae.unshielded.convergence_curve}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                        <XAxis dataKey="oracle_queries" stroke="#64748B" tick={{ fontSize: 10 }} />
                        <YAxis stroke="#64748B" tick={{ fontSize: 10 }} />
                        <Tooltip contentStyle={{ backgroundColor: "#0F172A", border: "1px solid #334155", fontSize: "11px" }} />
                        <Legend wrapperStyle={{ fontSize: "11px" }} />
                        <Line type="monotone" dataKey="classical_mc_std_O1sqrtM" name="Classical MC O(1/√M)" stroke="#F43F5E" strokeWidth={2.2} />
                        <Line type="monotone" dataKey="iqae_bound_O1M" name="IQAE Theoretical O(1/M)" stroke="#818CF8" strokeWidth={2.2} strokeDasharray="4 2" />
                        <Line type="monotone" dataKey="iqae_error" name="IQAE Realized Error" stroke="#10B981" strokeWidth={2.5} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-5">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-1">
                    5-Qubit Amplitude-Encoded Loss Register |ψ⟩ = Σ √pᵢ |i⟩
                  </h3>
                  <p className="text-[11px] text-slate-400 mb-3">
                    Red basis states indicate the VaR₉₅ tail region amplified by Grover reflections for CVaR estimation.
                  </p>
                  <div className="h-[250px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={data.quantum_iqae.unshielded.quantum_histogram}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                        <XAxis dataKey="state" stroke="#64748B" tick={{ fontSize: 9 }} />
                        <YAxis stroke="#64748B" tick={{ fontSize: 10 }} />
                        <Tooltip contentStyle={{ backgroundColor: "#0F172A", border: "1px solid #334155", fontSize: "11px" }} />
                        <Bar dataKey="prob" name="State Probability |αᵢ|²" radius={[4, 4, 0, 0]}>
                          {data.quantum_iqae.unshielded.quantum_histogram.map((entry, idx) => (
                            <Cell key={idx} fill={entry.is_tail ? "#F43F5E" : "#6366F1"} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* VIEW 2: TDA PERSISTENT HOMOLOGY */}
          {sub === "tda" && (
            <div className="space-y-5">
              <div className="text-[11px] font-mono text-cyan-300 bg-cyan-950/30 border border-cyan-500/30 rounded-lg px-3.5 py-2">
                Paper Basis: {data.tda_persistence.paper_citation}
              </div>

              <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 font-mono">
                <MetricBox
                  label="Peak Landscape ||Λ||₂ Norm"
                  value={String(data.tda_persistence.peak_l2_norm)}
                  sub={`Alert threshold: ${data.tda_persistence.tda_threshold}`}
                  tone="cyan"
                />
                <MetricBox
                  label="First TDA Crash Alert"
                  value={data.tda_persistence.first_tda_alert_step !== null ? `Tick #${data.tda_persistence.first_tda_alert_step}` : "None"}
                  sub={`Shock start: Tick #${data.tda_persistence.shock_start_step}`}
                  tone="emerald"
                />
                <MetricBox
                  label="First Rolling-Vol Alert"
                  value={data.tda_persistence.first_vol_alert_step !== null ? `Tick #${data.tda_persistence.first_vol_alert_step}` : "None"}
                  sub="Standard variance lags geometric fractures"
                  tone="amber"
                />
                <MetricBox
                  label="TDA Early-Warning Lead"
                  value={`+${data.tda_persistence.early_warning_lead_ticks} Ticks`}
                  sub="Vietoris-Rips H0/H1 structural warning"
                  tone="indigo"
                />
              </div>

              <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-5">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                  Vietoris-Rips Persistence Landscape L²-Norm vs. Rolling Market Volatility
                </h3>
                <div className="h-[290px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={data.tda_persistence.series}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                      <XAxis dataKey="step" stroke="#64748B" tick={{ fontSize: 10 }} />
                      <YAxis stroke="#64748B" tick={{ fontSize: 10 }} />
                      <Tooltip contentStyle={{ backgroundColor: "#0F172A", border: "1px solid #334155", fontSize: "11px" }} />
                      <Legend wrapperStyle={{ fontSize: "11px" }} />
                      <ReferenceLine y={data.tda_persistence.tda_threshold} stroke="#F59E0B" strokeDasharray="4 4" label={{ value: "TDA 2.2σ Alert", fill: "#F59E0B", fontSize: 10 }} />
                      <Area type="monotone" dataKey="tda_l2_norm" name="TDA Landscape ||Λ||₂ (H0+H1)" stroke="#38BDF8" fill="#38BDF8" fillOpacity={0.22} strokeWidth={2.5} />
                      <Area type="monotone" dataKey="rolling_vol_pct" name="Rolling Volatility (%)" stroke="#F43F5E" fill="#F43F5E" fillOpacity={0.12} strokeWidth={2} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}

          {/* VIEW 3: ADAPTIVE CONFORMAL INFERENCE + WASSERSTEIN DRO */}
          {sub === "conformal" && (
            <div className="space-y-5">
              <div className="text-[11px] font-mono text-emerald-300 bg-emerald-950/30 border border-emerald-500/30 rounded-lg px-3.5 py-2">
                Paper Basis: {data.conformal_dro.paper_citation}
              </div>

              <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 font-mono">
                <MetricBox
                  label="Target VaR Coverage"
                  value={`${data.conformal_dro.target_coverage_pct}%`}
                  sub="Distribution-free guarantee (α = 0.05)"
                  tone="cyan"
                />
                <MetricBox
                  label="Static Parametric VaR"
                  value={`${data.conformal_dro.static_var_coverage_pct}%`}
                  sub={`${data.conformal_dro.static_breaches} tail breaches under regime shift`}
                  tone="rose"
                />
                <MetricBox
                  label="Online Conformal ACI VaR"
                  value={`${data.conformal_dro.aci_var_coverage_pct}%`}
                  sub={`${data.conformal_dro.aci_breaches} breaches (self-calibrating α_t)`}
                  tone="emerald"
                />
                <MetricBox
                  label="W₁-DRO Worst-Case CVaR"
                  value={`${data.conformal_dro.dro_frontier[data.conformal_dro.dro_frontier.length - 1].unshielded_wcvar_pct}% → ${data.conformal_dro.dro_frontier[data.conformal_dro.dro_frontier.length - 1].shielded_wcvar_pct}%`}
                  sub="At Wasserstein shift ε = 0.010"
                  tone="indigo"
                />
              </div>

              <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-5">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                    Online Adaptive Conformal VaR vs. Static Gaussian VaR under Flash Shift
                  </h3>
                  <div className="h-[260px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={data.conformal_dro.aci_curve}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                        <XAxis dataKey="step" stroke="#64748B" tick={{ fontSize: 10 }} />
                        <YAxis stroke="#64748B" tick={{ fontSize: 10 }} unit="%" />
                        <Tooltip contentStyle={{ backgroundColor: "#0F172A", border: "1px solid #334155", fontSize: "11px" }} />
                        <Legend wrapperStyle={{ fontSize: "11px" }} />
                        <Line type="monotone" dataKey="realized_loss_pct" name="Realized Loss (%)" stroke="#F43F5E" strokeWidth={1.8} dot={false} />
                        <Line type="monotone" dataKey="static_var_pct" name="Static Parametric VaR" stroke="#94A3B8" strokeDasharray="4 4" dot={false} />
                        <Line type="monotone" dataKey="aci_var_pct" name="Online Conformal ACI VaR" stroke="#10B981" strokeWidth={2.5} dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-5">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                    Wasserstein-1 DRO Worst-Case CVaR Frontier: sup W₁(Q, P̂) ≤ ε
                  </h3>
                  <div className="h-[260px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={data.conformal_dro.dro_frontier}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                        <XAxis dataKey="wasserstein_eps" stroke="#64748B" tick={{ fontSize: 10 }} />
                        <YAxis stroke="#64748B" tick={{ fontSize: 10 }} unit="%" />
                        <Tooltip contentStyle={{ backgroundColor: "#0F172A", border: "1px solid #334155", fontSize: "11px" }} />
                        <Legend wrapperStyle={{ fontSize: "11px" }} />
                        <Line type="monotone" dataKey="unshielded_wcvar_pct" name="Unshielded W₁-CVaR (%)" stroke="#F43F5E" strokeWidth={2.5} />
                        <Line type="monotone" dataKey="shielded_wcvar_pct" name="QuantProof Shielded W₁-CVaR (%)" stroke="#10B981" strokeWidth={2.5} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* VIEW 4: CKS OFI & MARKOV-MODULATED HAWKES */}
          {sub === "cks" && (
            <div className="space-y-5">
              <div className="text-[11px] font-mono text-amber-300 bg-amber-950/30 border border-amber-500/30 rounded-lg px-3.5 py-2">
                Paper Basis: {data.cks_mmhawkes.paper_citation}
              </div>

              <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 font-mono">
                <MetricBox
                  label="CKS Price-Impact Slope β"
                  value={`${data.cks_mmhawkes.cks_beta_per_1k_shares}`}
                  sub="Price shift per 1,000 sh net OFI"
                  tone="cyan"
                />
                <MetricBox
                  label="CKS Linear Fit R²"
                  value={`${(data.cks_mmhawkes.cks_r_squared * 100).toFixed(1)}%`}
                  sub="Cont-Kukanov-Stoikov ΔP = β·OFI + ε"
                  tone="indigo"
                />
                <MetricBox
                  label="Peak MM-Hawkes Burst Prob"
                  value={`${data.cks_mmhawkes.peak_manipulation_burst_prob_pct}%`}
                  sub="2-State Hidden Markov regime posterior"
                  tone="rose"
                />
                <MetricBox
                  label="Flagged Toxic Burst Ticks"
                  value={`${data.cks_mmhawkes.detected_burst_ticks} ticks`}
                  sub="Posterior P(Burst) ≥ 70%"
                  tone="amber"
                />
              </div>

              <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-5">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                  Markov-Modulated Hawkes Manipulation / Burst Regime Posterior (%) &amp; Spread Shock
                </h3>
                <div className="h-[280px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={data.cks_mmhawkes.series}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                      <XAxis dataKey="step" stroke="#64748B" tick={{ fontSize: 10 }} />
                      <YAxis stroke="#64748B" tick={{ fontSize: 10 }} />
                      <Tooltip contentStyle={{ backgroundColor: "#0F172A", border: "1px solid #334155", fontSize: "11px" }} />
                      <Legend wrapperStyle={{ fontSize: "11px" }} />
                      <ReferenceLine y={70} stroke="#F43F5E" strokeDasharray="4 4" label={{ value: "Burst Alert 70%", fill: "#F43F5E", fontSize: 10 }} />
                      <Area type="monotone" dataKey="burst_regime_prob" name="MM-Hawkes Burst Posterior (%)" stroke="#F43F5E" fill="#F43F5E" fillOpacity={0.22} strokeWidth={2.5} />
                      <Area type="monotone" dataKey="spread_bps" name="Bid-Ask Spread (bps)" stroke="#F59E0B" fill="#F59E0B" fillOpacity={0.12} strokeWidth={1.8} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}

          {/* VIEW 5: FULL PEER-REVIEWED PAPER & GAP MATRIX */}
          {sub === "papers" && (
            <div className="rounded-xl border border-slate-800 bg-[#0B1120] overflow-hidden">
              <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between">
                <h3 className="text-xs font-bold uppercase tracking-wider text-indigo-300 flex items-center gap-2">
                  <TrendingUp className="w-4 h-4" />
                  Global Quant &amp; Quantum Finance Literature Matrix — Implemented Inside QuantProof
                </h3>
                <span className="text-[11px] font-mono text-emerald-400 flex items-center gap-1">
                  <ShieldCheck className="w-3.5 h-3.5" /> 9 Landmark Papers Integrated
                </span>
              </div>
              <div className="divide-y divide-slate-800/80">
                {data.papers.map((p, idx) => (
                  <div key={idx} className="p-4 space-y-1.5 hover:bg-slate-900/40">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-bold text-white">{p.title}</span>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                        {p.authors}
                      </span>
                    </div>
                    <div className="text-xs text-rose-300/90">
                      <strong>Unsolved Gap:</strong> {p.gap}
                    </div>
                    <div className="text-xs text-emerald-300">
                      <strong>QuantProof Implementation:</strong> {p.implemented_in}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function MetricBox({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: string;
  sub: string;
  tone: "indigo" | "emerald" | "cyan" | "amber" | "rose";
}) {
  const color = {
    indigo: "border-indigo-500/30 bg-indigo-950/20 text-indigo-300",
    emerald: "border-emerald-500/30 bg-emerald-950/20 text-emerald-300",
    cyan: "border-cyan-500/30 bg-cyan-950/20 text-cyan-300",
    amber: "border-amber-500/30 bg-amber-950/20 text-amber-300",
    rose: "border-rose-500/30 bg-rose-950/20 text-rose-300",
  }[tone];
  return (
    <div className={`rounded-xl border p-4 ${color}`}>
      <div className="text-[10px] uppercase tracking-wider opacity-80">{label}</div>
      <div className="text-base font-bold text-white mt-1 tabular-nums">{value}</div>
      <div className="text-[10px] text-slate-400 mt-1">{sub}</div>
    </div>
  );
}
