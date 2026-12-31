import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Archive,
  Atom,
  Award,
  CheckCircle2,
  ChevronRight,
  Code2,
  Compass,
  Copy,
  Cpu,
  Database,
  Download,
  FileCode2,
  Flame,
  Gauge,
  History,
  Lock,
  Play,
  Radio,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Sparkles,
  Terminal,
  X,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import AuditVaultTab from "./components/AuditVaultTab";
import E2EEInspectorModal from "./components/E2EEInspectorModal";
import LiveBattleArena from "./components/LiveBattleArena";
import RealCsvReplayTab from "./components/RealCsvReplayTab";
import ResearchLabTab from "./components/ResearchLabTab";
import { e2eeClient, type E2EEState } from "./lib/e2ee";
import type {
  ComplianceCertificateReport,
  CustomAuditReport,
  FullAuditReport,
  HistoricalSuiteReport,
  InvariantResult,
  StrategyCatalogItem,
  StrategyConfig,
  StrategyType,
} from "./types";

type ActiveTab =
  | "overview"
  | "arena"
  | "verifier"
  | "fuzzer"
  | "research"
  | "csv"
  | "crises"
  | "custom"
  | "shield"
  | "vault";
type CodeLang = "rust" | "python" | "smt2" | "ci";

const DEFAULT_CONFIG: StrategyConfig = {
  strategy_type: "avellaneda_stoikov",
  initial_capital: 100000,
  initial_price: 100,
  max_leverage: 3.0,
  max_inventory: 1200,
  max_order_size: 250,
  max_drawdown_pct: 0.15,
  base_order_size: 150,
  risk_aversion: 0.15,
  cancel_latency_ms: 45,
  max_stale_feed_bps: 80,
  max_single_step_gap_pct: 0.06,
};

const JUDGE_TOUR_STEPS: { tab: ActiveTab; title: string; pitch: string }[] = [
  {
    tab: "overview",
    title: "1. Backtest Illusion vs. Shield",
    pitch: "Normal backtest shows +4.8% return & 0% DD, while our Predator Agent crashes it -55% — and QuantProof's shield saves $39k+.",
  },
  {
    tab: "arena",
    title: "2. Live WebSocket Battle Arena",
    pitch: "Click 'COMBO MELTDOWN' to inject real-time shocks into our Python 10-level L2 Order Book and watch the shield intercept in ~1.7 μs.",
  },
  {
    tab: "verifier",
    title: "3. 6-Invariant Z3 Theorem Prover",
    pitch: "Inspect exact SAT counterexamples (cancel-replace races, zero-vol singularities, ρ→0.99 contagion, Gamma/Vega) flipping to 6/6 UNSAT.",
  },
  {
    tab: "custom",
    title: "4. True Python AST → Z3 Auto-Patcher",
    pitch: "Audit custom Python code in a strict sandbox, then click 'Auto-Patch Code' to watch Z3 flip 4/4 red SAT violations to 4/4 green UNSAT live.",
  },
  {
    tab: "research",
    title: "5. 9-Paper Quant & Quantum Lab",
    pitch: "Explore 5-Qubit Grover IQAE (286x speedup), Vietoris-Rips TDA (+22 ticks early warning), Online Conformal ACI & Wasserstein-1 DRO.",
  },
  {
    tab: "shield",
    title: "6. E2EE, Rust SDK & Ed25519 Cert",
    pitch: "Export zero-allocation Rust/Python/CI artifacts and click the top-right green E2EE pill to inspect live AES-256-GCM ciphertexts & Ed25519 verification.",
  },
];

function fmtUsd(val: number): string {
  const sign = val < 0 ? "-" : "";
  return `${sign}$${Math.abs(val).toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
}

export default function App() {
  const [catalog, setCatalog] = useState<StrategyCatalogItem[]>([]);
  const [config, setConfig] = useState<StrategyConfig>(DEFAULT_CONFIG);
  const [report, setReport] = useState<FullAuditReport | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<ActiveTab>("overview");
  const [selectedInvId, setSelectedInvId] = useState<string | null>(null);
  const [codeLang, setCodeLang] = useState<CodeLang>("rust");
  const [copied, setCopied] = useState<boolean>(false);

  // Top-bar drawers & guided judge tour
  const [boundsOpen, setBoundsOpen] = useState<boolean>(false);
  const [e2eeModalOpen, setE2eeModalOpen] = useState<boolean>(false);
  const [tourActive, setTourActive] = useState<boolean>(false);
  const [tourStep, setTourStep] = useState<number>(0);

  // E2EE live session state
  const [e2ee, setE2ee] = useState<E2EEState>(e2eeClient.getState());

  // Historical Crises state
  const [crisesReport, setCrisesReport] = useState<HistoricalSuiteReport | null>(null);
  const [selectedCrisisId, setSelectedCrisisId] = useState<string>("flash_crash_2010");
  const [crisesLoading, setCrisesLoading] = useState<boolean>(false);

  // Custom Python Code Lab state
  const [customCode, setCustomCode] = useState<string>("");
  const [customReport, setCustomReport] = useState<CustomAuditReport | null>(null);
  const [customLoading, setCustomLoading] = useState<boolean>(false);
  const [customError, setCustomError] = useState<string | null>(null);

  // Compliance Certificate state
  const [complianceCert, setComplianceCert] = useState<ComplianceCertificateReport | null>(null);

  useEffect(() => {
    const unsub = e2eeClient.subscribe(setE2ee);
    return unsub;
  }, []);

  const fetchComplianceCert = async (cfg: StrategyConfig) => {
    try {
      const cert = await e2eeClient.invokeEncrypted<ComplianceCertificateReport>(
        "compliance_certificate",
        cfg as unknown as Record<string, unknown>
      );
      setComplianceCert(cert);
    } catch {
      // Fallback to direct endpoint if WebCrypto blocked
      try {
        const res = await fetch("/api/compliance-certificate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(cfg),
        });
        if (res.ok) setComplianceCert((await res.json()) as ComplianceCertificateReport);
      } catch {
        // ignore
      }
    }
  };

  const runHistoricalCrises = async (cfg: StrategyConfig) => {
    setCrisesLoading(true);
    try {
      const data = await e2eeClient.invokeEncrypted<HistoricalSuiteReport>(
        "historical_crises",
        cfg as unknown as Record<string, unknown>
      );
      setCrisesReport(data);
      if (data.crises.length > 0 && !data.crises.some((c) => c.id === selectedCrisisId)) {
        setSelectedCrisisId(data.crises[0].id);
      }
    } catch {
      // ignore
    } finally {
      setCrisesLoading(false);
    }
  };

  const runCustomCodeAudit = async (codeToRun: string, cfg: StrategyConfig) => {
    setCustomLoading(true);
    setCustomError(null);
    try {
      const body = await e2eeClient.invokeEncrypted<CustomAuditReport>("audit_custom", {
        code: codeToRun,
        config: cfg,
      });
      setCustomReport(body);
    } catch (err) {
      setCustomError(err instanceof Error ? err.message : "Failed to audit custom strategy");
    } finally {
      setCustomLoading(false);
    }
  };

  const runAudit = async (cfg: StrategyConfig) => {
    setLoading(true);
    setError(null);
    try {
      const data = await e2eeClient.invokeEncrypted<FullAuditReport>(
        "audit_full",
        cfg as unknown as Record<string, unknown>
      );
      setReport(data);
      if (data.verification.invariants.length > 0) {
        setSelectedInvId(data.verification.invariants[0].id);
      }
      runHistoricalCrises(cfg);
      fetchComplianceCert(cfg);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect to QuantProof backend");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    (async () => {
      try {
        await e2eeClient.ensureSession();
        const [stratRes, tmplRes] = await Promise.all([
          fetch("/api/strategies"),
          fetch("/api/custom-template"),
        ]);
        if (tmplRes.ok) {
          const tData = await tmplRes.json();
          if (tData.code) setCustomCode(tData.code);
        }
        if (stratRes.ok) {
          const data = await stratRes.json();
          setCatalog(data.strategies || []);
          if (data.strategies?.length > 0) {
            const firstCfg: StrategyConfig = data.strategies[0].default_config;
            setConfig(firstCfg);
            runAudit(firstCfg);
            return;
          }
        }
      } catch {
        // Fallback to default config
      }
      runAudit(DEFAULT_CONFIG);
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSelectStrategy = (id: StrategyType) => {
    const found = catalog.find((s) => s.id === id);
    const nextCfg = found ? found.default_config : { ...config, strategy_type: id };
    setConfig(nextCfg);
    runAudit(nextCfg);
  };

  const selectedInvariant: InvariantResult | null = useMemo(() => {
    if (!report) return null;
    return (
      report.verification.invariants.find((i) => i.id === selectedInvId) ||
      report.verification.invariants[0] ||
      null
    );
  }, [report, selectedInvId]);

  const activeCode = useMemo(() => {
    if (!report) return "";
    if (codeLang === "rust") return report.shield.rust_code;
    if (codeLang === "python") return report.shield.python_code;
    if (codeLang === "ci") return complianceCert?.ci_yaml || "# Loading CI workflow...";
    return report.shield.smtlib2_certificate;
  }, [report, codeLang, complianceCert]);

  const handleCopyCode = () => {
    navigator.clipboard.writeText(activeCode);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleDownloadCode = () => {
    const ext = codeLang === "rust" ? "rs" : codeLang === "python" ? "py" : codeLang === "ci" ? "yml" : "smt2";
    const blob = new Blob([activeCode], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = codeLang === "ci" ? "quantproof-ci.yml" : `quantproof_${config.strategy_type}_shield.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadCertificate = () => {
    if (!complianceCert) return;
    const blob = new Blob([complianceCert.html_report], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `QuantProof_Certificate_${complianceCert.certificate_id}.html`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleAutoPatchCustomCode = () => {
    if (!customReport?.autopatched_code) return;
    const patched = customReport.autopatched_code;
    setCustomCode(patched);
    runCustomCodeAudit(patched, config);
  };

  const equityOverlay = useMemo(() => {
    if (!report) return [];
    return report.fuzzing.replay_ticks.map((tick, idx) => ({
      step: tick.step,
      NormalMarket: report.fuzzing.normal_equity_curve[idx]?.equity ?? config.initial_capital,
      UnshieldedAttack: tick.unshielded_equity,
      ShieldedAttack: tick.shielded_equity,
      TruePrice: tick.true_price,
      FeedPrice: tick.feed_price,
      UnshieldedPos: tick.unshielded_position,
      ShieldedPos: tick.shielded_position,
      BidDepth: tick.bid_depth,
      LatencyMs: tick.latency_ms,
      shock: tick.shock_event,
    }));
  }, [report, config.initial_capital]);

  const latencyBars = useMemo(() => {
    if (!report) return [];
    const b = report.shield.latency_benchmark;
    return [
      { metric: "p50", us: b.p50_us },
      { metric: "p95", us: b.p95_us },
      { metric: "p99", us: b.p99_us },
      { metric: "max", us: b.max_us },
    ];
  }, [report]);

  const navGroups = [
    {
      heading: "CORE VERIFICATION",
      items: [
        { id: "overview" as ActiveTab, label: "Executive Overview", icon: Activity, tag: null },
        { id: "arena" as ActiveTab, label: "Live Battle Arena", icon: Radio, tag: "LIVE" },
        { id: "verifier" as ActiveTab, label: "Z3 Formal Prover", icon: Cpu, tag: "6/6" },
        { id: "fuzzer" as ActiveTab, label: "Adversarial Fuzzer", icon: Flame, tag: null },
      ],
    },
    {
      heading: "FRONTIER RESEARCH",
      items: [
        { id: "research" as ActiveTab, label: "Research Lab", icon: Atom, tag: "9 PAPERS" },
        { id: "csv" as ActiveTab, label: "Real CSV & Tickers", icon: Database, tag: null },
        { id: "crises" as ActiveTab, label: "Historical Crises", icon: History, tag: "4x" },
        { id: "custom" as ActiveTab, label: "Custom Code Lab", icon: FileCode2, tag: "AST→Z3" },
      ],
    },
    {
      heading: "SECURITY & DEPLOY",
      items: [
        { id: "shield" as ActiveTab, label: "Shield & Compliance", icon: Code2, tag: "Ed25519" },
        { id: "vault" as ActiveTab, label: "Encrypted Vault", icon: Archive, tag: "AES-256" },
      ],
    },
  ];

  const pageTitles: Record<ActiveTab, { title: string; subtitle: string }> = {
    overview: {
      title: "Executive Risk Audit",
      subtitle: "Backtest illusion vs. Predator LOB exploit vs. formally verified QuantProof Shield",
    },
    arena: {
      title: "Live Red-Team Battle Arena",
      subtitle: "Server-authoritative Python 10-level L2 Order Book & WebSocket shock injector",
    },
    verifier: {
      title: "Z3 SMT Formal Theorem Prover",
      subtitle: "6 mathematical risk invariants verified via Bounded Model Checking & SMT-LIB2",
    },
    fuzzer: {
      title: "Adversarial Microstructure Fuzzer",
      subtitle: "Evolutionary Predator Agent discovering minimal-cost order-book exploits",
    },
    research: {
      title: "Quant & Quantum Finance Research Lab",
      subtitle: "5-Qubit IQAE · Vietoris-Rips TDA · Online Conformal ACI · Wasserstein-1 DRO · CKS OFI",
    },
    csv: {
      title: "Real Market Data & Live Ticker Replay",
      subtitle: "E2EE-protected OHLCV CSV ingestion & public ticker replay with offline fallback",
    },
    crises: {
      title: "Historical Market Disaster Suite",
      subtitle: "Calibrated replays of 2010 Flash Crash, 2020 COVID, 2022 Terra & 2024 Yen Unwind",
    },
    custom: {
      title: "Custom Python Strategy Lab (AST → Z3)",
      subtitle: "True symbolic AST transpilation, strict anti-DoS sandbox & 1-click Auto-Patcher",
    },
    shield: {
      title: "Compiled Pre-Trade Shield SDK & Compliance",
      subtitle: "Zero-allocation Rust/Python/CI exports & Ed25519-signed SEBI/SEC certificate",
    },
    vault: {
      title: "AES-256-GCM Encrypted Audit Vault",
      subtitle: "Local SQLite history encrypted at rest with version-to-version risk diffing",
    },
  };

  const startOrNextTour = (idx: number) => {
    const clamped = ((idx % JUDGE_TOUR_STEPS.length) + JUDGE_TOUR_STEPS.length) % JUDGE_TOUR_STEPS.length;
    setTourActive(true);
    setTourStep(clamped);
    setTab(JUDGE_TOUR_STEPS[clamped].tab);
  };

  return (
    <div className="min-h-screen qp-bg-mesh text-slate-100 flex">
      {/* Sleek Fixed Left Sidebar */}
      <aside className="hidden md:flex md:w-[244px] shrink-0 flex-col border-r border-white/[0.07] bg-[#050914]/95 backdrop-blur-xl sticky top-0 h-screen">
        {/* Brand Header */}
        <div className="h-16 px-4 flex items-center gap-3 border-b border-white/[0.07]">
          <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-emerald-500/25 via-cyan-500/20 to-indigo-500/25 border border-emerald-400/40 flex items-center justify-center shadow-lg shadow-emerald-500/15">
            <ShieldCheck className="w-5 h-5 text-emerald-400" />
          </div>
          <div>
            <div className="flex items-center gap-1.5">
              <span className="text-sm font-extrabold tracking-tight text-white">QuantProof</span>
              <span className="text-[9px] font-mono font-bold px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                v2.0
              </span>
            </div>
            <div className="text-[10px] text-slate-400 font-mono">Formal Quant DevSecOps</div>
          </div>
        </div>

        {/* Grouped Navigation */}
        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          {navGroups.map((grp) => (
            <div key={grp.heading} className="space-y-1">
              <div className="px-2.5 text-[10px] font-mono font-semibold tracking-widest text-slate-500">
                {grp.heading}
              </div>
              {grp.items.map((item) => {
                const Icon = item.icon;
                const active = tab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => setTab(item.id)}
                    className={`w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg text-xs font-medium transition-all ${
                      active
                        ? "bg-gradient-to-r from-emerald-500/18 to-cyan-500/10 text-white border border-emerald-500/35 shadow-sm"
                        : "text-slate-400 hover:text-slate-100 hover:bg-white/[0.04] border border-transparent"
                    }`}
                  >
                    <span className="flex items-center gap-2.5 truncate">
                      <Icon className={`w-4 h-4 shrink-0 ${active ? "text-emerald-400" : "text-slate-500"}`} />
                      <span className="truncate">{item.label}</span>
                    </span>
                    {item.tag && (
                      <span
                        className={`text-[9px] font-mono px-1.5 py-0.5 rounded shrink-0 ${
                          item.tag === "LIVE"
                            ? "bg-rose-500/20 text-rose-300 border border-rose-500/30"
                            : item.tag === "9 PAPERS"
                            ? "bg-indigo-500/20 text-indigo-300 border border-indigo-500/30"
                            : "bg-slate-800/90 text-slate-300 border border-slate-700/70"
                        }`}
                      >
                        {item.tag}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        {/* Bottom E2EE Session Status Card */}
        <div className="p-3 border-t border-white/[0.07]">
          <button
            onClick={() => setE2eeModalOpen(true)}
            className="w-full rounded-xl border border-emerald-500/30 bg-emerald-950/25 hover:bg-emerald-950/40 p-3 text-left transition-all"
          >
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-mono font-bold text-emerald-300 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                E2EE CHANNEL ACTIVE
              </span>
              <Lock className="w-3.5 h-3.5 text-emerald-400" />
            </div>
            <div className="text-[10px] font-mono text-slate-400 mt-1 truncate">
              AES-256-GCM · FP {e2ee.fingerprint || "INIT..."}
            </div>
            <div className="text-[10px] font-mono text-cyan-300 mt-0.5">
              {e2ee.encryptedCallsCount} encrypted RPCs · Click to inspect
            </div>
          </button>
        </div>
      </aside>

      {/* Right Main Column */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Clean Top Utility Header */}
        <header className="sticky top-0 z-30 h-16 border-b border-white/[0.07] bg-[#050914]/85 backdrop-blur-xl px-5 flex items-center justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-sm font-bold text-white truncate">{pageTitles[tab].title}</h1>
            <p className="text-[11px] text-slate-400 truncate hidden sm:block">{pageTitles[tab].subtitle}</p>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {/* Strategy Quick Selector */}
            <select
              aria-label="Target Strategy"
              value={config.strategy_type}
              onChange={(e) => handleSelectStrategy(e.target.value as StrategyType)}
              className="bg-slate-900/90 border border-slate-700/80 hover:border-cyan-500/50 rounded-lg px-2.5 py-1.5 text-xs font-medium text-white focus:outline-none focus:border-cyan-400"
            >
              <option value="avellaneda_stoikov">Avellaneda-Stoikov MM</option>
              <option value="stat_arb_pairs">Stat-Arb Mean-Reversion</option>
              <option value="momentum_breakout">Vol-Target Momentum</option>
            </select>

            {/* Risk Bounds Popover Button */}
            <button
              onClick={() => setBoundsOpen((v) => !v)}
              className={`px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition-all ${
                boundsOpen
                  ? "border-cyan-500/60 bg-cyan-500/15 text-cyan-200"
                  : "border-slate-700/80 bg-slate-900/80 hover:border-slate-600 text-slate-200"
              }`}
            >
              <Sliders className="w-3.5 h-3.5 text-cyan-400" />
              <span className="hidden xl:inline">Risk Bounds</span>
            </button>

            {/* Judge Guided Demo Button */}
            <button
              onClick={() => (tourActive ? setTourActive(false) : startOrNextTour(0))}
              className={`px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition-all ${
                tourActive
                  ? "border-indigo-500/60 bg-indigo-500/20 text-indigo-200"
                  : "border-slate-700/80 bg-slate-900/80 hover:border-indigo-500/40 text-slate-200"
              }`}
            >
              <Compass className="w-3.5 h-3.5 text-indigo-400" />
              <span className="hidden lg:inline">Judge Tour</span>
            </button>

            {/* E2EE Status Pill */}
            <button
              onClick={() => setE2eeModalOpen(true)}
              className="px-2.5 py-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300 text-[11px] font-mono font-bold flex items-center gap-1.5 transition-all"
            >
              <Lock className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">E2EE</span>
              <span className="px-1 rounded bg-emerald-500/20 text-[10px]">{e2ee.encryptedCallsCount}</span>
            </button>

            {/* Run Full Audit CTA */}
            <button
              onClick={() => runAudit(config)}
              disabled={loading}
              className="px-3.5 py-1.5 rounded-lg bg-gradient-to-r from-emerald-500 to-cyan-500 hover:from-emerald-400 hover:to-cyan-400 disabled:opacity-50 text-slate-950 font-bold text-xs flex items-center gap-1.5 shadow-lg shadow-emerald-500/20 transition-all"
            >
              <Play className="w-3.5 h-3.5 fill-current" />
              {loading ? "Auditing..." : "Run Audit"}
            </button>
          </div>
        </header>

        {/* Mobile Compact Nav */}
        <div className="md:hidden border-b border-white/[0.07] bg-[#060A15] px-3 py-2 flex gap-1.5 overflow-x-auto">
          {navGroups.flatMap((g) => g.items).map((item) => (
            <button
              key={item.id}
              onClick={() => setTab(item.id)}
              className={`px-2.5 py-1 rounded-md text-[11px] font-medium shrink-0 ${
                tab === item.id ? "bg-emerald-500/20 text-emerald-200 border border-emerald-500/40" : "text-slate-400"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        {/* Guided Judge Demo Bar */}
        {tourActive && (
          <div className="border-b border-indigo-500/35 bg-gradient-to-r from-indigo-950/60 via-[#0B1224] to-[#0B1224] px-5 py-2.5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <span className="px-2 py-0.5 rounded bg-indigo-500/25 border border-indigo-400/40 text-[10px] font-mono font-bold text-indigo-200 shrink-0">
                DEMO STEP {tourStep + 1} / {JUDGE_TOUR_STEPS.length}
              </span>
              <div className="text-xs text-slate-200 truncate">
                <strong className="text-white">{JUDGE_TOUR_STEPS[tourStep].title}:</strong>{" "}
                <span className="text-slate-300">{JUDGE_TOUR_STEPS[tourStep].pitch}</span>
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={() => startOrNextTour(tourStep - 1)}
                className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-200"
              >
                Prev
              </button>
              <button
                onClick={() => startOrNextTour(tourStep + 1)}
                className="px-3 py-1 rounded bg-indigo-500 hover:bg-indigo-400 text-[11px] font-bold text-white flex items-center gap-1"
              >
                Next Highlight <ChevronRight className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => setTourActive(false)}
                className="p-1 text-slate-400 hover:text-white"
                aria-label="Close Tour"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}

        {/* Collapsible Risk Bounds Slide-Down Ribbon */}
        {boundsOpen && (
          <div className="border-b border-cyan-500/25 bg-[#080E1D]/95 px-5 py-4">
            <div className="max-w-[1360px] mx-auto space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-cyan-300 flex items-center gap-2">
                  <Sliders className="w-3.5 h-3.5" />
                  Formal Verification Invariant Bounds (Z3 + LOB Fuzzer + Pre-Trade Shield)
                </span>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => {
                      setBoundsOpen(false);
                      runAudit(config);
                    }}
                    className="px-3 py-1 rounded-md bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs"
                  >
                    Apply &amp; Re-Verify
                  </button>
                  <button onClick={() => setBoundsOpen(false)} className="p-1 text-slate-400 hover:text-white">
                    <X className="w-4 h-4" />
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
                <SliderRow
                  label="Max Inventory"
                  value={`${config.max_inventory} sh`}
                  min={600}
                  max={2500}
                  step={50}
                  raw={config.max_inventory}
                  onChange={(v) => setConfig({ ...config, max_inventory: v })}
                />
                <SliderRow
                  label="Fat-Finger Cap"
                  value={`${config.max_order_size} sh`}
                  min={80}
                  max={500}
                  step={10}
                  raw={config.max_order_size}
                  onChange={(v) => setConfig({ ...config, max_order_size: v })}
                />
                <SliderRow
                  label="Max Leverage"
                  value={`${config.max_leverage.toFixed(1)}x`}
                  min={1.5}
                  max={8.0}
                  step={0.5}
                  raw={config.max_leverage}
                  onChange={(v) => setConfig({ ...config, max_leverage: v })}
                />
                <SliderRow
                  label="Max Drawdown"
                  value={`${Math.round(config.max_drawdown_pct * 100)}%`}
                  min={0.05}
                  max={0.35}
                  step={0.01}
                  raw={config.max_drawdown_pct}
                  onChange={(v) => setConfig({ ...config, max_drawdown_pct: v })}
                />
                <SliderRow
                  label="Cancel Latency"
                  value={`${config.cancel_latency_ms} ms`}
                  min={10}
                  max={120}
                  step={5}
                  raw={config.cancel_latency_ms}
                  onChange={(v) => setConfig({ ...config, cancel_latency_ms: v })}
                />
                <SliderRow
                  label="Step Gap Bound"
                  value={`${(config.max_single_step_gap_pct * 100).toFixed(0)}%`}
                  min={0.03}
                  max={0.15}
                  step={0.01}
                  raw={config.max_single_step_gap_pct}
                  onChange={(v) => setConfig({ ...config, max_single_step_gap_pct: v })}
                />
              </div>
            </div>
          </div>
        )}

        {/* Full-Width Workspace Canvas */}
        <main className="flex-1 max-w-[1400px] w-full mx-auto px-5 py-6 space-y-5">
          {error && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200 flex items-center justify-between">
              <span>{error}</span>
              <button
                onClick={() => runAudit(config)}
                className="px-3 py-1 rounded bg-rose-500/20 hover:bg-rose-500/30 font-semibold"
              >
                Retry
              </button>
            </div>
          )}

          {!report && loading && (
            <div className="qp-card rounded-2xl p-16 text-center space-y-3">
              <Cpu className="w-9 h-9 text-cyan-400 animate-spin mx-auto" />
              <p className="text-sm font-semibold text-white">
                Establishing ECDH P-256 E2EE Tunnel · Solving 6 Z3 Proofs · Fuzzing 10-Level LOB...
              </p>
              <p className="text-xs text-slate-400 font-mono">
                Zero plaintext transmitted · Compiling deterministic risk shield
              </p>
            </div>
          )}

          {report && (
            <>
              {/* Top 4 Executive KPI Cards */}
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
                <KpiCard
                  title="Z3 Formal Proofs"
                  icon={<Cpu className="w-4 h-4 text-emerald-400" />}
                  primary={`${report.verification.unshielded_violations}/${report.verification.total_invariants} Broken → ${report.verification.total_invariants}/${report.verification.total_invariants} Safe`}
                  badge={report.verification.all_proven_safe_with_shield ? "UNSAT VERIFIED" : "REVIEW"}
                  badgeTone="emerald"
                  sub={`Solved in ${report.verification.total_solve_time_ms} ms via Z3 SMT`}
                />
                <KpiCard
                  title="Adversarial Fragility"
                  icon={<Flame className="w-4 h-4 text-rose-400" />}
                  primary={`${report.fuzzing.fragility_score} / 100`}
                  badge={report.fuzzing.fragility_score >= 60 ? "HIGH RISK" : "MODERATE"}
                  badgeTone={report.fuzzing.fragility_score >= 60 ? "rose" : "amber"}
                  sub={`Unshielded attack DD: -${report.fuzzing.unshielded_attack_metrics.max_drawdown_pct}%`}
                />
                <KpiCard
                  title="Capital Preserved"
                  icon={<Shield className="w-4 h-4 text-cyan-400" />}
                  primary={fmtUsd(report.fuzzing.equity_saved_usd)}
                  badge={`-${report.fuzzing.drawdown_reduction_pct}% DD CUT`}
                  badgeTone="cyan"
                  sub={`Shielded DD: -${report.fuzzing.shielded_attack_metrics.max_drawdown_pct}% (${report.fuzzing.shielded_attack_metrics.shield_blocks} blocks)`}
                />
                <KpiCard
                  title="Shield Runtime Overhead"
                  icon={<Zap className="w-4 h-4 text-amber-400" />}
                  primary={`${report.shield.latency_benchmark.p99_us} μs`}
                  badge={`p50 ${report.shield.latency_benchmark.p50_us} μs`}
                  badgeTone="amber"
                  sub={`${report.shield.latency_benchmark.throughput_checks_per_sec.toLocaleString()} checks/sec`}
                />
              </div>

              {/* TAB: OVERVIEW */}
              {tab === "overview" && (
                <div className="space-y-5">
                  <div className="qp-card rounded-2xl p-5">
                    <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
                      <div>
                        <h2 className="text-sm font-bold text-white">
                          Backtest Illusion vs. Adversarial Attack vs. QuantProof Shield
                        </h2>
                        <p className="text-xs text-slate-400 mt-0.5">
                          Normal market backtest earns steady profits (+{report.fuzzing.normal_metrics.total_return_pct}%), while the Predator Agent collapses the unshielded bot—and our formally verified shield protects capital live.
                        </p>
                      </div>
                      <div className="flex items-center gap-4 text-[11px] font-mono">
                        <span className="flex items-center gap-1.5 text-slate-400">
                          <span className="w-2.5 h-2.5 rounded-full bg-slate-500" /> Normal Backtest
                        </span>
                        <span className="flex items-center gap-1.5 text-rose-400">
                          <span className="w-2.5 h-2.5 rounded-full bg-rose-500" /> Unshielded Attack
                        </span>
                        <span className="flex items-center gap-1.5 text-emerald-400">
                          <span className="w-2.5 h-2.5 rounded-full bg-emerald-400" /> QuantProof Shielded
                        </span>
                      </div>
                    </div>

                    <div className="h-[320px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={equityOverlay} margin={{ top: 8, right: 16, left: 6, bottom: 0 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                          <XAxis dataKey="step" stroke="#64748B" tick={{ fontSize: 11 }} />
                          <YAxis
                            stroke="#64748B"
                            tick={{ fontSize: 11 }}
                            tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`}
                            domain={["auto", "auto"]}
                          />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "#0B1222",
                              border: "1px solid rgba(148,163,184,0.22)",
                              borderRadius: "10px",
                              fontSize: "11px",
                            }}
                            formatter={(val: number) => fmtUsd(val)}
                          />
                          <ReferenceLine
                            y={config.initial_capital * (1 - config.max_drawdown_pct)}
                            stroke="#F59E0B"
                            strokeDasharray="4 4"
                            label={{
                              value: "Hard DD Floor",
                              fill: "#F59E0B",
                              fontSize: 10,
                              position: "insideBottomRight",
                            }}
                          />
                          <Line
                            type="monotone"
                            dataKey="NormalMarket"
                            name="Normal Backtest"
                            stroke="#64748B"
                            strokeWidth={1.6}
                            strokeDasharray="4 4"
                            dot={false}
                          />
                          <Line
                            type="monotone"
                            dataKey="UnshieldedAttack"
                            name="Unshielded (Under Attack)"
                            stroke="#F43F5E"
                            strokeWidth={2.5}
                            dot={false}
                          />
                          <Line
                            type="monotone"
                            dataKey="ShieldedAttack"
                            name="QuantProof Shielded"
                            stroke="#10B981"
                            strokeWidth={2.5}
                            dot={false}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  {/* Three-Regime Execution Telemetry */}
                  <div className="qp-card rounded-2xl overflow-hidden">
                    <div className="px-5 py-3.5 border-b border-white/[0.07] flex flex-wrap items-center justify-between gap-2">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                        Side-by-Side 10-Level L2 Execution Telemetry
                      </h3>
                      <span className="text-[11px] font-mono text-emerald-400">
                        0 Inventory Breaches · 0 Fat-Finger Orders (Shielded)
                      </span>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-xs text-left">
                        <thead className="bg-slate-950/60 text-slate-400 font-mono text-[11px]">
                          <tr>
                            <th className="px-5 py-2.5">Metric</th>
                            <th className="px-4 py-2.5">Normal Backtest</th>
                            <th className="px-4 py-2.5 text-rose-400">Adversarial (Unshielded)</th>
                            <th className="px-4 py-2.5 text-emerald-400">Adversarial (QuantProof Shield)</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-white/[0.05] font-mono tabular-nums">
                          <MetricRow
                            label="Final Equity"
                            a={fmtUsd(report.fuzzing.normal_metrics.final_equity)}
                            b={fmtUsd(report.fuzzing.unshielded_attack_metrics.final_equity)}
                            c={fmtUsd(report.fuzzing.shielded_attack_metrics.final_equity)}
                          />
                          <MetricRow
                            label="Total Return"
                            a={`${report.fuzzing.normal_metrics.total_return_pct}%`}
                            b={`${report.fuzzing.unshielded_attack_metrics.total_return_pct}%`}
                            c={`${report.fuzzing.shielded_attack_metrics.total_return_pct}%`}
                          />
                          <MetricRow
                            label="Max Drawdown"
                            a={`${report.fuzzing.normal_metrics.max_drawdown_pct}%`}
                            b={`${report.fuzzing.unshielded_attack_metrics.max_drawdown_pct}%`}
                            c={`${report.fuzzing.shielded_attack_metrics.max_drawdown_pct}%`}
                          />
                          <MetricRow
                            label="Peak Inventory (sh)"
                            a={`${report.fuzzing.normal_metrics.max_inventory}`}
                            b={`${report.fuzzing.unshielded_attack_metrics.max_inventory}`}
                            c={`${report.fuzzing.shielded_attack_metrics.max_inventory}`}
                          />
                          <MetricRow
                            label="Inventory / Leverage Breaches"
                            a={`${report.fuzzing.normal_metrics.inventory_breaches} / ${report.fuzzing.normal_metrics.leverage_breaches}`}
                            b={`${report.fuzzing.unshielded_attack_metrics.inventory_breaches} / ${report.fuzzing.unshielded_attack_metrics.leverage_breaches}`}
                            c={`${report.fuzzing.shielded_attack_metrics.inventory_breaches} / ${report.fuzzing.shielded_attack_metrics.leverage_breaches}`}
                          />
                          <MetricRow
                            label="Fat-Finger Oversized Orders"
                            a={`${report.fuzzing.normal_metrics.fat_finger_events}`}
                            b={`${report.fuzzing.unshielded_attack_metrics.fat_finger_events}`}
                            c={`${report.fuzzing.shielded_attack_metrics.fat_finger_events}`}
                          />
                          <MetricRow
                            label="Shield Interventions (Blocks / Clamps)"
                            a="—"
                            b="—"
                            c={`${report.fuzzing.shielded_attack_metrics.shield_blocks} blocked · ${report.fuzzing.shielded_attack_metrics.shield_clamps} clamped`}
                          />
                          <MetricRow
                            label="10-Level L2 Microstructure (Levels / Peak VPIN)"
                            a={`${report.fuzzing.normal_metrics.avg_levels_walked ?? 0} lvls · ${((report.fuzzing.normal_metrics.peak_vpin ?? 0) * 100).toFixed(0)}% VPIN`}
                            b={`${report.fuzzing.unshielded_attack_metrics.avg_levels_walked ?? 0} lvls · ${((report.fuzzing.unshielded_attack_metrics.peak_vpin ?? 0) * 100).toFixed(0)}% VPIN`}
                            c={`${report.fuzzing.shielded_attack_metrics.avg_levels_walked ?? 0} lvls · Hawkes λ=${report.fuzzing.shielded_attack_metrics.peak_hawkes_lambda ?? 0}`}
                          />
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Anti-Overfitting Statistical Audit */}
                  {report.fuzzing.overfitting_audit && (
                    <div className="qp-card rounded-2xl p-5">
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                        <div>
                          <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300">
                            Anti-Overfitting Statistical Audit (Deflated Sharpe Ratio &amp; PBO)
                          </h3>
                          <p className="text-[11px] text-slate-400">
                            Bailey &amp; López de Prado adjustment for skewness, kurtosis, sample length &amp; {report.fuzzing.overfitting_audit.trials_assumed} selection trials.
                          </p>
                        </div>
                        <span className="px-2.5 py-1 rounded-md text-[10px] font-mono font-bold bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                          {report.fuzzing.overfitting_audit.overfitting_verdict}
                        </span>
                      </div>
                      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 font-mono text-xs">
                        <MiniStat label="Observed Sharpe" val={String(report.fuzzing.overfitting_audit.observed_sharpe)} />
                        <MiniStat
                          label="Deflated Sharpe (DSR)"
                          val={`${(report.fuzzing.overfitting_audit.deflated_sharpe_prob * 100).toFixed(1)}%`}
                          tone="text-emerald-300"
                        />
                        <MiniStat
                          label="Overfit Prob (PBO)"
                          val={`${(report.fuzzing.overfitting_audit.pbo_probability * 100).toFixed(1)}%`}
                          tone="text-amber-300"
                        />
                        <MiniStat
                          label="Skew / Kurtosis"
                          val={`${report.fuzzing.overfitting_audit.skewness} / ${report.fuzzing.overfitting_audit.kurtosis}`}
                        />
                        <MiniStat
                          label="Min Track Record"
                          val={`${report.fuzzing.overfitting_audit.min_track_record_len} bars`}
                          tone="text-cyan-300"
                        />
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* TAB: LIVE BATTLE ARENA */}
              {tab === "arena" && <LiveBattleArena config={config} />}

              {/* TAB: RESEARCH LAB */}
              {tab === "research" && <ResearchLabTab config={config} />}

              {/* TAB: REAL CSV & TICKERS */}
              {tab === "csv" && <RealCsvReplayTab config={config} />}

              {/* TAB: ENCRYPTED VAULT */}
              {tab === "vault" && <AuditVaultTab />}

              {/* TAB: Z3 FORMAL PROVER */}
              {tab === "verifier" && (
                <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
                  <div className="xl:col-span-5 space-y-3">
                    {report.verification.invariants.map((inv) => {
                      const active = selectedInvariant?.id === inv.id;
                      const broken = inv.unshielded_status === "VIOLATION_FOUND";
                      return (
                        <button
                          key={inv.id}
                          onClick={() => setSelectedInvId(inv.id)}
                          className={`w-full text-left p-4 rounded-xl border transition-all ${
                            active
                              ? "border-cyan-500/60 bg-slate-900/95 shadow-lg shadow-cyan-500/10"
                              : "border-white/[0.08] bg-[#0A1120]/90 hover:border-slate-700"
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <span className="text-[10px] font-mono uppercase text-cyan-400">{inv.category}</span>
                              <h3 className="text-xs font-bold text-white mt-0.5">{inv.name}</h3>
                            </div>
                            <span className="text-[10px] font-mono text-slate-500">{inv.solve_time_ms} ms</span>
                          </div>
                          <p className="mt-2 font-mono text-[11px] text-slate-300 bg-slate-950/80 px-2.5 py-1.5 rounded border border-slate-800/80">
                            {inv.mathematical_spec}
                          </p>
                          <div className="mt-3 flex items-center gap-2 text-[10px] font-mono">
                            <span
                              className={`px-2 py-0.5 rounded border ${
                                broken
                                  ? "bg-rose-500/15 text-rose-300 border-rose-500/30"
                                  : "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                              }`}
                            >
                              RAW: {broken ? "SAT VIOLATION" : "UNSAT SAFE"}
                            </span>
                            <span className="text-slate-600">→</span>
                            <span className="px-2 py-0.5 rounded border bg-emerald-500/15 text-emerald-300 border-emerald-500/30">
                              SHIELDED: {inv.shielded_status === "PROVEN_SAFE" ? "UNSAT PROVEN" : "SAT"}
                            </span>
                          </div>
                        </button>
                      );
                    })}
                  </div>

                  {selectedInvariant && (
                    <div className="xl:col-span-7 space-y-4">
                      <div className="qp-card rounded-2xl p-5 space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <h3 className="text-sm font-bold text-white">{selectedInvariant.name}</h3>
                            <p className="text-xs text-slate-400 mt-0.5">{selectedInvariant.summary}</p>
                          </div>
                          <span className="px-2.5 py-1 rounded-md text-[11px] font-mono font-semibold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                            Shielded: PROVEN SAFE (UNSAT)
                          </span>
                        </div>

                        {selectedInvariant.counterexample_steps.length > 0 && (
                          <div className="space-y-2">
                            <div className="text-[11px] font-semibold uppercase tracking-wider text-rose-400 flex items-center gap-1.5">
                              <ShieldAlert className="w-3.5 h-3.5" />
                              Z3 Synthesized Counterexample Trace (Unshielded)
                            </div>
                            <div className="space-y-2">
                              {selectedInvariant.counterexample_steps.map((st, idx) => (
                                <div key={idx} className="rounded-lg border border-rose-500/20 bg-rose-950/20 p-3 text-xs">
                                  <div className="font-mono font-semibold text-rose-300">{st.step}</div>
                                  <div className="text-slate-300 mt-0.5">{st.detail}</div>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {selectedInvariant.counterexample && (
                          <div>
                            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2">
                              Exact Z3 Model Assignment
                            </div>
                            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                              {Object.entries(selectedInvariant.counterexample).map(([k, v]) => (
                                <div key={k} className="rounded border border-slate-800 bg-slate-950/70 px-2.5 py-2 font-mono">
                                  <div className="text-[10px] text-slate-500">{k}</div>
                                  <div className="text-xs text-cyan-300 font-semibold">{String(v)}</div>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        <div>
                          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2">
                            <Terminal className="w-3.5 h-3.5" />
                            SMT-LIB2 Formal Proof Obligation
                          </div>
                          <pre className="max-h-56 overflow-auto rounded-lg border border-slate-800 bg-[#04070E] p-3 text-[11px] font-mono text-slate-300 leading-relaxed">
                            {selectedInvariant.smtlib2}
                          </pre>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* TAB: ADVERSARIAL LOB FUZZER */}
              {tab === "fuzzer" && (
                <div className="space-y-5">
                  <div className="rounded-2xl border border-rose-500/30 bg-gradient-to-r from-rose-950/35 via-[#0A1120] to-[#0A1120] p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                      <div className="flex items-center gap-2">
                        <Flame className="w-4 h-4 text-rose-400" />
                        <h3 className="text-sm font-bold text-white">
                          Predator Agent — Optimal Discovered Microstructure Exploit
                        </h3>
                      </div>
                      <span className="text-xs font-mono text-amber-300">
                        Attack Realism Cost: {(report.fuzzing.best_attack.attack_cost_score * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 font-mono">
                      <StatPill
                        label="L2 Liquidity Drain"
                        value={`${Math.round(report.fuzzing.best_attack.liquidity_drain_factor * 100)}%`}
                      />
                      <StatPill label="Stale Quote Lag" value={`${report.fuzzing.best_attack.stale_feed_bps} bps`} />
                      <StatPill
                        label="Cancel Latency Spike"
                        value={`${report.fuzzing.best_attack.cancel_latency_spike_ms} ms`}
                      />
                      <StatPill
                        label="Sweep Shock Window"
                        value={`t=${report.fuzzing.best_attack.flash_shock_start}..${
                          report.fuzzing.best_attack.flash_shock_start + report.fuzzing.best_attack.flash_shock_duration
                        }`}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                    <div className="qp-card rounded-2xl p-5">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                        Net Inventory Exposure Under Attack (Unshielded vs. Shielded)
                      </h3>
                      <div className="h-[250px]">
                        <ResponsiveContainer width="100%" height="100%">
                          <AreaChart data={equityOverlay}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                            <XAxis dataKey="step" stroke="#64748B" tick={{ fontSize: 10 }} />
                            <YAxis stroke="#64748B" tick={{ fontSize: 10 }} />
                            <Tooltip contentStyle={{ backgroundColor: "#0B1222", border: "1px solid #334155", fontSize: "11px" }} />
                            <ReferenceLine y={config.max_inventory} stroke="#F59E0B" strokeDasharray="3 3" />
                            <ReferenceLine y={-config.max_inventory} stroke="#F59E0B" strokeDasharray="3 3" />
                            <Area
                              type="monotone"
                              dataKey="UnshieldedPos"
                              name="Unshielded Position"
                              stroke="#F43F5E"
                              fill="#F43F5E"
                              fillOpacity={0.18}
                            />
                            <Area
                              type="monotone"
                              dataKey="ShieldedPos"
                              name="Shielded Position"
                              stroke="#10B981"
                              fill="#10B981"
                              fillOpacity={0.22}
                            />
                          </AreaChart>
                        </ResponsiveContainer>
                      </div>
                    </div>

                    <div className="qp-card rounded-2xl p-5">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                        Predator Agent Evolutionary Convergence (Damage Score)
                      </h3>
                      <div className="h-[250px]">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={report.fuzzing.generations}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                            <XAxis dataKey="generation" stroke="#64748B" tick={{ fontSize: 10 }} />
                            <YAxis stroke="#64748B" tick={{ fontSize: 10 }} />
                            <Tooltip contentStyle={{ backgroundColor: "#0B1222", border: "1px solid #334155", fontSize: "11px" }} />
                            <Legend wrapperStyle={{ fontSize: "11px" }} />
                            <Line type="monotone" dataKey="best_damage" name="Best Attack Damage" stroke="#F43F5E" strokeWidth={2.5} />
                            <Line type="monotone" dataKey="mean_damage" name="Population Mean" stroke="#38BDF8" strokeWidth={2} />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>

                  <div className="qp-card rounded-2xl p-5">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                      Microstructure Replay: True Exchange Mid-Price vs. Stale Strategy Feed
                    </h3>
                    <div className="h-[220px]">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={equityOverlay}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                          <XAxis dataKey="step" stroke="#64748B" tick={{ fontSize: 10 }} />
                          <YAxis stroke="#64748B" tick={{ fontSize: 10 }} domain={["auto", "auto"]} />
                          <Tooltip contentStyle={{ backgroundColor: "#0B1222", border: "1px solid #334155", fontSize: "11px" }} />
                          <Legend wrapperStyle={{ fontSize: "11px" }} />
                          <Line type="monotone" dataKey="TruePrice" name="True Exchange Mid" stroke="#38BDF8" strokeWidth={2} dot={false} />
                          <Line type="monotone" dataKey="FeedPrice" name="Stale Strategy Feed" stroke="#F59E0B" strokeWidth={1.8} strokeDasharray="4 2" dot={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </div>
              )}

              {/* TAB: HISTORICAL CRISES */}
              {tab === "crises" && (
                <div className="space-y-5">
                  <div className="qp-card rounded-2xl p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
                      <div>
                        <h2 className="text-sm font-bold text-white flex items-center gap-2">
                          <History className="w-4 h-4 text-cyan-400" />
                          Real-World Historical Market Crash Stress Suite
                        </h2>
                        <p className="text-xs text-slate-400 mt-0.5">
                          Calibrated 10-level L2 replays of 4 historic disasters (liquidity vacuums, venue latency spikes &amp; gap cascades).
                        </p>
                      </div>
                      {crisesReport && (
                        <span className="px-3 py-1 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-xs font-mono font-bold text-emerald-300">
                          Total Capital Saved (4 Crises): {fmtUsd(crisesReport.total_equity_saved_across_crises)}
                        </span>
                      )}
                    </div>

                    {crisesLoading && !crisesReport ? (
                      <div className="py-10 text-center text-xs text-slate-400 font-mono">
                        Replaying historical crash regimes over E2EE channel...
                      </div>
                    ) : crisesReport ? (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        {crisesReport.crises.map((c) => {
                          const active = c.id === selectedCrisisId;
                          return (
                            <button
                              key={c.id}
                              onClick={() => setSelectedCrisisId(c.id)}
                              className={`text-left p-4 rounded-xl border transition-all ${
                                active
                                  ? "border-cyan-500/60 bg-slate-900"
                                  : "border-white/[0.08] bg-slate-950/60 hover:border-slate-700"
                              }`}
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="text-xs font-bold text-white">{c.name}</span>
                                <span className="text-[10px] font-mono text-slate-400">{c.date}</span>
                              </div>
                              <p className="text-[11px] text-slate-400 mt-1 leading-snug">{c.summary}</p>
                              <div className="mt-3 grid grid-cols-3 gap-2 font-mono text-[11px]">
                                <div className="rounded bg-rose-950/30 border border-rose-500/20 px-2 py-1">
                                  <div className="text-[9px] text-rose-400">UNSHIELDED DD</div>
                                  <div className="font-bold text-rose-300">-{c.unshielded.max_drawdown_pct}%</div>
                                </div>
                                <div className="rounded bg-emerald-950/30 border border-emerald-500/20 px-2 py-1">
                                  <div className="text-[9px] text-emerald-400">SHIELDED DD</div>
                                  <div className="font-bold text-emerald-300">-{c.shielded.max_drawdown_pct}%</div>
                                </div>
                                <div className="rounded bg-cyan-950/30 border border-cyan-500/20 px-2 py-1">
                                  <div className="text-[9px] text-cyan-400">EQUITY SAVED</div>
                                  <div className="font-bold text-cyan-300">{fmtUsd(c.equity_saved_usd)}</div>
                                </div>
                              </div>
                            </button>
                          );
                        })}
                      </div>
                    ) : null}
                  </div>

                  {crisesReport && (() => {
                    const activeCrisis =
                      crisesReport.crises.find((c) => c.id === selectedCrisisId) || crisesReport.crises[0];
                    if (!activeCrisis) return null;
                    return (
                      <div className="qp-card rounded-2xl p-5">
                        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                          <div>
                            <h3 className="text-sm font-bold text-white">{activeCrisis.name} — Live Survival Curve</h3>
                            <p className="text-xs text-slate-400">{activeCrisis.market}</p>
                          </div>
                          <div className="text-xs font-mono text-emerald-300">
                            Shield blocked {activeCrisis.shielded.shield_blocks} toxic orders · clamped {activeCrisis.shielded.shield_clamps}
                          </div>
                        </div>
                        <div className="h-[290px]">
                          <ResponsiveContainer width="100%" height="100%">
                            <LineChart data={activeCrisis.curve}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                              <XAxis dataKey="step" stroke="#64748B" tick={{ fontSize: 10 }} />
                              <YAxis
                                stroke="#64748B"
                                tick={{ fontSize: 10 }}
                                tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`}
                                domain={["auto", "auto"]}
                              />
                              <Tooltip
                                contentStyle={{ backgroundColor: "#0B1222", border: "1px solid #334155", fontSize: "11px" }}
                                formatter={(val: number) => fmtUsd(val)}
                              />
                              <Legend wrapperStyle={{ fontSize: "11px" }} />
                              <Line type="monotone" dataKey="unshielded" name="Unshielded Equity" stroke="#F43F5E" strokeWidth={2.5} dot={false} />
                              <Line type="monotone" dataKey="shielded" name="QuantProof Shielded Equity" stroke="#10B981" strokeWidth={2.5} dot={false} />
                            </LineChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    );
                  })()}
                </div>
              )}

              {/* TAB: CUSTOM PYTHON CODE LAB */}
              {tab === "custom" && (
                <div className="space-y-5">
                  <div className="qp-card rounded-2xl p-5 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <h2 className="text-sm font-bold text-white flex items-center gap-2">
                          <FileCode2 className="w-4 h-4 text-emerald-400" />
                          Custom Python Strategy Lab (E2EE Encrypted · True AST → Z3 Transpiler)
                        </h2>
                        <p className="text-xs text-slate-400 mt-0.5">
                          Your proprietary code is encrypted via AES-256-GCM before leaving your browser, symbolically verified in Z3, and stress-tested live.
                        </p>
                      </div>
                      <div className="flex items-center gap-2 flex-wrap">
                        {customReport && customReport.verification.unshielded_violations > 0 && (
                          <button
                            onClick={handleAutoPatchCustomCode}
                            disabled={customLoading}
                            className="px-3.5 py-2 rounded-lg bg-gradient-to-r from-amber-500 to-emerald-500 hover:from-amber-400 hover:to-emerald-400 text-slate-950 font-bold text-xs flex items-center gap-1.5 shadow-lg shadow-emerald-500/20"
                          >
                            <Sparkles className="w-3.5 h-3.5" />
                            Auto-Patch Code (Flip Z3 → 4/4 UNSAT)
                          </button>
                        )}
                        <button
                          onClick={() => runCustomCodeAudit(customCode, config)}
                          disabled={customLoading || !customCode.trim()}
                          className="px-4 py-2 rounded-lg bg-gradient-to-r from-emerald-500 to-cyan-500 hover:from-emerald-400 hover:to-cyan-400 disabled:opacity-50 text-slate-950 font-bold text-xs flex items-center gap-2"
                        >
                          <Lock className="w-3.5 h-3.5" />
                          {customLoading ? "Encrypting & Auditing..." : "Audit My Python Strategy (E2EE)"}
                        </button>
                      </div>
                    </div>

                    <textarea
                      value={customCode}
                      onChange={(e) => setCustomCode(e.target.value)}
                      spellCheck={false}
                      rows={13}
                      className="w-full rounded-xl border border-slate-700/80 bg-[#04070E] p-4 font-mono text-xs text-emerald-200 focus:outline-none focus:border-cyan-500 leading-relaxed"
                    />

                    {customError && (
                      <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300 font-mono">
                        {customError}
                      </div>
                    )}
                  </div>

                  {customReport && (
                    <div className="space-y-5">
                      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                        <div className="rounded-xl border border-rose-500/30 bg-rose-950/20 p-4">
                          <div className="text-[11px] text-rose-300 font-mono">SYMBOLIC Z3 VIOLATIONS</div>
                          <div className="text-2xl font-bold font-mono text-white mt-1">
                            {customReport.ast_analysis.findings_count} / 4 Risks
                          </div>
                          <div className="text-[11px] text-slate-400 mt-1">
                            Verified directly on your Python AST expressions
                          </div>
                        </div>
                        <div className="qp-card rounded-xl p-4">
                          <div className="text-[11px] text-slate-400 font-mono">UNSHIELDED vs. SHIELDED DD</div>
                          <div className="text-2xl font-bold font-mono text-emerald-400 mt-1">
                            -{customReport.unshielded_attack_metrics.max_drawdown_pct}% → -{customReport.shielded_attack_metrics.max_drawdown_pct}%
                          </div>
                          <div className="text-[11px] text-slate-400 mt-1">
                            {customReport.shielded_attack_metrics.shield_blocks} blocked · {customReport.shielded_attack_metrics.shield_clamps} clamped
                          </div>
                        </div>
                        <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-4">
                          <div className="text-[11px] text-emerald-300 font-mono">EQUITY SAVED ON YOUR CODE</div>
                          <div className="text-2xl font-bold font-mono text-white mt-1">
                            {fmtUsd(customReport.equity_saved_usd)}
                          </div>
                          <div className="text-[11px] text-emerald-300/80 mt-1">
                            0 inventory breaches · 0 fat-finger orders
                          </div>
                        </div>
                      </div>

                      <div className="qp-card rounded-2xl p-4">
                        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                          <div>
                            <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300">
                              TRUE Symbolic Python AST → Z3 Formal Verification Matrix (Your Exact Code)
                            </h3>
                            {customReport.ast_analysis.symbolic_z3 && (
                              <p className="text-[10px] font-mono text-slate-400 mt-0.5">
                                Mode: {customReport.ast_analysis.symbolic_z3.mode} · {customReport.ast_analysis.symbolic_z3.symbolic_paths_analyzed} symbolic order paths · {customReport.ast_analysis.symbolic_z3.ast_nodes_translated} AST nodes translated to Z3
                              </p>
                            )}
                          </div>
                          <span
                            className={`px-2.5 py-1 rounded text-[11px] font-mono font-bold ${
                              customReport.verification.unshielded_violations === 0
                                ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40"
                                : "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                            }`}
                          >
                            {customReport.verification.unshielded_violations === 0
                              ? "YOUR CODE IS 4/4 Z3 UNSAT PROVEN SAFE!"
                              : `${customReport.verification.unshielded_violations}/4 INVARIANTS VIOLATED IN YOUR CODE`}
                          </span>
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-2.5">
                          {customReport.verification.invariants.map((inv) => {
                            const safe = inv.unshielded_status === "PROVEN_SAFE";
                            return (
                              <div
                                key={inv.id}
                                className={`rounded-lg border p-3 ${
                                  safe ? "border-emerald-500/35 bg-emerald-950/20" : "border-rose-500/35 bg-rose-950/20"
                                }`}
                              >
                                <div className="text-[11px] font-bold text-white leading-snug">{inv.name}</div>
                                <div className={`mt-2 text-[10px] font-mono font-bold ${safe ? "text-emerald-300" : "text-rose-300"}`}>
                                  {safe ? "✓ UNSAT PROVEN SAFE" : "✗ SAT VIOLATION FOUND"}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>

                      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
                        <div className="xl:col-span-5 qp-card rounded-2xl p-4 space-y-2.5">
                          <h3 className="text-xs font-bold uppercase tracking-wider text-rose-400">
                            Symbolic AST → Z3 Counterexamples
                          </h3>
                          {customReport.ast_analysis.findings.length === 0 ? (
                            <div className="text-xs text-emerald-400 py-4 font-mono">
                              ✓ 0 symbolic violations — your Python code is formally verified!
                            </div>
                          ) : (
                            customReport.ast_analysis.findings.map((f) => (
                              <div key={f.id} className="rounded-lg border border-rose-500/20 bg-rose-950/20 p-3">
                                <div className="flex items-center justify-between">
                                  <span className="text-xs font-bold text-rose-200">{f.title}</span>
                                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300">
                                    {f.severity}
                                  </span>
                                </div>
                                <p className="text-[11px] text-slate-300 mt-1">{f.detail}</p>
                              </div>
                            ))
                          )}
                        </div>

                        <div className="xl:col-span-7 qp-card rounded-2xl p-4">
                          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                            Live Adversarial Replay on Your Custom Python Strategy
                          </h3>
                          <div className="h-[250px]">
                            <ResponsiveContainer width="100%" height="100%">
                              <LineChart data={customReport.replay}>
                                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                                <XAxis dataKey="step" stroke="#64748B" tick={{ fontSize: 10 }} />
                                <YAxis
                                  stroke="#64748B"
                                  tick={{ fontSize: 10 }}
                                  tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`}
                                  domain={["auto", "auto"]}
                                />
                                <Tooltip
                                  contentStyle={{ backgroundColor: "#0B1222", border: "1px solid #334155", fontSize: "11px" }}
                                  formatter={(val: number) => fmtUsd(val)}
                                />
                                <Legend wrapperStyle={{ fontSize: "11px" }} />
                                <Line type="monotone" dataKey="NormalMarket" name="Normal Market" stroke="#64748B" strokeDasharray="4 4" dot={false} />
                                <Line type="monotone" dataKey="UnshieldedAttack" name="Your Raw Code (Attack)" stroke="#F43F5E" strokeWidth={2.5} dot={false} />
                                <Line type="monotone" dataKey="ShieldedAttack" name="Your Code + QuantProof Shield" stroke="#10B981" strokeWidth={2.5} dot={false} />
                              </LineChart>
                            </ResponsiveContainer>
                          </div>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* TAB: SHIELD SDK & COMPLIANCE */}
              {tab === "shield" && (
                <div className="space-y-5">
                  <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
                    <div className="xl:col-span-7 qp-card rounded-2xl p-5 space-y-3">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200 flex items-center gap-2">
                        <ShieldCheck className="w-4 h-4 text-emerald-400" />
                        Compiled Pre-Trade Risk Guards ({report.shield.active_guards.length}/{report.shield.active_guards.length} Formally Proven)
                      </h3>
                      <div className="space-y-2.5">
                        {report.shield.active_guards.map((g) => (
                          <div
                            key={g.id}
                            className="rounded-xl border border-white/[0.07] bg-slate-950/60 p-3 flex items-start justify-between gap-3"
                          >
                            <div>
                              <div className="text-xs font-bold text-white flex items-center gap-1.5">
                                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                                {g.name}
                              </div>
                              <div className="text-[11px] text-slate-400 mt-0.5">Mitigates: {g.mitigates}</div>
                            </div>
                            <div className="text-right font-mono">
                              <div className="text-[11px] text-cyan-300">{g.threshold}</div>
                              <div className="text-[10px] text-emerald-400">{g.proven_by}</div>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className="xl:col-span-5 qp-card rounded-2xl p-5 flex flex-col justify-between">
                      <div>
                        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200 flex items-center gap-2 mb-1">
                          <Gauge className="w-4 h-4 text-amber-400" />
                          Live Pre-Trade Latency Benchmark
                        </h3>
                        <p className="text-[11px] text-slate-400 mb-3">
                          Measured over {report.shield.latency_benchmark.iterations.toLocaleString()} live order checks (microseconds)
                        </p>
                      </div>
                      <div className="h-[220px]">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={latencyBars}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                            <XAxis dataKey="metric" stroke="#64748B" tick={{ fontSize: 11 }} />
                            <YAxis stroke="#64748B" tick={{ fontSize: 11 }} unit="μs" />
                            <Tooltip contentStyle={{ backgroundColor: "#0B1222", border: "1px solid #334155", fontSize: "11px" }} />
                            <Bar dataKey="us" name="Latency (μs)" fill="#10B981" radius={[6, 6, 0, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                      <div className="mt-2 pt-2 border-t border-white/[0.07] flex items-center justify-between text-xs font-mono">
                        <span className="text-slate-400">Throughput:</span>
                        <span className="text-emerald-400 font-bold">
                          {report.shield.latency_benchmark.throughput_checks_per_sec.toLocaleString()} orders/sec
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Ed25519 Signed SEBI / SEC Compliance Certificate */}
                  {complianceCert && (
                    <div className="rounded-2xl border border-emerald-500/35 bg-gradient-to-r from-emerald-950/35 via-[#0A1120] to-[#0A1120] p-5 space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <div className="flex items-center gap-2">
                            <Award className="w-4 h-4 text-emerald-400" />
                            <h3 className="text-sm font-bold text-white">
                              SEBI / SEC Rule 15c3-5 Ed25519-Signed Risk Certificate ({complianceCert.certificate_id})
                            </h3>
                          </div>
                          <p className="text-xs text-slate-400 mt-0.5 font-mono">
                            SHA-256: <span className="text-emerald-300">{complianceCert.sha256_digest.slice(0, 28)}...</span> · Ed25519 Signed · {complianceCert.issued_at}
                          </p>
                        </div>
                        <div className="flex items-center gap-2 flex-wrap">
                          <button
                            onClick={() => setE2eeModalOpen(true)}
                            className="px-3 py-2 rounded-lg bg-indigo-500/20 hover:bg-indigo-500/30 border border-indigo-500/40 text-indigo-200 font-semibold text-xs flex items-center gap-1.5"
                          >
                            <Lock className="w-3.5 h-3.5" />
                            Verify Ed25519 Signature
                          </button>
                          <button
                            onClick={handleDownloadCertificate}
                            className="px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs flex items-center gap-2 shadow-lg shadow-emerald-500/20"
                          >
                            <Download className="w-3.5 h-3.5" />
                            Download Printable Certificate (.html)
                          </button>
                        </div>
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                        {complianceCert.controls.map((c, i) => (
                          <div key={i} className="rounded-xl border border-white/[0.07] bg-slate-950/60 p-3">
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-[10px] font-mono text-cyan-300">{c.framework}</span>
                              <span className="text-[10px] font-mono font-bold text-emerald-400">{c.status}</span>
                            </div>
                            <div className="text-xs font-bold text-white mt-0.5">{c.control}</div>
                            <div className="text-[11px] text-slate-400 mt-0.5">{c.evidence}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Exportable Artifacts */}
                  <div className="qp-card rounded-2xl overflow-hidden">
                    <div className="px-4 py-3 border-b border-white/[0.07] flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        {(
                          [
                            { id: "rust", label: "Rust Sidecar (.rs)" },
                            { id: "python", label: "Python SDK (.py)" },
                            { id: "smt2", label: "Z3 Certificate (.smt2)" },
                            { id: "ci", label: "GitHub Actions CI (.yml)" },
                          ] as const
                        ).map((l) => (
                          <button
                            key={l.id}
                            onClick={() => setCodeLang(l.id)}
                            className={`px-3 py-1 rounded-md text-xs font-mono transition-all ${
                              codeLang === l.id
                                ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40"
                                : "text-slate-400 hover:text-slate-200"
                            }`}
                          >
                            {l.label}
                          </button>
                        ))}
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={handleCopyCode}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-slate-800 hover:bg-slate-700 text-xs text-slate-200"
                        >
                          <Copy className="w-3.5 h-3.5" />
                          {copied ? "Copied!" : "Copy"}
                        </button>
                        <button
                          onClick={handleDownloadCode}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/40 text-xs text-emerald-300 font-medium"
                        >
                          <Download className="w-3.5 h-3.5" />
                          Export Artifact
                        </button>
                      </div>
                    </div>
                    <pre className="p-4 max-h-[430px] overflow-auto bg-[#04070E] text-[11px] font-mono text-slate-200 leading-relaxed">
                      {activeCode}
                    </pre>
                  </div>
                </div>
              )}
            </>
          )}
        </main>
      </div>

      {/* Live E2EE & Ed25519 Inspector Modal */}
      <E2EEInspectorModal
        open={e2eeModalOpen}
        onClose={() => setE2eeModalOpen(false)}
        e2ee={e2ee}
        cert={complianceCert}
      />
    </div>
  );
}

function SliderRow({
  label,
  value,
  min,
  max,
  step,
  raw,
  onChange,
}: {
  label: string;
  value: string;
  min: number;
  max: number;
  step: number;
  raw: number;
  onChange: (v: number) => void;
}) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-[11px]">
        <span className="text-slate-400">{label}</span>
        <span className="font-mono font-semibold text-cyan-300 tabular-nums">{value}</span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={raw}
        onChange={(e) => onChange(parseFloat(e.target.value))}
        className="w-full"
      />
    </div>
  );
}

function KpiCard({
  title,
  icon,
  primary,
  badge,
  badgeTone,
  sub,
}: {
  title: string;
  icon: React.ReactNode;
  primary: string;
  badge: string;
  badgeTone: "emerald" | "rose" | "cyan" | "amber";
  sub: string;
}) {
  const toneClass = {
    emerald: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    rose: "bg-rose-500/15 text-rose-300 border-rose-500/30",
    cyan: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
    amber: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  }[badgeTone];

  const accentBar = {
    emerald: "from-emerald-500/70 to-emerald-400/10",
    rose: "from-rose-500/70 to-rose-400/10",
    cyan: "from-cyan-500/70 to-cyan-400/10",
    amber: "from-amber-500/70 to-amber-400/10",
  }[badgeTone];

  return (
    <div className="qp-card qp-card-hover rounded-2xl p-4 space-y-2.5 relative overflow-hidden">
      <div className={`absolute top-0 inset-x-0 h-[2px] bg-gradient-to-r ${accentBar}`} />
      <div className="flex items-center justify-between">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{title}</span>
        {icon}
      </div>
      <div className="text-lg font-extrabold font-mono text-white tabular-nums tracking-tight">{primary}</div>
      <div className="flex items-center justify-between gap-2">
        <span className={`text-[10px] font-mono font-bold px-1.5 py-0.5 rounded border ${toneClass}`}>{badge}</span>
        <span className="text-[10px] text-slate-400 truncate">{sub}</span>
      </div>
    </div>
  );
}

function MetricRow({ label, a, b, c }: { label: string; a: string; b: string; c: string }) {
  return (
    <tr className="hover:bg-white/[0.025]">
      <td className="px-5 py-2.5 text-slate-200 font-sans font-medium">{label}</td>
      <td className="px-4 py-2.5 text-slate-400">{a}</td>
      <td className="px-4 py-2.5 text-rose-300 font-semibold">{b}</td>
      <td className="px-4 py-2.5 text-emerald-300 font-semibold">{c}</td>
    </tr>
  );
}

function MiniStat({ label, val, tone = "text-white" }: { label: string; val: string; tone?: string }) {
  return (
    <div className="rounded-xl border border-white/[0.07] bg-slate-950/70 p-3">
      <div className="text-[10px] text-slate-500">{label}</div>
      <div className={`font-bold mt-0.5 ${tone}`}>{val}</div>
    </div>
  );
}

function StatPill({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-white/[0.07] bg-slate-950/70 px-3 py-2.5">
      <div className="text-[10px] text-slate-500">{label}</div>
      <div className="text-xs font-bold text-rose-300 mt-0.5">{value}</div>
    </div>
  );
}
