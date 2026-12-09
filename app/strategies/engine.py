from app.models import Signal
from app.strategies.volume_liquidity import VolumeLiquidityStrategy


class StrategyEngine:
    """Build dashboard signals from the same completed-candle strategy as automation."""

    def __init__(self):
        from app.config import get_settings
        self.cfg = get_settings()
        self.strategy = VolumeLiquidityStrategy(**self.cfg.strategy_parameters())

    def evaluate(self, snapshot, candles=None):
        result = self.strategy.evaluate(
            candles or [],
            spread_bps=snapshot.spread_bps,
            allow_short=snapshot.asset_class == "forex",
        )
        spread = snapshot.spread_bps
        regime = (
            "unknown" if spread is None
            else "wide-spread" if spread > self.cfg.max_spread_bps
            else "normal-spread"
        )
        mid = snapshot.mid
        half_spread = spread / 20000 if spread is not None else None
        return Signal(
            symbol=snapshot.symbol,
            asset_class=snapshot.asset_class,
            score=result.get("score", 0.0),
            regime=regime,
            components={"volume_liquidity_strategy": result},
            quote_bid=mid * (1 - half_spread) if mid and half_spread is not None else None,
            quote_ask=mid * (1 + half_spread) if mid and half_spread is not None else None,
            rationale=result.get("rationale", [result.get("reason", "No signal")]),
        )
