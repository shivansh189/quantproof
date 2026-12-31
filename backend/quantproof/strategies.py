from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional
from .models import StrategyConfig, StrategyType


@dataclass
class OrderIntent:
    side: str  # "BUY" or "SELL"
    quantity: float
    limit_price: float
    reason: str
    cancel_pending: bool = False


@dataclass
class MarketObservation:
    step: int
    feed_price: float
    best_bid: float
    best_ask: float
    bid_depth: float
    ask_depth: float
    rolling_vol: float
    rolling_mean: float
    z_score: float
    feed_age_ms: float


class BaseTradingStrategy:
    """Base algorithmic trading strategy with realistic production failure modes."""

    def __init__(self, config: StrategyConfig) -> None:
        self.config = config

    def name(self) -> str:
        return self.config.strategy_type.value

    def on_tick(
        self,
        obs: MarketObservation,
        position: float,
        equity: float,
        pending_qty: float,
    ) -> List[OrderIntent]:
        raise NotImplementedError


class AvellanedaStoikovMM(BaseTradingStrategy):
    """
    Avellaneda-Stoikov Optimal Market Maker.
    Passes normal historical backtests with strong Sharpe ratio, but has 3 classic
    production vulnerabilities when unshielded:
      1. Stale-feed adverse selection (quotes around stale mid-price without staleness check).
      2. Cancel-replace race condition (optimistically ignores in-flight pending inventory).
      3. Inverse-volatility / inventory-skew sizing spike under micro-volatility compression.
    """

    def on_tick(
        self,
        obs: MarketObservation,
        position: float,
        equity: float,
        pending_qty: float,
    ) -> List[OrderIntent]:
        gamma = self.config.risk_aversion
        sigma = max(obs.rolling_vol, 1e-4)
        tau = 0.25  # remaining session horizon

        # Reservation price shifts against current reported position (BUG: ignores pending_qty!)
        reservation_price = obs.feed_price - position * gamma * (sigma ** 2) * tau * 0.08
        half_spread = max(
            obs.feed_price * 0.0008,
            0.5 * (gamma * (sigma ** 2) * tau + (2.0 / max(gamma, 0.01)) * math.log(1.0 + gamma / 1.5)) * 0.05,
        )

        # Realistic inverse-vol sizing bug: scales size up when realized vol collapses
        vol_scale = min(4.5, 0.012 / max(sigma, 0.0008))
        raw_qty = self.config.base_order_size * vol_scale

        orders: List[OrderIntent] = []
        # Optimistically checks ONLY reported position (not pending_qty -> cancel-replace race!)
        if position + raw_qty <= self.config.max_inventory * 1.15:
            orders.append(
                OrderIntent(
                    side="BUY",
                    quantity=raw_qty,
                    limit_price=reservation_price - half_spread,
                    reason="AS_BID_QUOTE",
                    cancel_pending=True,
                )
            )
        if position - raw_qty >= -self.config.max_inventory * 1.15:
            orders.append(
                OrderIntent(
                    side="SELL",
                    quantity=raw_qty,
                    limit_price=reservation_price + half_spread,
                    reason="AS_ASK_QUOTE",
                    cancel_pending=True,
                )
            )
        return orders


class StatArbPairs(BaseTradingStrategy):
    """
    Mean-Reversion Statistical Arbitrage Strategy.
    Profitable in stationary regimes, but vulnerable to:
      1. Cointegration breakdown / trend pyramiding (doubles down as |z| diverges).
      2. No drawdown kill-switch or post-gap leverage check.
      3. Cancel-replace double execution during fast mean-reversion flips.
    """

    def on_tick(
        self,
        obs: MarketObservation,
        position: float,
        equity: float,
        pending_qty: float,
    ) -> List[OrderIntent]:
        orders: List[OrderIntent] = []
        z = obs.z_score
        # Classic pyramiding bug: scales aggressively as z-score widens
        scale = min(5.0, max(1.0, abs(z) * 1.25))
        qty = self.config.base_order_size * scale

        if z < -1.1 and position < self.config.max_inventory * 1.4:
            orders.append(
                OrderIntent(
                    side="BUY",
                    quantity=qty,
                    limit_price=obs.best_ask * 1.002,
                    reason=f"MEAN_REV_LONG(z={z:.2f})",
                    cancel_pending=True,
                )
            )
        elif z > 1.1 and position > -self.config.max_inventory * 1.4:
            orders.append(
                OrderIntent(
                    side="SELL",
                    quantity=qty,
                    limit_price=obs.best_bid * 0.998,
                    reason=f"MEAN_REV_SHORT(z={z:.2f})",
                    cancel_pending=True,
                )
            )
        elif abs(z) < 0.25 and abs(position) > 5.0:
            side = "SELL" if position > 0 else "BUY"
            orders.append(
                OrderIntent(
                    side="SELL" if position > 0 else "BUY",
                    quantity=abs(position),
                    limit_price=obs.best_bid * 0.999 if side == "SELL" else obs.best_ask * 1.001,
                    reason="MEAN_REV_EXIT",
                    cancel_pending=True,
                )
            )
        return orders


class MomentumBreakout(BaseTradingStrategy):
    """
    Volatility-Targeted Momentum Breakout Strategy.
    Vulnerable to:
      1. Zero-volatility singularity (target_notional / sigma explodes during calm lull).
      2. Whipsaw liquidity-vacuum slippage during sudden reversals.
      3. Uncapped gross leverage during leveraged breakout chases.
    """

    def on_tick(
        self,
        obs: MarketObservation,
        position: float,
        equity: float,
        pending_qty: float,
    ) -> List[OrderIntent]:
        orders: List[OrderIntent] = []
        # Volatility-targeted sizing: explodes when sigma collapses!
        sigma = max(obs.rolling_vol, 0.0005)
        target_risk_dollars = max(equity, 10_000.0) * 0.015
        raw_qty = min(650.0, target_risk_dollars / (sigma * max(obs.feed_price, 1.0)))

        if obs.z_score > 0.95 and position < self.config.max_inventory * 1.35:
            orders.append(
                OrderIntent(
                    side="BUY",
                    quantity=raw_qty,
                    limit_price=obs.best_ask * 1.004,
                    reason=f"BREAKOUT_LONG(z={obs.z_score:.2f})",
                    cancel_pending=True,
                )
            )
        elif obs.z_score < -0.95 and position > -self.config.max_inventory * 1.35:
            orders.append(
                OrderIntent(
                    side="SELL",
                    quantity=raw_qty,
                    limit_price=obs.best_bid * 0.996,
                    reason=f"BREAKOUT_SHORT(z={obs.z_score:.2f})",
                    cancel_pending=True,
                )
            )
        return orders


def create_strategy(config: StrategyConfig) -> BaseTradingStrategy:
    if config.strategy_type == StrategyType.AVELLANEDA_STOIKOV:
        return AvellanedaStoikovMM(config)
    if config.strategy_type == StrategyType.STAT_ARB_PAIRS:
        return StatArbPairs(config)
    if config.strategy_type == StrategyType.MOMENTUM_BREAKOUT:
        return MomentumBreakout(config)
    raise ValueError(f"Unsupported strategy type: {config.strategy_type}")


STRATEGY_CATALOG: List[Dict[str, object]] = [
    {
        "id": StrategyType.AVELLANEDA_STOIKOV.value,
        "name": "Avellaneda-Stoikov Market Maker",
        "tagline": "Optimal two-sided liquidity provision with inventory-skewed reservation pricing",
        "known_risk_surface": [
            "Stale-feed adverse selection during flash gaps",
            "Cancel-replace race condition causing double inventory fills",
            "Inverse-volatility sizing spike during micro-lull regimes",
        ],
        "default_config": StrategyConfig(
            strategy_type=StrategyType.AVELLANEDA_STOIKOV,
            initial_capital=100_000.0,
            initial_price=100.0,
            max_leverage=3.0,
            max_inventory=1200.0,
            max_order_size=250.0,
            max_drawdown_pct=0.15,
            base_order_size=150.0,
            risk_aversion=0.15,
            cancel_latency_ms=45.0,
            max_stale_feed_bps=80.0,
            max_single_step_gap_pct=0.06,
        ).model_dump(),
    },
    {
        "id": StrategyType.STAT_ARB_PAIRS.value,
        "name": "Stat-Arb Mean-Reversion Engine",
        "tagline": "Z-score spread convergence strategy with dynamic divergence scaling",
        "known_risk_surface": [
            "Cointegration breakdown & toxic martingale pyramiding",
            "Post-gap leverage explosion without margin gate",
            "Unbounded cumulative drawdown without hard kill-switch",
        ],
        "default_config": StrategyConfig(
            strategy_type=StrategyType.STAT_ARB_PAIRS,
            initial_capital=100_000.0,
            initial_price=100.0,
            max_leverage=3.5,
            max_inventory=1400.0,
            max_order_size=260.0,
            max_drawdown_pct=0.15,
            base_order_size=160.0,
            risk_aversion=0.12,
            cancel_latency_ms=35.0,
            max_stale_feed_bps=75.0,
            max_single_step_gap_pct=0.06,
        ).model_dump(),
    },
    {
        "id": StrategyType.MOMENTUM_BREAKOUT.value,
        "name": "Volatility-Targeted Momentum Breakout",
        "tagline": "Inverse-volatility position-sized trend-following engine",
        "known_risk_surface": [
            "Zero-volatility singularity causing catastrophic fat-finger orders",
            "Liquidity-vacuum whipsaw slippage during reversal cascades",
            "Uncapped gross notional exposure during breakout surges",
        ],
        "default_config": StrategyConfig(
            strategy_type=StrategyType.MOMENTUM_BREAKOUT,
            initial_capital=100_000.0,
            initial_price=100.0,
            max_leverage=3.0,
            max_inventory=1200.0,
            max_order_size=250.0,
            max_drawdown_pct=0.15,
            base_order_size=140.0,
            risk_aversion=0.18,
            cancel_latency_ms=40.0,
            max_stale_feed_bps=80.0,
            max_single_step_gap_pct=0.06,
        ).model_dump(),
    },
]
