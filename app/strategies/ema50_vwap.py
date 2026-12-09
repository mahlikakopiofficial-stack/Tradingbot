from math import isfinite


def _ema(values, period=50):
    if len(values) < period:
        return []
    alpha = 2.0 / (period + 1)
    current = sum(values[:period]) / period
    result = [None] * (period - 1) + [current]
    for value in values[period:]:
        current = alpha * value + (1.0 - alpha) * current
        result.append(current)
    return result


class Ema50VwapStrategy:
    """5-minute EMA50 crossover confirmed by UTC-session VWAP.

    Long: previous close at/below previous EMA50, current close above EMA50
    and VWAP. Short: inverse crossover, only when explicitly enabled.
    """

    def __init__(self, ema_period=50):
        self.ema_period = int(ema_period)

    def evaluate(self, candles, spread_bps=None, allow_short=False):
        if not isinstance(candles, list) or len(candles) < self.ema_period + 2:
            return {
                "ready": False, "action": "hold", "entry_allowed": False,
                "score": 0.0, "reason": "Warming up: at least 52 completed candles are required.",
                "indicators": {},
            }

        rows = []
        for item in candles:
            row = {key: float(item[key]) for key in ("open", "high", "low", "close", "volume")}
            if not all(isfinite(value) for value in row.values()):
                raise ValueError("EMA50/VWAP strategy received non-finite OHLCV data.")
            if (
                row["volume"] < 0 or row["low"] <= 0
                or row["high"] < max(row["open"], row["close"], row["low"])
                or row["low"] > min(row["open"], row["close"], row["high"])
            ):
                raise ValueError("EMA50/VWAP strategy received invalid OHLCV data.")
            row["timestamp"] = str(item["timestamp"])
            rows.append(row)

        closes = [row["close"] for row in rows]
        ema_values = _ema(closes, self.ema_period)
        if not ema_values or ema_values[-1] is None or ema_values[-2] is None:
            return {
                "ready": False, "action": "hold", "entry_allowed": False,
                "score": 0.0, "reason": "EMA50 warm-up.", "indicators": {},
            }

        # VWAP is reset at 00:00 UTC each day; only completed candles are used.
        session_day = rows[-1]["timestamp"][:10]
        session_rows = []
        for row in reversed(rows):
            if row["timestamp"][:10] != session_day:
                break
            session_rows.append(row)
        session_rows.reverse()
        total_volume = sum(row["volume"] for row in session_rows)
        vwap = (
            sum(
                ((row["high"] + row["low"] + row["close"]) / 3.0) * row["volume"]
                for row in session_rows
            ) / total_volume
            if total_volume > 0 else None
        )
        if vwap is None:
            return {
                "ready": False, "action": "hold", "entry_allowed": False,
                "score": 0.0, "reason": "VWAP unavailable because session volume is zero.",
                "indicators": {},
            }

        previous_close = closes[-2]
        current_close = closes[-1]
        previous_ema = ema_values[-2]
        current_ema = ema_values[-1]
        crossed_up = previous_close <= previous_ema and current_close > current_ema
        crossed_down = previous_close >= previous_ema and current_close < current_ema
        long_signal = crossed_up and current_close > vwap
        short_signal = crossed_down and current_close < vwap
        action = "buy" if long_signal else "sell" if short_signal else "hold"

        return {
            "ready": True,
            "action": action,
            "entry_allowed": action == "buy" or (action == "sell" and allow_short),
            "score": 0.7 if action != "hold" else 0.0,
            "reason": (
                "Close crossed above EMA50 with VWAP confirmation."
                if action == "buy" else
                "Close crossed below EMA50 with VWAP confirmation."
                if action == "sell" else
                "No EMA50 crossover confirmed by VWAP."
            ),
            "indicators": {
                "ema50_close": current_ema,
                "vwap_utc_session": vwap,
                "previous_close": previous_close,
                "previous_ema50": previous_ema,
                "close": current_close,
                "spread_bps": spread_bps,
            },
            "rationale": [
                "EMA50 is calculated from close prices on completed 5-minute candles.",
                "VWAP uses typical price (H+L+C)/3 times volume and resets at 00:00 UTC.",
                "Long entry requires a fresh close crossover above EMA50 while above VWAP.",
                "Short signal is the inverse and is disabled in this Spot backtest.",
                "The backtest enters at the next candle open; ATR stop, target, trailing and modeled costs remain enabled.",
            ],
        }
