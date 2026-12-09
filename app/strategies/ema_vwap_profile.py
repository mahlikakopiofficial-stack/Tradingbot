from math import isfinite


def _ema_series(values, period=20):
    if len(values) < period:
        return []
    alpha = 2.0 / (period + 1)
    current = sum(values[:period]) / period
    output = [None] * (period - 1) + [current]
    for value in values[period:]:
        current = alpha * value + (1.0 - alpha) * current
        output.append(current)
    return output


def _volume_profile(rows, bins=24):
    low = min(row["low"] for row in rows)
    high = max(row["high"] for row in rows)
    if high <= low:
        return None
    width = (high - low) / bins
    volumes = [0.0] * bins
    for row in rows:
        first = max(0, min(bins - 1, int((row["low"] - low) / width)))
        last = max(0, min(bins - 1, int((row["high"] - low) / width)))
        share = row["volume"] / (last - first + 1)
        for index in range(first, last + 1):
            volumes[index] += share
    poc = max(range(bins), key=volumes.__getitem__)
    target = sum(volumes) * 0.70
    left = right = poc
    accumulated = volumes[poc]
    while accumulated < target and (left > 0 or right < bins - 1):
        left_volume = volumes[left - 1] if left > 0 else -1
        right_volume = volumes[right + 1] if right < bins - 1 else -1
        if right_volume > left_volume:
            right += 1
            accumulated += volumes[right]
        else:
            left -= 1
            accumulated += volumes[left]
    return {
        "poc": low + (poc + 0.5) * width,
        "vah": low + (right + 1) * width,
        "val": low + left * width,
    }


class EmaVwapProfileStrategy:
    """EMA20(close/open/HLC3) + UTC-session VWAP + rolling OHLCV volume profile.

    Volume Profile is an approximation: each candle's volume is distributed
    evenly over its high-low range. This is not trade-level volume-at-price.
    """

    def __init__(self, ema_period=20, profile_lookback=96, profile_bins=24):
        self.ema_period = int(ema_period)
        self.profile_lookback = int(profile_lookback)
        self.profile_bins = int(profile_bins)

    def evaluate(self, candles, spread_bps=None, allow_short=False):
        if not isinstance(candles, list) or len(candles) < max(100, self.ema_period + 5):
            return {
                "ready": False,
                "action": "hold",
                "entry_allowed": False,
                "score": 0.0,
                "reason": "Warming up: at least 100 completed candles are required.",
                "indicators": {},
            }

        rows = []
        for item in candles:
            row = {key: float(item[key]) for key in ("open", "high", "low", "close", "volume")}
            if not all(isfinite(value) for value in row.values()):
                raise ValueError("EMA/VWAP strategy received non-finite OHLCV data.")
            if row["volume"] < 0 or row["low"] <= 0 or row["high"] < max(row["open"], row["close"], row["low"]) or row["low"] > min(row["open"], row["close"], row["high"]):
                raise ValueError("EMA/VWAP strategy received invalid OHLCV data.")
            row["timestamp"] = str(item["timestamp"])
            rows.append(row)

        closes = [row["close"] for row in rows]
        opens = [row["open"] for row in rows]
        hlc3 = [(row["high"] + row["low"] + row["close"]) / 3.0 for row in rows]
        ema_close = _ema_series(closes, self.ema_period)
        ema_open = _ema_series(opens, self.ema_period)
        ema_hlc3 = _ema_series(hlc3, self.ema_period)
        if not ema_close or ema_close[-1] is None or ema_close[-4] is None:
            return {"ready": False, "action": "hold", "entry_allowed": False, "score": 0.0, "reason": "EMA warm-up.", "indicators": {}}

        # Standard crypto VWAP reset at 00:00 UTC each day, using completed bars only.
        current_day = rows[-1]["timestamp"][:10]
        session_rows = []
        for row in reversed(rows):
            if row["timestamp"][:10] != current_day:
                break
            session_rows.append(row)
        session_rows.reverse()
        session_volume = sum(row["volume"] for row in session_rows)
        vwap = (
            sum(((row["high"] + row["low"] + row["close"]) / 3.0) * row["volume"] for row in session_rows) / session_volume
            if session_volume > 0 else None
        )

        # Exclude the signal candle so its volume cannot alter the profile levels used to judge it.
        profile_rows = rows[-self.profile_lookback - 1:-1]
        profile = _volume_profile(profile_rows, self.profile_bins)
        if profile is None or vwap is None:
            return {"ready": False, "action": "hold", "entry_allowed": False, "score": 0.0, "reason": "VWAP or Volume Profile unavailable.", "indicators": {}}

        current = rows[-1]
        ema_values = (ema_close[-1], ema_hlc3[-1], ema_open[-1])
        prior_ema_values = (ema_close[-4], ema_hlc3[-4], ema_open[-4])
        cluster_top = max(ema_values)
        cluster_bottom = min(ema_values)
        rising = all(now > before for now, before in zip(ema_values, prior_ema_values))
        falling = all(now < before for now, before in zip(ema_values, prior_ema_values))

        true_ranges = []
        for index in range(max(1, len(rows) - 14), len(rows)):
            row, previous = rows[index], rows[index - 1]
            true_ranges.append(max(row["high"] - row["low"], abs(row["high"] - previous["close"]), abs(row["low"] - previous["close"])))
        atr = sum(true_ranges) / len(true_ranges) if true_ranges else 0.0

        # Signal candle must test the EMA/VWAP area and close back beyond all trend lines.
        long_reclaim = (
            current["low"] <= max(cluster_top, vwap) * 1.002
            and current["close"] > cluster_top
            and current["close"] > vwap
        )
        short_reclaim = (
            current["high"] >= min(cluster_bottom, vwap) * 0.998
            and current["close"] < cluster_bottom
            and current["close"] < vwap
        )
        long_profile = current["close"] >= profile["poc"] and current["close"] <= profile["vah"] + 0.5 * atr
        short_profile = current["close"] <= profile["poc"] and current["close"] >= profile["val"] - 0.5 * atr
        long_setup = rising and long_reclaim and long_profile
        short_setup = falling and short_reclaim and short_profile

        action = "buy" if long_setup else "sell" if short_setup else "hold"
        entry_allowed = action == "buy" or (action == "sell" and allow_short)
        return {
            "ready": True,
            "action": action,
            "entry_allowed": entry_allowed,
            "score": 0.75 if action != "hold" else 0.0,
            "reason": (
                "EMA20 alignment + VWAP reclaim + Volume Profile confirmation"
                if action == "buy" else
                "Bearish EMA20 alignment + VWAP rejection + Volume Profile confirmation"
                if action == "sell" else
                "No complete EMA/VWAP/Volume Profile setup."
            ),
            "indicators": {
                "ema20_close": ema_close[-1],
                "ema20_hlc3": ema_hlc3[-1],
                "ema20_open": ema_open[-1],
                "vwap_utc_session": vwap,
                "poc": profile["poc"],
                "vah": profile["vah"],
                "val": profile["val"],
                "atr14": atr,
                "ema_alignment": "bullish" if rising else "bearish" if falling else "mixed",
                "profile_lookback_bars": len(profile_rows),
                "current_candle_timestamp": current["timestamp"],
                "spread_bps": spread_bps,
            },
            "rationale": [
                "EMA20 is calculated separately from close, HLC3 average, and open prices.",
                "VWAP resets at 00:00 UTC for each crypto session.",
                "Volume Profile uses the previous 96 completed bars and a 70% value area; current bar is excluded.",
                "Entries require a pullback/reclaim, directional EMA alignment, VWAP agreement, and POC/value-area context.",
            ],
        }
