from app.config import get_settings
from app.strategies.indicators import atr_from_prices, bollinger, ema, macd, rsi


class EnsembleStrategy:
    def __init__(self):
        self.cfg = get_settings()

    def evaluate(self, prices, spread_bps=None):
        if len(prices) < 35:
            return {
                "ready": False,
                "action": "hold",
                "score": 0.0,
                "reason": "Warming up: 35 samples required",
                "indicators": {},
            }

        fast_ema = ema(prices, 9)
        slow_ema = ema(prices, 21)
        momentum = rsi(prices, 14)
        atr = atr_from_prices(prices, 14)
        bands = bollinger(prices, 20)
        macd_values = macd(prices)

        if any(
            value is None
            for value in (fast_ema, slow_ema, momentum, atr, bands, macd_values)
        ) or atr <= 0:
            return {
                "ready": False,
                "action": "hold",
                "score": 0.0,
                "reason": "Indicators unavailable",
                "indicators": {},
            }

        trend_vote = 1 if fast_ema > slow_ema else -1
        histogram = macd_values["histogram"]
        momentum_vote = 1 if histogram > 0 else -1 if histogram < 0 else 0
        mean_reversion_vote = (
            -1
            if prices[-1] > bands["upper"]
            else 1
            if prices[-1] < bands["lower"]
            else 0
        )
        score = (
            0.50 * trend_vote
            + 0.35 * momentum_vote
            + 0.15 * mean_reversion_vote
        )

        if spread_bps is not None and spread_bps > self.cfg.max_spread_bps:
            action = "hold"
            reason = "Spread filter"
        elif score >= 0.65 and 48 < momentum < 72:
            action = "buy"
            reason = "EMA trend and MACD momentum confirm"
        elif score <= -0.65 and 28 < momentum < 52:
            action = "sell"
            reason = "EMA downtrend and MACD confirm"
        else:
            action = "hold"
            reason = "No aligned entry"

        return {
            "ready": True,
            "action": action,
            "score": round(score, 4),
            "reason": reason,
            "indicators": {
                "ema9": fast_ema,
                "ema21": slow_ema,
                "rsi14": momentum,
                "atr14_proxy": atr,
                "macd": macd_values,
                "bollinger": bands,
                "samples": len(prices),
            },
        }
