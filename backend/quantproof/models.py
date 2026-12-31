from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class StrategyType(str, Enum):
    AVELLANEDA_STOIKOV = "avellaneda_stoikov"
    STAT_ARB_PAIRS = "stat_arb_pairs"
    MOMENTUM_BREAKOUT = "momentum_breakout"


class StrategyConfig(BaseModel):
    strategy_type: StrategyType = StrategyType.AVELLANEDA_STOIKOV
    initial_capital: float = Field(100_000.0, gt=0, description="Starting equity in USD")
    initial_price: float = Field(100.0, gt=0, description="Reference asset mid-price")
    max_leverage: float = Field(3.0, gt=0, le=20.0, description="Maximum allowed gross leverage")
    max_inventory: float = Field(1200.0, gt=0, description="Hard net position cap (shares)")
    max_order_size: float = Field(250.0, gt=0, description="Hard single-order fat-finger cap (shares)")
    max_drawdown_pct: float = Field(0.15, gt=0.01, lt=0.95, description="Maximum permitted equity drawdown (fraction)")
    base_order_size: float = Field(150.0, gt=0, description="Nominal strategy order size")
    risk_aversion: float = Field(0.15, gt=0.001, description="Inventory risk aversion (gamma)")
    cancel_latency_ms: float = Field(45.0, ge=0.0, description="Exchange cancel-ack round-trip latency (ms)")
    max_stale_feed_bps: float = Field(80.0, ge=0.0, description="Max tolerable quote staleness (bps)")
    max_single_step_gap_pct: float = Field(0.06, gt=0.005, lt=0.5, description="Worst-case single-step gap bound for formal proof")


class InvariantStatus(str, Enum):
    PROVEN_SAFE = "PROVEN_SAFE"
    VIOLATION_FOUND = "VIOLATION_FOUND"
    UNKNOWN = "UNKNOWN"


class InvariantResult(BaseModel):
    id: str
    name: str
    category: str
    mathematical_spec: str
    unshielded_status: InvariantStatus
    shielded_status: InvariantStatus
    solve_time_ms: float
    severity: str
    summary: str
    counterexample: Optional[Dict[str, Any]] = None
    counterexample_steps: List[Dict[str, Any]] = Field(default_factory=list)
    smtlib2: str


class VerificationReport(BaseModel):
    strategy_type: StrategyType
    total_invariants: int
    unshielded_violations: int
    shielded_violations: int
    total_solve_time_ms: float
    all_proven_safe_with_shield: bool
    invariants: List[InvariantResult]
    combined_smtlib2: str


class SimulationMetrics(BaseModel):
    final_equity: float
    total_return_pct: float
    max_drawdown_pct: float
    sharpe_ratio: float
    max_inventory: float
    max_leverage: float
    total_trades: int
    fill_rate: float
    inventory_breaches: int
    leverage_breaches: int
    fat_finger_events: int
    shield_blocks: int = 0
    shield_clamps: int = 0
    kill_switch_triggered: bool = False
    avg_levels_walked: float = 0.0
    peak_vpin: float = 0.0
    peak_hawkes_lambda: float = 0.0
    avg_kyle_lambda: float = 0.0


class ReplayTick(BaseModel):
    step: int
    true_price: float
    feed_price: float
    bid_depth: float
    ask_depth: float
    spread_bps: float
    latency_ms: float
    unshielded_equity: float
    unshielded_position: float
    shielded_equity: float
    shielded_position: float
    shock_event: Optional[str] = None
    shield_action: Optional[str] = None


class AttackGenome(BaseModel):
    liquidity_drain_factor: float
    stale_feed_bps: float
    cancel_latency_spike_ms: float
    directional_sweep_intensity: float
    vol_collapse_window_start: int
    flash_shock_start: int
    flash_shock_duration: int
    attack_cost_score: float


class GenerationProgress(BaseModel):
    generation: int
    best_damage: float
    mean_damage: float
    attack_cost: float


class FuzzReport(BaseModel):
    strategy_type: StrategyType
    fragility_score: float
    normal_metrics: SimulationMetrics
    unshielded_attack_metrics: SimulationMetrics
    shielded_attack_metrics: SimulationMetrics
    equity_saved_usd: float
    drawdown_reduction_pct: float
    best_attack: AttackGenome
    generations: List[GenerationProgress]
    replay_ticks: List[ReplayTick]
    normal_equity_curve: List[Dict[str, float]]
    overfitting_audit: Dict[str, Any] = Field(default_factory=dict)


class LatencyBenchmark(BaseModel):
    iterations: int
    p50_us: float
    p95_us: float
    p99_us: float
    max_us: float
    throughput_checks_per_sec: float


class ShieldArtifact(BaseModel):
    strategy_type: StrategyType
    active_guards: List[Dict[str, Any]]
    latency_benchmark: LatencyBenchmark
    rust_code: str
    python_code: str
    smtlib2_certificate: str


class FullAuditReport(BaseModel):
    config: StrategyConfig
    verification: VerificationReport
    fuzzing: FuzzReport
    shield: ShieldArtifact
