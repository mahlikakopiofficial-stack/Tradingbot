from app.models import Signal
from app.strategies.daily_range_ema200 import DailyRangeEMA200Strategy


class StrategyEngine:
    """Build dashboard signals from the same completed-candle strategy as automation."""

    def __init__(self):
        from app.config import get_settings
        self.cfg = get_settings()
        self.strategy = DailyRangeEMA200Strategy(max_spread_bps=self.cfg.max_spread_bps)

    def evaluate(self, snapshot, candles=None):
        try:
            result = self.strategy.evaluate(
                candles or [],
                spread_bps=snapshot.spread_bps,
                allow_short=snapshot.asset_class == "forex",
            )
        except ValueError as exc:
            result = {
                "ready": False, "action": "hold", "entry_allowed": False,
                "score": 0.0, "reason": f"Signal unavailable: {exc}",
                "indicators": {}, "rationale": ["Insufficient or unusable candle data; no signal emitted."],
            }
        spread = snapshot.spread_bps
        if snapshot.asset_class == "forex" and spread is None:
            result["entry_allowed"] = False
            result["reason"] = (
                result.get("reason", "No signal")
                + "; FX entry blocked because the public quote has no bid/ask spread"
            )
            result.setdefault("rationale", []).append(
                "FX paper entry requires a verified bid/ask quote; indicative last-price data is monitor-only."
            )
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
            components={"daily_range_ema200": result, "volume_liquidity_strategy": result},
            quote_bid=mid * (1 - half_spread) if mid and half_spread is not None else None,
            quote_ask=mid * (1 + half_spread) if mid and half_spread is not None else None,
            rationale=result.get("rationale", [result.get("reason", "No signal")]),
        )
