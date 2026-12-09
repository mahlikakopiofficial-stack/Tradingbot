from math import isfinite


class Ema59_200RsiVolumeStrategy:
    """EMA 59/200 crossover with RSI(14) and relative-volume confirmation.

    Signals are emitted only on completed candles. The backtester executes at
    the following candle open. The evaluator caches an extending candle prefix
    so a historical run updates indicators once per bar rather than rescanning
    the complete history on every decision.
    """

    strategy_name = "ema59_200_rsi_volume"

    def __init__(
        self,
        fast_period=59,
        slow_period=200,
        rsi_period=14,
        volume_period=20,
        volume_multiple=1.2,
        long_rsi_min=52.0,
        long_rsi_max=70.0,
        short_rsi_min=30.0,
        short_rsi_max=48.0,
    ):
        self.fast_period = int(fast_period)
        self.slow_period = int(slow_period)
        self.rsi_period = int(rsi_period)
        self.volume_period = int(volume_period)
        self.volume_multiple = float(volume_multiple)
        self.long_rsi_min = float(long_rsi_min)
        self.long_rsi_max = float(long_rsi_max)
        self.short_rsi_min = float(short_rsi_min)
        self.short_rsi_max = float(short_rsi_max)
        if min(self.fast_period, self.slow_period, self.rsi_period, self.volume_period) <= 0:
            raise ValueError("EMA, RSI and volume periods must be positive.")
        if self.fast_period >= self.slow_period:
            raise ValueError("fast_period must be smaller than slow_period.")
        thresholds = (
            self.volume_multiple,
            self.long_rsi_min,
            self.long_rsi_max,
            self.short_rsi_min,
            self.short_rsi_max,
        )
        if not all(isfinite(value) for value in thresholds):
            raise ValueError("Strategy thresholds must be finite.")
        if self.volume_multiple <= 0:
            raise ValueError("volume_multiple must be positive.")
        if not (
            0 <= self.short_rsi_min < self.short_rsi_max
            <= self.long_rsi_min < self.long_rsi_max <= 100
        ):
            raise ValueError("RSI bands must be ordered within 0 and 100.")
        self._reset_cache()

    def _reset_cache(self):
        self._rows = []
        self._first_row_id = None
        self._fast_ema = None
        self._slow_ema = None
        self._fast_values = []
        self._slow_values = []
        self._rsi_values = []
        self._gains = []
        self._losses = []
        self._average_gain = None
        self._average_loss = None

    def _append_row(self, item):
        try:
            row = {
                key: float(item[key])
                for key in ("open", "high", "low", "close", "volume")
            }
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("EMA crossover strategy received invalid OHLCV data.") from exc
        if not all(isfinite(value) for value in row.values()):
            raise ValueError("EMA crossover strategy received non-finite OHLCV data.")
        if (
            row["volume"] < 0
            or row["low"] <= 0
            or row["high"] < max(row["open"], row["close"], row["low"])
            or row["low"] > min(row["open"], row["close"], row["high"])
        ):
            raise ValueError("EMA crossover strategy received invalid OHLCV data.")

        previous_close = self._rows[-1]["close"] if self._rows else None
        previous_volume_rows = self._rows[-self.volume_period:]
        previous_volume_average = (
            sum(value["volume"] for value in previous_volume_rows) / self.volume_period
            if len(previous_volume_rows) == self.volume_period
            else None
        )
        row["timestamp"] = str(item.get("timestamp", ""))
        row["previous_volume_average"] = previous_volume_average
        self._rows.append(row)

        closes = len(self._rows)
        close = row["close"]

        if closes == self.fast_period:
            self._fast_ema = sum(value["close"] for value in self._rows) / self.fast_period
        elif closes > self.fast_period:
            alpha = 2.0 / (self.fast_period + 1)
            self._fast_ema = alpha * close + (1.0 - alpha) * self._fast_ema
        self._fast_values.append(self._fast_ema)

        if closes == self.slow_period:
            self._slow_ema = sum(value["close"] for value in self._rows) / self.slow_period
        elif closes > self.slow_period:
            alpha = 2.0 / (self.slow_period + 1)
            self._slow_ema = alpha * close + (1.0 - alpha) * self._slow_ema
        self._slow_values.append(self._slow_ema)

        if previous_close is None:
            self._rsi_values.append(None)
            return

        change = close - previous_close
        self._gains.append(max(change, 0.0))
        self._losses.append(max(-change, 0.0))
        change_count = len(self._gains)
        if change_count == self.rsi_period:
            self._average_gain = sum(self._gains) / self.rsi_period
            self._average_loss = sum(self._losses) / self.rsi_period
        elif change_count > self.rsi_period:
            self._average_gain = (
                self._average_gain * (self.rsi_period - 1) + self._gains[-1]
            ) / self.rsi_period
            self._average_loss = (
                self._average_loss * (self.rsi_period - 1) + self._losses[-1]
            ) / self.rsi_period

        if change_count < self.rsi_period:
            self._rsi_values.append(None)
        elif self._average_loss == 0:
            self._rsi_values.append(100.0 if self._average_gain > 0 else 50.0)
        else:
            relative_strength = self._average_gain / self._average_loss
            self._rsi_values.append(100.0 - 100.0 / (1.0 + relative_strength))

    def evaluate(self, candles, spread_bps=None, allow_short=False):
        if not isinstance(candles, list):
            raise TypeError("candles must be a list.")
        if not isinstance(allow_short, bool):
            raise TypeError("allow_short must be a boolean.")
        if not candles:
            return {
                "ready": False,
                "action": "hold",
                "entry_allowed": False,
                "score": 0.0,
                "reason": "Waiting for completed candle history.",
                "indicators": {},
            }

        if (
            len(candles) < len(self._rows)
            or (self._rows and id(candles[0]) != self._first_row_id)
        ):
            self._reset_cache()
        if not self._rows:
            self._first_row_id = id(candles[0])
        for item in candles[len(self._rows):]:
            self._append_row(item)

        warmup = max(self.slow_period + 1, self.rsi_period + 1, self.volume_period + 1)
        if len(self._rows) < warmup:
            return {
                "ready": False,
                "action": "hold",
                "entry_allowed": False,
                "score": 0.0,
                "reason": f"Warming up: at least {warmup} completed candles are required.",
                "indicators": {},
            }

        fast = self._fast_values[-1]
        slow = self._slow_values[-1]
        previous_fast = self._fast_values[-2]
        previous_slow = self._slow_values[-2]
        momentum = self._rsi_values[-1]
        row = self._rows[-1]
        volume_average = row["previous_volume_average"]
        relative_volume = (
            row["volume"] / volume_average
            if volume_average is not None and volume_average > 0
            else None
        )

        crossed_up = (
            previous_fast is not None
            and previous_slow is not None
            and fast is not None
            and slow is not None
            and previous_fast <= previous_slow
            and fast > slow
        )
        crossed_down = (
            previous_fast is not None
            and previous_slow is not None
            and fast is not None
            and slow is not None
            and previous_fast >= previous_slow
            and fast < slow
        )
        volume_confirmed = (
            relative_volume is not None
            and relative_volume >= self.volume_multiple
        )
        long_rsi_confirmed = (
            momentum is not None
            and self.long_rsi_min <= momentum <= self.long_rsi_max
        )
        short_rsi_confirmed = (
            momentum is not None
            and self.short_rsi_min <= momentum <= self.short_rsi_max
        )

        long_signal = crossed_up and long_rsi_confirmed and volume_confirmed
        short_signal = crossed_down and short_rsi_confirmed and volume_confirmed
        action = "buy" if long_signal else "sell" if short_signal else "hold"
        if long_signal:
            reason = "EMA59 crossed above EMA200 with RSI and relative volume confirmation."
        elif short_signal:
            reason = "EMA59 crossed below EMA200 with RSI and relative volume confirmation."
        elif crossed_up or crossed_down:
            reason = "EMA crossover detected, but RSI or relative-volume confirmation failed."
        else:
            reason = "No fresh EMA59/EMA200 crossover on the latest completed candle."

        return {
            "ready": True,
            "action": action,
            "entry_allowed": action == "buy" or (action == "sell" and allow_short),
            "score": 0.8 if action != "hold" else 0.0,
            "reason": reason,
            "indicators": {
                "ema59": fast,
                "ema200": slow,
                "previous_ema59": previous_fast,
                "previous_ema200": previous_slow,
                "rsi14": momentum,
                "volume": row["volume"],
                "previous_volume_average_20": volume_average,
                "relative_volume": relative_volume,
                "volume_multiple_required": self.volume_multiple,
                "crossed_up": crossed_up,
                "crossed_down": crossed_down,
                "spread_bps": spread_bps,
            },
            "rationale": [
                "EMA59 and EMA200 use close prices from completed candles only.",
                "A signal requires a fresh EMA crossover; being above or below both EMAs is not enough.",
                "Long confirmation requires RSI(14) between 52 and 70 inclusive.",
                "Short confirmation requires RSI(14) between 30 and 48 inclusive.",
                "Signal-candle volume must be at least 1.2 times the previous 20 completed candles' average.",
                "The backtest enters at the next candle open and applies the shared ATR exit and cost model.",
                "Short entries remain disabled for crypto Spot unless explicitly enabled for a research run.",
            ],
        }
