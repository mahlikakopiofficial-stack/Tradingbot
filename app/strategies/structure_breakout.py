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
    for i in range(left, len(rows) - right):
        high = rows[i]["high"]
        low = rows[i]["low"]
        if all(high > rows[j]["high"] for j in range(i - left, i)) and all(
            high >= rows[j]["high"] for j in range(i + 1, i + right + 1)
        ):
            highs.append((i, high))
        if all(low < rows[j]["low"] for j in range(i - left, i)) and all(
            low <= rows[j]["low"] for j in range(i + 1, i + right + 1)
        ):
            lows.append((i, low))
    return highs, lows


class StructureBreakoutStrategy:
    """5m HH/HL or LL/LH trend structure with confirmed swing breakout.

    The evaluator caches sequential candle prefixes, so historical backtests
    update EMA and confirmed pivots incrementally instead of rescanning all
    prior candles on every bar. Cache reuse requires the same first candle
    object and a strictly extended prefix.
    """

    def __init__(self, left=2, right=2, ema_period=200, volume_period=20,
                 volume_multiple=1.2):
        self.left = int(left)
        self.right = int(right)
        self.ema_period = int(ema_period)
        self.volume_period = int(volume_period)
        self.volume_multiple = float(volume_multiple)
        if min(self.left, self.right, self.ema_period, self.volume_period) <= 0:
            raise ValueError("Pivot and indicator periods must be positive.")
        if not isfinite(self.volume_multiple) or self.volume_multiple <= 0:
            raise ValueError("volume_multiple must be a positive finite number.")
        self._reset_cache()

    def _reset_cache(self):
        self._rows = []
        self._highs = []
        self._lows = []
        self._ema_value = None
        self._first_row_id = None

    def _append_row(self, item):
        try:
            row = {key: float(item[key]) for key in ("open", "high", "low", "close", "volume")}
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Structure strategy received invalid OHLCV data.") from exc
        if not all(isfinite(value) for value in row.values()):
            raise ValueError("Structure strategy received non-finite OHLCV data.")
        if (
            row["volume"] < 0 or row["low"] <= 0
            or row["high"] < max(row["open"], row["close"], row["low"])
            or row["low"] > min(row["open"], row["close"], row["high"])
        ):
            raise ValueError("Structure strategy received invalid OHLCV data.")
        row["timestamp"] = str(item.get("timestamp", ""))
        self._rows.append(row)

        if len(self._rows) == self.ema_period:
            self._ema_value = sum(r["close"] for r in self._rows) / self.ema_period
        elif len(self._rows) > self.ema_period:
            alpha = 2.0 / (self.ema_period + 1)
            self._ema_value = alpha * row["close"] + (1.0 - alpha) * self._ema_value

        pivot_index = len(self._rows) - self.right - 1
        if pivot_index < self.left:
            return
        pivot = self._rows[pivot_index]
        left_rows = self._rows[pivot_index - self.left:pivot_index]
        right_rows = self._rows[pivot_index + 1:pivot_index + self.right + 1]
        if len(right_rows) != self.right:
            return
        if all(pivot["high"] > r["high"] for r in left_rows) and all(
            pivot["high"] >= r["high"] for r in right_rows
        ):
            self._highs.append((pivot_index, pivot["high"]))
        if all(pivot["low"] < r["low"] for r in left_rows) and all(
            pivot["low"] <= r["low"] for r in right_rows
        ):
            self._lows.append((pivot_index, pivot["low"]))

    def _sync_history(self, candles):
        if not candles:
            self._reset_cache()
            return
        first_id = id(candles[0])
        can_extend = (
            self._first_row_id == first_id
            and len(candles) >= len(self._rows)
            and self._rows
        )
        if can_extend and len(candles) == len(self._rows):
            if str(candles[-1].get("timestamp", "")) == self._rows[-1]["timestamp"]:
                return
            can_extend = False
        if (
            can_extend
            and len(candles) == len(self._rows) + 1
            and str(candles[-2].get("timestamp", "")) == self._rows[-1]["timestamp"]
        ):
            self._append_row(candles[-1])
            return
        self._reset_cache()
        self._first_row_id = first_id
        for item in candles:
            self._append_row(item)

    def evaluate(self, candles, spread_bps=None, allow_short=False):
        minimum = max(self.ema_period + 1, self.volume_period + 2, 220)
        if not isinstance(candles, list) or len(candles) < minimum:
            return {
                "ready": False, "action": "hold", "entry_allowed": False,
                "score": 0.0,
                "reason": f"Warming up: {minimum} completed candles required.",
                "indicators": {},
            }
        self._sync_history(candles)
        if len(self._highs) < 3 or len(self._lows) < 3:
            return {
                "ready": True, "action": "hold", "entry_allowed": False,
                "score": 0.0, "reason": "Not enough confirmed swing points.",
                "indicators": {"ema200": self._ema_value},
            }

        last_close = self._rows[-1]["close"]
        prev_close = self._rows[-2]["close"]
        recent_volume = self._rows[-1]["volume"]
        avg_volume = sum(
            row["volume"] for row in self._rows[-self.volume_period - 1:-1]
        ) / self.volume_period
        volume_ok = avg_volume > 0 and recent_volume >= avg_volume * self.volume_multiple

        last_highs = self._highs[-3:]
        last_lows = self._lows[-3:]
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
            bullish_structure and self._ema_value is not None
            and last_close > self._ema_value
            and prev_close <= breakout_level < last_close and volume_ok
        )
        short_signal = (
            bearish_structure and self._ema_value is not None
            and last_close < self._ema_value
            and prev_close >= breakdown_level > last_close and volume_ok
        )
        action = "buy" if long_signal else "sell" if short_signal else "hold"
        return {
            "ready": True,
            "action": action,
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
                "ema200": self._ema_value, "breakout_high": breakout_level,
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
