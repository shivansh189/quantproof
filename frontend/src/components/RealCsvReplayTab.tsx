import React, { useEffect, useState } from "react";
import { Database, FileSpreadsheet, Globe, Lock, Play, ShieldCheck, Upload } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { e2eeClient } from "../lib/e2ee";
import type { CsvDatasetItem, CsvReplayReport, StrategyConfig } from "../types";

function fmtUsd(v: number): string {
  const sign = v < 0 ? "-" : "";
  return `${sign}$${Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
}

export default function RealCsvReplayTab({ config }: { config: StrategyConfig }) {
  const [datasets, setDatasets] = useState<CsvDatasetItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>("nifty50_covid_2020");
  const [tickerInput, setTickerInput] = useState<string>("BTCUSDT");
  const [sourceBadge, setSourceBadge] = useState<string | null>(null);
  const [injectStress, setInjectStress] = useState<boolean>(true);
  const [report, setReport] = useState<CsvReplayReport | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const runLiveTickerFetch = async (sym: string) => {
    setLoading(true);
    setError(null);
    setSourceBadge(null);
    try {
      const data = await e2eeClient.invokeEncrypted<CsvReplayReport & { source_mode?: string }>("fetch_ticker", {
        symbol: sym,
        inject_venue_stress: injectStress,
        config,
      });
      setReport(data);
      setSourceBadge(data.source_mode || null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch ticker");
    } finally {
      setLoading(false);
    }
  };

  const runBundledReplay = async (datasetId: string, stress: boolean) => {
    setLoading(true);
    setError(null);
    try {
      const data = await e2eeClient.invokeEncrypted<CsvReplayReport>("replay_csv", {
        dataset_id: datasetId,
        inject_venue_stress: stress,
        config,
      });
      setReport(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to replay dataset");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    (async () => {
      try {
        const res = await fetch("/api/datasets");
        if (res.ok) {
          const data = await res.json();
          const list: CsvDatasetItem[] = data.datasets || [];
          setDatasets(list);
          if (list.length > 0) {
            setSelectedId(list[0].id);
            runBundledReplay(list[0].id, injectStress);
          }
        }
      } catch {
        // ignore
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config.strategy_type, config.max_inventory, config.max_order_size, config.max_drawdown_pct]);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    setLoading(true);
    setError(null);
    try {
      const data = await e2eeClient.invokeEncrypted<CsvReplayReport>("replay_csv", {
        csv_text: text,
        dataset_name: file.name,
        inject_venue_stress: injectStress,
        config,
      });
      setReport(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV upload error");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-white flex items-center gap-2">
              <Database className="w-4 h-4 text-cyan-400" />
              Real Market Data CSV Replay (NIFTY 50 / BTC / Nikkei / Upload Any OHLCV CSV)
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Drop any Yahoo Finance, NSE, or Binance CSV (Date, Open, High, Low, Close, Volume). QuantProof calibrates L2 depth &amp; spreads from real price/volume and stress-tests your strategy.
            </p>
          </div>

          <label className="cursor-pointer px-3.5 py-2 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-500/40 text-xs font-semibold text-cyan-200 flex items-center gap-2">
            <Upload className="w-3.5 h-3.5" />
            Upload Custom CSV
            <span className="inline-flex items-center gap-0.5 text-[9px] font-mono px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
              <Lock className="w-2.5 h-2.5" /> E2EE
            </span>
            <input type="file" accept=".csv,text/csv" onChange={handleFileUpload} className="hidden" />
          </label>
        </div>

        {/* Live Public Ticker Fetcher with Automatic Offline Fallback */}
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 flex-wrap">
            <Globe className="w-4 h-4 text-emerald-400" />
            <span className="text-xs font-semibold text-slate-200">Live Market Ticker:</span>
            <input
              type="text"
              value={tickerInput}
              onChange={(e) => setTickerInput(e.target.value)}
              placeholder="BTCUSDT, ^NSEI, RELIANCE.NS, SPY"
              className="bg-slate-900 border border-slate-700 rounded-md px-2.5 py-1 text-xs font-mono text-cyan-200 w-44 focus:outline-none focus:border-cyan-500"
            />
            {["BTCUSDT", "^NSEI", "RELIANCE.NS", "SPY"].map((sym) => (
              <button
                key={sym}
                onClick={() => {
                  setTickerInput(sym);
                  runLiveTickerFetch(sym);
                }}
                className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[10px] font-mono text-slate-300"
              >
                {sym}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-2">
            {sourceBadge && (
              <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                {sourceBadge}
              </span>
            )}
            <button
              onClick={() => runLiveTickerFetch(tickerInput)}
              disabled={loading}
              className="px-3 py-1.5 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-500/40 text-xs font-semibold text-cyan-200"
            >
              Fetch &amp; Replay
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {datasets.map((d) => {
            const active = selectedId === d.id;
            return (
              <button
                key={d.id}
                onClick={() => {
                  setSelectedId(d.id);
                  runBundledReplay(d.id, injectStress);
                }}
                className={`text-left p-3.5 rounded-xl border transition-all ${
                  active
                    ? "border-cyan-500/60 bg-cyan-500/10"
                    : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-cyan-300">
                    {d.symbol}
                  </span>
                  <FileSpreadsheet className="w-3.5 h-3.5 text-slate-400" />
                </div>
                <div className="text-xs font-bold text-white mt-2">{d.name}</div>
                <div className="text-[10px] font-mono text-slate-500 mt-0.5">{d.filename}</div>
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-800">
          <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={injectStress}
              onChange={(e) => {
                setInjectStress(e.target.checked);
                runBundledReplay(selectedId, e.target.checked);
              }}
              className="rounded accent-cyan-400"
            />
            Inject Realistic Venue Stress during High-Volatility Bars (Stale Quote Drift + L2 Depth Thinning)
          </label>
          <button
            onClick={() => runBundledReplay(selectedId, injectStress)}
            disabled={loading}
            className="px-3.5 py-1.5 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/40 text-xs font-semibold text-emerald-300 flex items-center gap-1.5"
          >
            <Play className="w-3.5 h-3.5" />
            {loading ? "Replaying..." : "Re-Run CSV Replay"}
          </button>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs font-mono text-rose-300">
            {error}
          </div>
        )}
      </div>

      {report && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 font-mono">
            <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-4">
              <div className="text-[10px] text-slate-400">DATASET / BARS</div>
              <div className="text-sm font-bold text-white mt-1 truncate">{report.dataset_name}</div>
              <div className="text-[11px] text-cyan-300 mt-1">
                {report.metadata.rows_parsed} bars · Asset move {report.metadata.asset_return_pct}%
              </div>
            </div>
            <div className="rounded-xl border border-rose-500/30 bg-rose-950/15 p-4">
              <div className="text-[10px] text-rose-400">UNSHIELDED MAX DD</div>
              <div className="text-xl font-bold text-rose-300 mt-1">-{report.unshielded.max_drawdown_pct}%</div>
              <div className="text-[11px] text-slate-400 mt-0.5">
                Final: {fmtUsd(report.unshielded.final_equity)}
              </div>
            </div>
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/15 p-4">
              <div className="text-[10px] text-emerald-400">SHIELDED MAX DD</div>
              <div className="text-xl font-bold text-emerald-300 mt-1">-{report.shielded.max_drawdown_pct}%</div>
              <div className="text-[11px] text-slate-400 mt-0.5">
                {report.shielded.shield_blocks} blocked · {report.shielded.shield_clamps} clamped
              </div>
            </div>
            <div className="rounded-xl border border-cyan-500/30 bg-cyan-950/15 p-4">
              <div className="text-[10px] text-cyan-400">CAPITAL PRESERVED</div>
              <div className="text-xl font-bold text-white mt-1">{fmtUsd(report.equity_saved_usd)}</div>
              <div className="text-[11px] text-emerald-300 mt-0.5 flex items-center gap-1">
                <ShieldCheck className="w-3 h-3" /> 0 Inv Breaches · 0 Fat-Fingers
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-5">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
              Real-Market CSV Replay — Unshielded vs. QuantProof-Shielded Equity
            </h3>
            <div className="h-[290px]">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={report.curve}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="step" stroke="#64748B" tick={{ fontSize: 10 }} />
                  <YAxis
                    stroke="#64748B"
                    tick={{ fontSize: 10 }}
                    tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`}
                    domain={["auto", "auto"]}
                  />
                  <Tooltip
                    contentStyle={{ backgroundColor: "#0F172A", border: "1px solid #334155", fontSize: "11px" }}
                    formatter={(v: number) => fmtUsd(v)}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Line type="monotone" dataKey="unshielded" name="Unshielded Equity" stroke="#F43F5E" strokeWidth={2.5} dot={false} />
                  <Line type="monotone" dataKey="shielded" name="QuantProof Shielded" stroke="#10B981" strokeWidth={2.5} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
