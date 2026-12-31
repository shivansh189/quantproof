export type StrategyType = "avellaneda_stoikov" | "stat_arb_pairs" | "momentum_breakout";

export interface StrategyConfig {
  strategy_type: StrategyType;
  initial_capital: number;
  initial_price: number;
  max_leverage: number;
  max_inventory: number;
  max_order_size: number;
  max_drawdown_pct: number;
  base_order_size: number;
  risk_aversion: number;
  cancel_latency_ms: number;
  max_stale_feed_bps: number;
  max_single_step_gap_pct: number;
}

export interface StrategyCatalogItem {
  id: StrategyType;
  name: string;
  tagline: string;
  known_risk_surface: string[];
  default_config: StrategyConfig;
}

export interface InvariantResult {
  id: string;
  name: string;
  category: string;
  mathematical_spec: string;
  unshielded_status: "PROVEN_SAFE" | "VIOLATION_FOUND" | "UNKNOWN";
  shielded_status: "PROVEN_SAFE" | "VIOLATION_FOUND" | "UNKNOWN";
  solve_time_ms: number;
  severity: string;
  summary: string;
  counterexample: Record<string, string | number | boolean> | null;
  counterexample_steps: { step: string; detail: string }[];
  smtlib2: string;
}

export interface VerificationReport {
  strategy_type: StrategyType;
  total_invariants: number;
  unshielded_violations: number;
  shielded_violations: number;
  total_solve_time_ms: number;
  all_proven_safe_with_shield: boolean;
  invariants: InvariantResult[];
  combined_smtlib2: string;
}

export interface SimulationMetrics {
  final_equity: number;
  total_return_pct: number;
  max_drawdown_pct: number;
  sharpe_ratio: number;
  max_inventory: number;
  max_leverage: number;
  total_trades: number;
  fill_rate: number;
  inventory_breaches: number;
  leverage_breaches: number;
  fat_finger_events: number;
  shield_blocks: number;
  shield_clamps: number;
  kill_switch_triggered: boolean;
  avg_levels_walked?: number;
  peak_vpin?: number;
  peak_hawkes_lambda?: number;
  avg_kyle_lambda?: number;
}

export interface ReplayTick {
  step: number;
  true_price: number;
  feed_price: number;
  bid_depth: number;
  ask_depth: number;
  spread_bps: number;
  latency_ms: number;
  unshielded_equity: number;
  unshielded_position: number;
  shielded_equity: number;
  shielded_position: number;
  shock_event: string | null;
  shield_action: string | null;
}

export interface AttackGenome {
  liquidity_drain_factor: number;
  stale_feed_bps: number;
  cancel_latency_spike_ms: number;
  directional_sweep_intensity: number;
  vol_collapse_window_start: number;
  flash_shock_start: number;
  flash_shock_duration: number;
  attack_cost_score: number;
}

export interface GenerationProgress {
  generation: number;
  best_damage: number;
  mean_damage: number;
  attack_cost: number;
}

export interface FuzzReport {
  strategy_type: StrategyType;
  fragility_score: number;
  normal_metrics: SimulationMetrics;
  unshielded_attack_metrics: SimulationMetrics;
  shielded_attack_metrics: SimulationMetrics;
  equity_saved_usd: number;
  drawdown_reduction_pct: number;
  best_attack: AttackGenome;
  generations: GenerationProgress[];
  replay_ticks: ReplayTick[];
  normal_equity_curve: { step: number; equity: number; price: number }[];
  overfitting_audit?: {
    observed_sharpe: number;
    deflated_sharpe_prob: number;
    pbo_probability: number;
    skewness: number;
    kurtosis: number;
    min_track_record_len: number;
    trials_assumed: number;
    overfitting_verdict: string;
  };
}

export interface LatencyBenchmark {
  iterations: number;
  p50_us: number;
  p95_us: number;
  p99_us: number;
  max_us: number;
  throughput_checks_per_sec: number;
}

export interface ShieldArtifact {
  strategy_type: StrategyType;
  active_guards: {
    id: string;
    name: string;
    mitigates: string;
    threshold: string;
    proven_by: string;
  }[];
  latency_benchmark: LatencyBenchmark;
  rust_code: string;
  python_code: string;
  smtlib2_certificate: string;
}

export interface FullAuditReport {
  config: StrategyConfig;
  verification: VerificationReport;
  fuzzing: FuzzReport;
  shield: ShieldArtifact;
}

export interface HistoricalCrisisResult {
  id: string;
  name: string;
  date: string;
  market: string;
  summary: string;
  unshielded: SimulationMetrics;
  shielded: SimulationMetrics;
  equity_saved_usd: number;
  drawdown_reduction_pct: number;
  curve: { step: number; price: number; unshielded: number; shielded: number }[];
}

export interface HistoricalSuiteReport {
  strategy_type: string;
  crises_tested: number;
  total_equity_saved_across_crises: number;
  crises: HistoricalCrisisResult[];
}

export interface CustomAstFinding {
  id: string;
  severity: string;
  title: string;
  detail: string;
  mapped_invariant: string;
}

export interface CustomAuditReport {
  ast_analysis: {
    valid: boolean;
    findings_count: number;
    findings: CustomAstFinding[];
    signals: Record<string, boolean>;
    symbolic_z3?: {
      mode: string;
      symbolic_paths_analyzed: number;
      ast_nodes_translated: number;
    };
  };
  verification: VerificationReport;
  normal_metrics: SimulationMetrics;
  unshielded_attack_metrics: SimulationMetrics;
  shielded_attack_metrics: SimulationMetrics;
  equity_saved_usd: number;
  drawdown_reduction_pct: number;
  replay: {
    step: number;
    NormalMarket: number;
    UnshieldedAttack: number;
    ShieldedAttack: number;
    UnshieldedPos: number;
    ShieldedPos: number;
    TruePrice: number;
    shield_action: string | null;
  }[];
  shield: ShieldArtifact;
  autopatched_code: string;
}

export interface CsvDatasetItem {
  id: string;
  filename: string;
  name: string;
  symbol: string;
}

export interface CsvReplayReport {
  dataset_name: string;
  inject_venue_stress: boolean;
  metadata: {
    rows_parsed: number;
    raw_start_price: number;
    raw_end_price: number;
    raw_min_price: number;
    raw_max_price: number;
    asset_return_pct: number;
    stress_ticks_detected: number;
  };
  unshielded: SimulationMetrics;
  shielded: SimulationMetrics;
  equity_saved_usd: number;
  drawdown_reduction_pct: number;
  curve: {
    step: number;
    timestamp: string;
    price: number;
    unshielded: number;
    shielded: number;
    unshielded_pos: number;
    shielded_pos: number;
    stress: boolean;
    shield_action: string | null;
  }[];
}

export interface ComplianceCertificateReport {
  certificate_id: string;
  issued_at: string;
  sha256_digest: string;
  ed25519_signature_b64?: string;
  ed25519_public_key_b64?: string;
  controls: {
    framework: string;
    control: string;
    status: string;
    evidence: string;
  }[];
  ci_yaml: string;
  html_report: string;
}
