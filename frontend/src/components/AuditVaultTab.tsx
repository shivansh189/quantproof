import React, { useEffect, useState } from "react";
import { ArrowRight, GitCompare, History, Lock, RefreshCw, ShieldCheck } from "lucide-react";

interface VaultRun {
  id: number;
  created_at: string;
  run_kind: string;
  strategy_type: string;
  certificate_id: string;
  sha256_digest: string;
  total_invariants: number;
  unshielded_violations: number;
  shielded_violations: number;
  fragility_score: number;
  unshielded_dd_pct: number;
  shielded_dd_pct: number;
  equity_saved_usd: number;
  p99_us: number;
  encrypted_at_rest?: boolean;
}

interface DiffResult {
  run_a: VaultRun;
  run_b: VaultRun;
  deltas: {
    unshielded_violations_delta: number;
    fragility_delta: number;
    unshielded_dd_delta_pct: number;
    shielded_dd_delta_pct: number;
    equity_saved_delta_usd: number;
    p99_us_delta: number;
  };
}

function fmtUsd(v: number): string {
  const sign = v < 0 ? "-" : "";
  return `${sign}$${Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
}

export default function AuditVaultTab() {
  const [runs, setRuns] = useState<VaultRun[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [selA, setSelA] = useState<number | null>(null);
  const [selB, setSelB] = useState<number | null>(null);
  const [diff, setDiff] = useState<DiffResult | null>(null);

  const loadHistory = async () => {
    setLoading(true);
    try {
      const res = await fetch("/api/vault/history?limit=25");
      if (res.ok) {
        const data = await res.json();
        const list: VaultRun[] = data.runs || [];
        setRuns(list);
        if (list.length >= 2 && selA === null && selB === null) {
          setSelA(list[1].id);
          setSelB(list[0].id);
        }
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHistory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (selA !== null && selB !== null && selA !== selB) {
      fetch(`/api/vault/diff?run_a=${selA}&run_b=${selB}`)
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => setDiff(d))
        .catch(() => {});
    } else {
      setDiff(null);
    }
  }, [selA, selB]);

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-white flex items-center gap-2">
              <History className="w-4 h-4 text-cyan-400" />
              Persistent SQLite Audit Vault &amp; Version Diffing
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Every formal audit is cryptographically signed (SHA-256) and stored locally in SQLite so desks can track risk regressions across strategy versions.
            </p>
          </div>
          <button
            onClick={loadHistory}
            disabled={loading}
            className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-cyan-400 ${loading ? "animate-spin" : ""}`} />
            Refresh Vault
          </button>
        </div>

        {runs.length >= 2 && (
          <div className="rounded-lg border border-cyan-500/30 bg-cyan-950/15 p-3.5 flex flex-wrap items-center gap-3 text-xs font-mono">
            <span className="text-cyan-300 font-bold flex items-center gap-1.5">
              <GitCompare className="w-4 h-4" /> Compare Runs:
            </span>
            <select
              value={selA ?? ""}
              onChange={(e) => setSelA(Number(e.target.value))}
              className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-xs text-white"
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  #{r.id} · {r.strategy_type} ({r.certificate_id})
                </option>
              ))}
            </select>
            <ArrowRight className="w-3.5 h-3.5 text-slate-500" />
            <select
              value={selB ?? ""}
              onChange={(e) => setSelB(Number(e.target.value))}
              className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-xs text-white"
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  #{r.id} · {r.strategy_type} ({r.certificate_id})
                </option>
              ))}
            </select>
          </div>
        )}

        {diff && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 font-mono">
            <DiffCard label="Fragility Δ" val={`${diff.deltas.fragility_delta >= 0 ? "+" : ""}${diff.deltas.fragility_delta}`} />
            <DiffCard label="Unshielded DD Δ" val={`${diff.deltas.unshielded_dd_delta_pct >= 0 ? "+" : ""}${diff.deltas.unshielded_dd_delta_pct}%`} />
            <DiffCard label="Equity Saved Δ" val={`${diff.deltas.equity_saved_delta_usd >= 0 ? "+" : ""}${fmtUsd(diff.deltas.equity_saved_delta_usd)}`} />
            <DiffCard label="Shield p99 Δ" val={`${diff.deltas.p99_us_delta >= 0 ? "+" : ""}${diff.deltas.p99_us_delta} μs`} />
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-800 bg-[#0B1120] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left font-mono">
            <thead className="bg-slate-900/80 text-slate-400 text-[11px]">
              <tr>
                <th className="px-4 py-2.5">Run</th>
                <th className="px-4 py-2.5">Certificate</th>
                <th className="px-4 py-2.5">Strategy</th>
                <th className="px-4 py-2.5">Z3 Proofs</th>
                <th className="px-4 py-2.5">Fragility</th>
                <th className="px-4 py-2.5">Attack DD (Raw → Shield)</th>
                <th className="px-4 py-2.5">Saved</th>
                <th className="px-4 py-2.5">Timestamp (UTC)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 tabular-nums">
              {runs.map((r) => (
                <tr key={r.id} className="hover:bg-slate-900/40">
                  <td className="px-4 py-2.5 text-slate-400">#{r.id}</td>
                  <td className="px-4 py-2.5 text-cyan-300 font-semibold">
                    <div className="flex items-center gap-1.5">
                      <span>{r.certificate_id}</span>
                      {r.encrypted_at_rest && (
                        <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/30 text-[9px] text-emerald-300">
                          <Lock className="w-2.5 h-2.5" /> AES-256
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-2.5 text-white">{r.strategy_type}</td>
                  <td className="px-4 py-2.5 text-emerald-400">
                    <span className="inline-flex items-center gap-1">
                      <ShieldCheck className="w-3.5 h-3.5" />
                      {r.total_invariants - r.shielded_violations}/{r.total_invariants} UNSAT
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-rose-300">{r.fragility_score}/100</td>
                  <td className="px-4 py-2.5">
                    <span className="text-rose-400">-{r.unshielded_dd_pct}%</span> →{" "}
                    <span className="text-emerald-400">-{r.shielded_dd_pct}%</span>
                  </td>
                  <td className="px-4 py-2.5 text-emerald-300 font-bold">{fmtUsd(r.equity_saved_usd)}</td>
                  <td className="px-4 py-2.5 text-slate-500 text-[10px]">{r.created_at}</td>
                </tr>
              ))}
              {runs.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                    No persisted audits yet — click &quot;Run Full QuantProof Audit&quot; to record your first signed run.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function DiffCard({ label, val }: { label: string; val: string }) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
      <div className="text-[10px] text-slate-500">{label}</div>
      <div className="text-sm font-bold text-white mt-0.5">{val}</div>
    </div>
  );
}
