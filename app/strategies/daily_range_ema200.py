from datetime import datetime
from math import isfinite


def _price_volume_profile(candles, bins=32, value_area_fraction=0.70):
    """Approximate daily volume-at-price from completed OHLCV candles."""
    if len(candles) < 2:
        raise ValueError("At least two completed candles are required for the daily profile.")
    low = min(row["low"] for row in candles)
    high = max(row["high"] for row in candles)
    if high <= low:
        return {
            "poc": None, "vah": None, "val": None,
            "daily_high": high, "daily_low": low, "total_volume": 0.0,
            "bins": [], "approximation": "Profile unavailable: no intraday price range.",
        }
    width = (high - low) / bins
    volumes = [0.0] * bins
    for row in candles:
        first = max(0, min(bins - 1, int((row["low"] - low) / width)))
        last = max(0, min(bins - 1, int((row["high"] - low) / width)))
        share = row["volume"] / (last - first + 1)
        for index in range(first, last + 1):
            volumes[index] += share
    total = sum(volumes)
    if total <= 0:
        return {
            "poc": None, "vah": None, "val": None,
            "daily_high": high, "daily_low": low, "total_volume": total,
            "bins": [], "approximation": "Profile unavailable: provider reported no positive volume.",
        }
    poc = max(range(bins), key=volumes.__getitem__)
    target = total * value_area_fraction
    left = right = poc
    included = volumes[poc]
    while included < target and (left > 0 or right < bins - 1):
        left_volume = volumes[left - 1] if left else -1
        right_volume = volumes[right + 1] if right < bins - 1 else -1
        if right_volume > left_volume:
            right += 1
            included += volumes[right]
        else:
            left -= 1
            included += volumes[left]
    centers = [low + (index + 0.5) * width for index in range(bins)]
    return {
        "poc": centers[poc], "vah": low + (right + 1) * width,
        "val": low + left * width, "daily_high": high, "daily_low": low,
        "total_volume": total,
        "bins": [{"price": centers[i], "volume": volumes[i]} for i in range(bins)],
        "approximation": "OHLCV candle volume evenly distributed across each candle range",
    }


def _ema_series(values, period):
    if len(values) < period:
        return []
    alpha = 2.0 / (period + 1.0)
    current = sum(values[:period]) / period
    result = [None] * (period - 1) + [current]
    for value in values[period:]:
        current = alpha * value + (1.0 - alpha) * current
        result.append(current)
    return result


def _session_key(timestamp):
    raw = str(timestamp)
    try:
        return datetime.fromisoformat(raw).date().isoformat()
    except ValueError as exc:
        raise ValueError("Candle timestamp must be ISO-8601.") from exc


class DailyRangeEMA200Strategy:
    """Long-only 5m EMA200 cross strategy with a developing daily volume profile."""

    name = "daily_range_volume_profile_ema200_long"
    version = "1.0.0"
    timeframe = "5"

    def __init__(self, ema_period=200, profile_bins=32, value_area_fraction=0.70, max_spread_bps=25.0):
        self.ema_period = int(ema_period)
        self.profile_bins = int(profile_bins)
        self.value_area_fraction = float(value_area_fraction)
        self.max_spread_bps = float(max_spread_bps)
        if self.ema_period != 200:
            raise ValueError("This strategy is defined with EMA 200.")
        if not 8 <= self.profile_bins <= 100:
            raise ValueError("Profile bins must be between 8 and 100.")
        if not 0.5 <= self.value_area_fraction <= 0.9:
            raise ValueError("Value-area fraction must be between 0.5 and 0.9.")

    def evaluate(self, candles, spread_bps=None, allow_short=False):
        del allow_short
        if not isinstance(candles, list) or len(candles) < self.ema_period + 1:
            return {
                "ready": False, "action": "hold", "entry_allowed": False,
                "score": 0.0,
                "reason": "Warming up: at least 201 completed 5-minute candles are required.",
                "indicators": {},
                "rationale": ["Only completed 5-minute candles are evaluated."],
            }
        rows, prior_timestamp = [], None
        for candle in candles:
            try:
                row = {field: float(candle[field]) for field in ("open", "high", "low", "close", "volume")}
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("Each candle must contain numeric OHLCV fields.") from exc
            if not all(isfinite(value) for value in row.values()):
                raise ValueError("Candle contains a non-finite OHLCV value.")
            if min(row["open"], row["high"], row["low"], row["close"]) <= 0 or row["volume"] < 0:
                raise ValueError("Candle prices must be positive and volume non-negative.")
            if row["high"] < max(row["open"], row["close"], row["low"]) or row["low"] > min(row["open"], row["close"], row["high"]):
                raise ValueError("Candle OHLC values are inconsistent.")
            timestamp = str(candle.get("timestamp", ""))
            if not timestamp or (prior_timestamp is not None and timestamp <= prior_timestamp):
                raise ValueError("Candles must have strictly increasing ISO timestamps.")
            prior_timestamp = timestamp
            row["timestamp"] = timestamp
            rows.append(row)

        ema_values = _ema_series([row["close"] for row in rows], self.ema_period)
        previous_ema, current_ema = ema_values[-2], ema_values[-1]
        previous_close, current = rows[-2]["close"], rows[-1]
        current_day = _session_key(current["timestamp"])
        daily_rows = [row for row in rows if _session_key(row["timestamp"]) == current_day]
        if len(daily_rows) < 2:
            return {
                "ready": False, "action": "hold", "entry_allowed": False,
                "score": 0.0, "reason": "Daily profile warming up: at least two completed 5m candles in this daily range are required.",
                "indicators": {"ema200": current_ema, "profile_session": current_day},
            }
        profile = _price_volume_profile(daily_rows, self.profile_bins, self.value_area_fraction)
        true_ranges = []
        for index in range(max(1, len(rows) - 14), len(rows)):
            row, previous = rows[index], rows[index - 1]
            true_ranges.append(max(
                row["high"] - row["low"],
                abs(row["high"] - previous["close"]),
                abs(row["low"] - previous["close"]),
            ))
        atr14 = sum(true_ranges) / len(true_ranges) if len(true_ranges) == 14 else None
        crossed_up = previous_close <= previous_ema and current["close"] > current_ema
        crossed_down = previous_close >= previous_ema and current["close"] < current_ema
        ema_slope = current_ema - previous_ema
        downtrend = current["close"] < current_ema and ema_slope < 0
        action = "buy" if crossed_up else "sell" if crossed_down or downtrend else "hold"
        reason = (
            "Completed 5m candle crossed above EMA200; long entry signal." if crossed_up else
            "Price is below EMA200 with a falling EMA200; bearish exit signal." if downtrend else
            "Completed 5m candle crossed below EMA200; exit long signal." if crossed_down else
            "No EMA200 crossover; wait for a completed 5m candle."
        )
        if spread_bps is not None and spread_bps < 0 and action == "buy":
            action, reason = "hold", "Invalid negative spread; entry blocked."
        return {
            "ready": True, "action": action, "entry_allowed": action == "buy",
            "score": 1.0 if action == "buy" else 0.0, "reason": reason,
            "strategy": self.name, "strategy_version": self.version, "timeframe": self.timeframe,
            "indicators": {
                "ema200": current_ema, "ema200_previous": previous_ema,
                "ema200_series": ema_values,
                "ema200_slope": ema_slope, "atr14": atr14, "daily_profile": profile,
                "poc": profile["poc"], "vah": profile["vah"], "val": profile["val"],
                "daily_high": profile["daily_high"], "daily_low": profile["daily_low"],
                "current_candle_timestamp": current["timestamp"],
                "profile_session": current_day, "profile_candle_count": len(daily_rows),
                "crossed_above_ema200": crossed_up, "crossed_below_ema200": crossed_down,
                "downtrend": downtrend, "spread_bps": spread_bps,
            },
            "rationale": [
                "Daily fixed range resets when the provider candle timestamp changes date.",
                "Daily POC/VAH/VAL use completed 5m candles in the current daily range.",
                "Volume-at-price is an OHLCV approximation; FX volume may be tick volume.",
                "Long entries occur only on a completed-candle cross above EMA200; bearish conditions are exit-only.",
                "No short positions are opened by this strategy.",
            ],
        }
