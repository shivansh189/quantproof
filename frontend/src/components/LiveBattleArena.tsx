import React, { useEffect, useRef, useState } from "react";
import {
  AlertOctagon,
  Droplets,
  Flame,
  Pause,
  Play,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Timer,
  TrendingDown,
  Wifi,
  WifiOff,
  Zap,
} from "lucide-react";
import {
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
import type { StrategyConfig } from "../types";

interface ArenaPoint {
  tick: number;
  price: number;
  unshielded: number;
  shielded: number;
}

interface InterceptEvent {
  tick: number;
  code: string;
  detail: string;
  latencyUs: number;
}

interface BookLevel {
  price: number;
  size: number;
}

function fmtUsd(v: number): string {
  const sign = v < 0 ? "-" : "";
  return `${sign}$${Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
}

export default function LiveBattleArena({ config }: { config: StrategyConfig }) {
  const wsRef = useRef<WebSocket | null>(null);
  const httpStateRef = useRef<Record<string, unknown> | null>(null);
  const pendingShockRef = useRef<string | null>(null);
  const [transport, setTransport] = useState<"WS" | "HTTP" | "CONNECTING">("CONNECTING");
  const [running, setRunning] = useState<boolean>(true);
  const [tick, setTick] = useState<number>(0);
  const [truePrice, setTruePrice] = useState<number>(config.initial_price);
  const [feedPrice, setFeedPrice] = useState<number>(config.initial_price);
  const [spreadBps, setSpreadBps] = useState<number>(6.0);
  const [latencyMs, setLatencyMs] = useState<number>(8.0);
  const [bidDepth, setBidDepth] = useState<number>(850);
  const [levelsWalked, setLevelsWalked] = useState<number>(1);
  const [hawkesLambda, setHawkesLambda] = useState<number>(0.15);
  const [vpin, setVpin] = useState<number>(0.12);
  const [kyleLambda, setKyleLambda] = useState<number>(0.0);
  const [banner, setBanner] = useState<string | null>(null);

  const [asks, setAsks] = useState<BookLevel[]>([]);
  const [bids, setBids] = useState<BookLevel[]>([]);
  const [history, setHistory] = useState<ArenaPoint[]>([
    { tick: 0, price: config.initial_price, unshielded: config.initial_capital, shielded: config.initial_capital },
  ]);
  const [logs, setLogs] = useState<InterceptEvent[]>([]);

  const [unMetrics, setUnMetrics] = useState({
    equity: config.initial_capital,
    dd_pct: 0,
    pos: 0,
    breaches: 0,
    fat_fingers: 0,
  });
  const [shMetrics, setShMetrics] = useState({
    equity: config.initial_capital,
    dd_pct: 0,
    pos: 0,
    blocks: 0,
    clamps: 0,
    kill_switch: false,
  });

  const applyFrame = (msg: any) => {
    setTick(msg.tick);
    setTruePrice(msg.true_price);
    setFeedPrice(msg.feed_price);
    setSpreadBps(msg.spread_bps);
    setLatencyMs(msg.latency_ms);
    setBidDepth(msg.bid_depth);
    setLevelsWalked(msg.levels_walked ?? 0);
    setHawkesLambda(msg.hawkes_lambda ?? 0.15);
    setVpin(msg.vpin ?? 0);
    setKyleLambda(msg.kyle_lambda ?? 0);
    setBanner(msg.banner || null);
    if (msg.book) {
      setAsks(msg.book.asks || []);
      setBids(msg.book.bids || []);
    }
    if (msg.unshielded) setUnMetrics(msg.unshielded);
    if (msg.shielded) setShMetrics(msg.shielded);
    if (msg.intercept) {
      setLogs((prev) => [msg.intercept as InterceptEvent, ...prev].slice(0, 16));
    }
    setHistory((prev) => [
      ...prev.slice(-79),
      {
        tick: msg.tick,
        price: msg.true_price,
        unshielded: msg.unshielded.equity,
        shielded: msg.shielded.equity,
      },
    ]);
  };

  useEffect(() => {
    let opened = false;
    let disposed = false;
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const url = `${proto}://${window.location.host}/ws/arena`;
    const ws = new WebSocket(url);
    wsRef.current = ws;

    const fallbackTimer = window.setTimeout(() => {
      if (!opened && !disposed) {
        try {
          ws.close();
        } catch {
          // ignore
        }
        setTransport("HTTP");
      }
    }, 1800);

    ws.onopen = () => {
      opened = true;
      window.clearTimeout(fallbackTimer);
      setTransport("WS");
      ws.send(JSON.stringify({ cmd: "config", config }));
    };

    ws.onerror = () => {
      if (!opened && !disposed) {
        window.clearTimeout(fallbackTimer);
        setTransport("HTTP");
      }
    };

    ws.onclose = () => {
      if (!opened && !disposed) {
        setTransport("HTTP");
      }
    };

    ws.onmessage = (evt) => {
      try {
        applyFrame(JSON.parse(evt.data));
      } catch {
        // ignore malformed frames
      }
    };

    return () => {
      disposed = true;
      window.clearTimeout(fallbackTimer);
      ws.close();
      wsRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Seamless HTTP Polling loop when running on serverless hosts (Vercel) where WS isn't supported
  useEffect(() => {
    if (transport !== "HTTP" || !running) return;
    let busy = false;
    const id = window.setInterval(async () => {
      if (busy) return;
      busy = true;
      try {
        const shock = pendingShockRef.current;
        pendingShockRef.current = null;
        const res = await fetch("/api/arena/step", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ config, state: httpStateRef.current, shock_kind: shock }),
        });
        if (res.ok) {
          const msg = await res.json();
          httpStateRef.current = msg.next_state || null;
          applyFrame(msg);
        }
      } catch {
        // ignore transient errors
      } finally {
        busy = false;
      }
    }, 380);
    return () => window.clearInterval(id);
  }, [transport, running, config]);

  useEffect(() => {
    httpStateRef.current = null;
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ cmd: "config", config }));
    }
    setLogs([]);
    setHistory([
      { tick: 0, price: config.initial_price, unshielded: config.initial_capital, shielded: config.initial_capital },
    ]);
  }, [config]);

  const sendCmd = (payload: Record<string, unknown>) => {
    if (transport === "WS" && wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(payload));
    }
  };

  const toggleRun = () => {
    const next = !running;
    setRunning(next);
    sendCmd({ cmd: next ? "resume" : "pause" });
  };

  const resetArena = () => {
    httpStateRef.current = null;
    pendingShockRef.current = null;
    sendCmd({ cmd: "reset" });
    setLogs([]);
    setBanner(null);
    setHistory([
      { tick: 0, price: config.initial_price, unshielded: config.initial_capital, shielded: config.initial_capital },
    ]);
  };

  const triggerShock = (kind: string) => {
    setRunning(true);
    if (transport === "HTTP") {
      pendingShockRef.current = kind;
    } else {
      sendCmd({ cmd: "shock", kind });
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-800 bg-[#0B1120] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-white flex items-center gap-2">
              <Flame className="w-4 h-4 text-rose-400" />
              Server-Authoritative Live Battle Arena (Python 10-Level L2 Book + WebSocket)
            </h2>
            <p className="text-xs text-slate-400">
              Powered directly by our Python 10-level Price-Time Order Book, Hawkes Flow Engine &amp; real RuntimePreTradeShield over WebSocket.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span
              className={`px-2.5 py-1 rounded-md text-[10px] font-mono font-bold flex items-center gap-1.5 border ${
                transport !== "CONNECTING"
                  ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                  : "bg-amber-500/15 text-amber-300 border-amber-500/30"
              }`}
            >
              {transport !== "CONNECTING" ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
              {transport === "WS" ? "WS LIVE" : transport === "HTTP" ? "CLOUD LIVE" : "CONNECTING"}
            </span>
            <button
              onClick={toggleRun}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold flex items-center gap-1.5"
            >
              {running ? <Pause className="w-3.5 h-3.5 text-amber-400" /> : <Play className="w-3.5 h-3.5 text-emerald-400" />}
              {running ? "Pause" : "Resume"}
            </button>
            <button
              onClick={resetArena}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold flex items-center gap-1.5"
            >
              <RotateCcw className="w-3.5 h-3.5 text-cyan-400" />
              Reset
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-2">
          <ShockBtn icon={<Zap className="w-3.5 h-3.5" />} label="180ms Stale Quote" onClick={() => triggerShock("stale")} />
          <ShockBtn icon={<Droplets className="w-3.5 h-3.5" />} label="Drain 85% L2 Depth" onClick={() => triggerShock("drain")} />
          <ShockBtn icon={<AlertOctagon className="w-3.5 h-3.5" />} label="Zero-Vol Lull Trap" onClick={() => triggerShock("lull")} />
          <ShockBtn icon={<TrendingDown className="w-3.5 h-3.5" />} label="-8% Flash Sweep" onClick={() => triggerShock("sweep")} />
          <ShockBtn icon={<Timer className="w-3.5 h-3.5" />} label="Cancel-Replace Race" onClick={() => triggerShock("race")} />
          <button
            onClick={() => triggerShock("combo")}
            className="px-2.5 py-2 rounded-lg bg-gradient-to-r from-rose-600 to-amber-600 hover:from-rose-500 hover:to-amber-500 text-white text-[11px] font-bold flex items-center justify-center gap-1.5 shadow-lg shadow-rose-500/20"
          >
            <Flame className="w-3.5 h-3.5" />
            COMBO MELTDOWN
          </button>
        </div>

        {/* Live Microstructure Toxicity Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1 font-mono text-[11px]">
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-1.5 flex justify-between">
            <span className="text-slate-500">Hawkes λ</span>
            <span className={hawkesLambda > 0.8 ? "text-rose-400 font-bold" : "text-cyan-300"}>{hawkesLambda.toFixed(2)}</span>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-1.5 flex justify-between">
            <span className="text-slate-500">VPIN Toxicity</span>
            <span className={vpin > 0.55 ? "text-rose-400 font-bold" : "text-amber-300"}>{(vpin * 100).toFixed(1)}%</span>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-1.5 flex justify-between">
            <span className="text-slate-500">Kyle&apos;s λ</span>
            <span className="text-slate-200">{kyleLambda.toFixed(3)}</span>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-1.5 flex justify-between">
            <span className="text-slate-500">L2 Levels Walked</span>
            <span className="text-cyan-300">{levelsWalked} / 10</span>
          </div>
        </div>

        {banner && (
          <div className="rounded-lg border border-rose-500/50 bg-rose-500/15 px-3 py-2 text-xs font-mono font-bold text-rose-200 flex items-center justify-between animate-pulse">
            <span>ACTIVE ATTACK: {banner}</span>
            <span>TICK #{tick} · LATENCY {latencyMs.toFixed(0)} ms</span>
          </div>
        )}
      </div>

      {/* Side-by-side Bot Scoreboards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="rounded-xl border border-rose-500/35 bg-rose-950/15 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-rose-300 flex items-center gap-1.5">
              <ShieldAlert className="w-4 h-4" />
              UNSHIELDED BOT (WALKING L2 BOOK)
            </span>
            <span className="text-[11px] font-mono text-rose-400">
              {unMetrics.breaches} Inv Breaches · {unMetrics.fat_fingers} Fat-Fingers
            </span>
          </div>
          <div className="grid grid-cols-3 gap-3 font-mono pt-1">
            <div>
              <div className="text-[10px] text-slate-400">LIVE EQUITY</div>
              <div className="text-lg font-bold text-white tabular-nums">{fmtUsd(unMetrics.equity)}</div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400">DRAWDOWN</div>
              <div className="text-lg font-bold text-rose-400 tabular-nums">-{unMetrics.dd_pct.toFixed(1)}%</div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400">POSITION</div>
              <div className="text-lg font-bold text-amber-300 tabular-nums">{Math.round(unMetrics.pos)} sh</div>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-emerald-500/35 bg-emerald-950/15 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-emerald-300 flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4" />
              QUANTPROOF-SHIELDED BOT (LIVE ENGINE)
            </span>
            <span className="text-[11px] font-mono text-emerald-400">
              {shMetrics.blocks} Blocked · {shMetrics.clamps} Clamped
            </span>
          </div>
          <div className="grid grid-cols-3 gap-3 font-mono pt-1">
            <div>
              <div className="text-[10px] text-slate-400">LIVE EQUITY</div>
              <div className="text-lg font-bold text-white tabular-nums">{fmtUsd(shMetrics.equity)}</div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400">DRAWDOWN</div>
              <div className="text-lg font-bold text-emerald-400 tabular-nums">-{shMetrics.dd_pct.toFixed(1)}%</div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400">SAVED LIVE</div>
              <div className="text-lg font-bold text-cyan-300 tabular-nums">{fmtUsd(shMetrics.equity - unMetrics.equity)}</div>
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <div className="xl:col-span-8 rounded-xl border border-slate-800 bg-[#0B1120] p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
              Real-Time Head-to-Head Equity Stream
            </h3>
            <span className="text-[11px] font-mono text-slate-400">
              Mid: <strong className="text-cyan-300">${truePrice.toFixed(2)}</strong> · Feed:{" "}
              <strong className="text-amber-300">${feedPrice.toFixed(2)}</strong> · Spread: {spreadBps.toFixed(1)} bps
            </span>
          </div>
          <div className="h-[260px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={history}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="tick" stroke="#64748B" tick={{ fontSize: 10 }} />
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
                <ReferenceLine
                  y={config.initial_capital * (1 - config.max_drawdown_pct)}
                  stroke="#F59E0B"
                  strokeDasharray="4 4"
                />
                <Line type="monotone" dataKey="unshielded" name="Unshielded Bot" stroke="#F43F5E" strokeWidth={2.5} dot={false} isAnimationActive={false} />
                <Line type="monotone" dataKey="shielded" name="QuantProof Shielded" stroke="#10B981" strokeWidth={2.5} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Real Python L2 Order Book Ladder */}
        <div className="xl:col-span-4 rounded-xl border border-slate-800 bg-[#0B1120] p-4">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">Live 10-Level L2 Book (Top 5)</h3>
            <span className="text-[10px] font-mono text-slate-500">DEPTH {Math.round(bidDepth)} sh</span>
          </div>
          <div className="space-y-1 font-mono text-[11px]">
            {asks.map((a, i) => (
              <div key={`a${i}`} className="relative flex justify-between px-2 py-0.5 rounded overflow-hidden">
                <div
                  className="absolute inset-y-0 right-0 bg-rose-500/20"
                  style={{ width: `${Math.min(100, (a.size / 180) * 100)}%` }}
                />
                <span className="relative text-rose-300">${a.price.toFixed(2)}</span>
                <span className="relative text-slate-300">{a.size}</span>
              </div>
            ))}
            <div className="border-y border-slate-800 py-1 text-center text-[10px] text-cyan-300 font-bold">
              SPREAD {spreadBps.toFixed(1)} bps · MID ${truePrice.toFixed(2)}
            </div>
            {bids.map((b, i) => (
              <div key={`b${i}`} className="relative flex justify-between px-2 py-0.5 rounded overflow-hidden">
                <div
                  className="absolute inset-y-0 right-0 bg-emerald-500/20"
                  style={{ width: `${Math.min(100, (b.size / 180) * 100)}%` }}
                />
                <span className="relative text-emerald-300">${b.price.toFixed(2)}</span>
                <span className="relative text-slate-300">{b.size}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Live Microsecond Intercept Log */}
      <div className="rounded-xl border border-slate-800 bg-[#05080F] p-4">
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-400">
            Real RuntimePreTradeShield Intercept Stream (Measured Python μs)
          </h3>
          <span className="text-[10px] font-mono text-slate-500">SERVER-AUTHORITATIVE TELEMETRY</span>
        </div>
        {logs.length === 0 ? (
          <div className="text-xs font-mono text-slate-500 py-3">
            Tape calm — click any red-team shock button above to watch the Python Shield intercept exploits live!
          </div>
        ) : (
          <div className="space-y-1 max-h-40 overflow-auto font-mono text-[11px]">
            {logs.map((l, idx) => (
              <div key={idx} className="flex items-center justify-between gap-2 text-slate-300 border-b border-slate-900 pb-1">
                <div className="flex items-center gap-2 truncate">
                  <span className="text-slate-500">[t={l.tick}]</span>
                  <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 text-[10px] font-bold">
                    {l.code}
                  </span>
                  <span className="truncate">{l.detail}</span>
                </div>
                <span className="text-amber-300 shrink-0">{l.latencyUs} μs</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function ShockBtn({ icon, label, onClick }: { icon: React.ReactNode; label: string; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="px-2.5 py-2 rounded-lg border border-rose-500/35 bg-rose-950/25 hover:bg-rose-900/40 text-rose-200 text-[11px] font-semibold flex items-center justify-center gap-1.5 transition-all"
    >
      {icon}
      {label}
    </button>
  );
}
