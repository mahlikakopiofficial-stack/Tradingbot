from math import isfinite


def _ema(values, period):
    if len(values) < period:
        return None
    alpha = 2.0 / (period + 1)
    current = sum(values[:period]) / period
    for value in values[period:]:
        current = alpha * value + (1.0 - alpha) * current
    return current


def _confirmed_pivots(rows, left=2, right=2):
    highs, lows = [], []
    # A pivot at i is usable only after its right-side confirmation candles exist.
    for i in range(left, len(rows) - right):
        high = rows[i]["high"]
        low = rows[i]["low"]
        if all(high > rows[j]["high"] for j in range(i-left, i)) and all(
            high >= rows[j]["high"] for j in range(i+1, i+right+1)
        ):
            highs.append((i, high))
        if all(low < rows[j]["low"] for j in range(i-left, i)) and all(
            low <= rows[j]["low"] for j in range(i+1, i+right+1)
        ):
            lows.append((i, low))
    return highs, lows


class StructureBreakoutStrategy:
    """5m HH/HL or LL/LH trend structure with confirmed swing breakout.

    Uses three rising confirmed swing highs AND lows for bullish structure,
    or three falling confirmed swing lows AND highs for bearish structure.
    Entry signal occurs only on a completed-candle close through the latest
    confirmed swing level, with EMA200 and relative-volume confirmation.
    """

    def __init__(self, left=2, right=2, ema_period=200, volume_period=20,
                 volume_multiple=1.2):
        self.left = int(left)
        self.right = int(right)
        self.ema_period = int(ema_period)
        self.volume_period = int(volume_period)
        self.volume_multiple = float(volume_multiple)

    def evaluate(self, candles, spread_bps=None, allow_short=False):
        minimum = max(self.ema_period + 1, self.volume_period + 2, 220)
        if not isinstance(candles, list) or len(candles) < minimum:
            return {"ready": False, "action": "hold", "entry_allowed": False,
                    "score": 0.0, "reason": f"Warming up: {minimum} completed candles required.",
                    "indicators": {}}
        rows = []
        for item in candles:
            row = {k: float(item[k]) for k in ("open", "high", "low", "close", "volume")}
            if not all(isfinite(v) for v in row.values()):
                raise ValueError("Structure strategy received non-finite OHLCV data.")
            if row["volume"] < 0 or row["low"] <= 0 or row["high"] < max(
                row["open"], row["close"], row["low"]
            ) or row["low"] > min(row["open"], row["close"], row["high"]):
                raise ValueError("Structure strategy received invalid OHLCV data.")
            row["timestamp"] = str(item["timestamp"])
            rows.append(row)

        closes = [r["close"] for r in rows]
        ema200 = _ema(closes, self.ema_period)
        highs, lows = _confirmed_pivots(rows, self.left, self.right)
        if len(highs) < 3 or len(lows) < 3:
            return {"ready": True, "action": "hold", "entry_allowed": False,
                    "score": 0.0, "reason": "Not enough confirmed swing points.",
                    "indicators": {"ema200": ema200}}
        last_close = closes[-1]
        prev_close = closes[-2]
        recent_volume = rows[-1]["volume"]
        avg_volume = sum(r["volume"] for r in rows[-self.volume_period-1:-1]) / self.volume_period
        volume_ok = avg_volume > 0 and recent_volume >= avg_volume * self.volume_multiple

        last_highs = highs[-3:]
        last_lows = lows[-3:]
        bullish_structure = (
            last_highs[0][1] < last_highs[1][1] < last_highs[2][1]
            and last_lows[0][1] < last_lows[1][1] < last_lows[2][1]
        )
        bearish_structure = (
            last_lows[0][1] > last_lows[1][1] > last_lows[2][1]
            and last_highs[0][1] > last_highs[1][1] > last_highs[2][1]
        )
        breakout_level = last_highs[-1][1]
        breakdown_level = last_lows[-1][1]
        long_signal = (
            bullish_structure and ema200 is not None and last_close > ema200
            and prev_close <= breakout_level < last_close and volume_ok
        )
        short_signal = (
            bearish_structure and ema200 is not None and last_close < ema200
            and prev_close >= breakdown_level > last_close and volume_ok
        )
        action = "buy" if long_signal else "sell" if short_signal else "hold"
        return {
            "ready": True, "action": action,
            "entry_allowed": action == "buy" or (action == "sell" and allow_short),
            "score": 0.8 if action != "hold" else 0.0,
            "reason": (
                "Three confirmed HHs and HLs; close broke above the latest swing high with EMA200 and volume confirmation."
                if action == "buy" else
                "Three confirmed LLs and LHs; close broke below the latest swing low with EMA200 and volume confirmation."
                if action == "sell" else
                "No confirmed three-swing structure breakout with trend and volume filters."
            ),
            "indicators": {
                "ema200": ema200, "breakout_high": breakout_level,
                "breakdown_low": breakdown_level, "volume": recent_volume,
                "volume_sma20": avg_volume, "volume_multiple": self.volume_multiple,
                "bullish_structure": bullish_structure,
                "bearish_structure": bearish_structure,
                "spread_bps": spread_bps,
            },
            "rationale": [
                "Swing pivots use two bars on each side and are only counted after confirmation.",
                "Bullish structure requires three successively higher pivot highs and three higher pivot lows.",
                "Bearish structure requires three successively lower pivot lows and three lower pivot highs.",
                "Breakout must close beyond the latest confirmed swing level; entry is at next candle open.",
                "EMA200 trend filter and 1.2x prior-20-bar average-volume filter reduce low-quality signals.",
                "No look-ahead from unconfirmed pivots; shorts remain disabled unless explicitly enabled.",
            ],
        }
