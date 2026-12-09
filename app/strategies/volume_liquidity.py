from math import isfinite


def _number(candle, field):
    try:
        value = float(candle[field])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid candle field: {field}") from exc
    if not isfinite(value):
        raise ValueError(f"Non-finite candle field: {field}")
    return value


def _validate(candles):
    if not isinstance(candles, list):
        raise TypeError("candles must be a list")
    if len(candles) < 40:
        raise ValueError("At least 40 completed candles are required.")
    rows = []
    prior_timestamp = None
    for candle in candles:
        row = {key: _number(candle, key) for key in ("open", "high", "low", "close", "volume")}
        if min(row["open"], row["high"], row["low"], row["close"]) <= 0 or row["volume"] < 0:
            raise ValueError("Candle prices must be positive and volume non-negative.")
        if row["high"] < max(row["open"], row["close"], row["low"]):
            raise ValueError("Candle high is inconsistent with OHLC.")
        if row["low"] > min(row["open"], row["close"], row["high"]):
            raise ValueError("Candle low is inconsistent with OHLC.")
        timestamp = str(candle.get("timestamp", ""))
        if not timestamp or (prior_timestamp is not None and timestamp <= prior_timestamp):
            raise ValueError("Candles must have strictly increasing timestamps.")
        prior_timestamp = timestamp
        row["timestamp"] = timestamp
        rows.append(row)
    return rows


def _volume_profile(candles, bins=32, value_area_fraction=0.70):
    """Approximate volume-at-price by evenly distributing each candle's volume across its range."""
    if not 8 <= int(bins) <= 200:
        raise ValueError("Volume profile bins must be between 8 and 200.")
    if not 0.5 <= float(value_area_fraction) <= 0.9:
        raise ValueError("Value-area fraction must be between 0.5 and 0.9.")
    lows = [row["low"] for row in candles]
    highs = [row["high"] for row in candles]
    lower, upper = min(lows), max(highs)
    if upper <= lower:
        raise ValueError("Insufficient price range to build a volume profile.")
    width = (upper - lower) / bins
    volumes = [0.0] * bins
    for row in candles:
        start = max(0, min(bins - 1, int((row["low"] - lower) / width)))
        end = max(0, min(bins - 1, int((row["high"] - lower) / width)))
        count = end - start + 1
        share = row["volume"] / count
        for index in range(start, end + 1):
            volumes[index] += share

    poc_index = max(range(bins), key=volumes.__getitem__)
    total_volume = sum(volumes)
    if total_volume <= 0:
        raise ValueError("Volume profile requires positive total volume.")
    target = total_volume * float(value_area_fraction)
    left = right = poc_index
    included = volumes[poc_index]
    while included < target and (left > 0 or right < bins - 1):
        left_volume = volumes[left - 1] if left > 0 else -1
        right_volume = volumes[right + 1] if right < bins - 1 else -1
        if right_volume > left_volume:
            right += 1
            included += volumes[right]
        else:
            left -= 1
            included += volumes[left]

    centers = [lower + (index + 0.5) * width for index in range(bins)]
    average_volume = total_volume / bins if bins else 0.0
    hvn_indices = [
        index for index in range(1, bins - 1)
        if volumes[index] >= volumes[index - 1]
        and volumes[index] >= volumes[index + 1]
        and volumes[index] >= average_volume * 1.25
    ]
    lvn_indices = [
        index for index in range(1, bins - 1)
        if volumes[index] <= volumes[index - 1]
        and volumes[index] <= volumes[index + 1]
        and volumes[index] <= average_volume * 0.75
    ]
    return {
        "poc": centers[poc_index],
        "vah": lower + (right + 1) * width,
        "val": lower + left * width,
        "total_volume": total_volume,
        "hvn": [centers[index] for index in hvn_indices],
        "lvn": [centers[index] for index in lvn_indices],
        "bins": [{"price": centers[index], "volume": volumes[index]} for index in range(bins)],
    }


def _cluster_levels(levels, tolerance_fraction):
    clusters = []
    for price in sorted(levels):
        match = next(
            (cluster for cluster in clusters
             if abs(price - cluster["price"]) / cluster["price"] <= tolerance_fraction),
            None,
        )
        if match is None:
            clusters.append({"prices": [price], "price": price, "touches": 1})
        else:
            match["prices"].append(price)
            match["touches"] = len(match["prices"])
            match["price"] = sum(match["prices"]) / match["touches"]
    return [
        {"price": round(item["price"], 10), "touches": item["touches"]}
        for item in clusters if item["touches"] >= 2
    ]


def _liquidity_zones(candles, swing_window=3, cluster_tolerance_pct=0.0015):
    """Approximate external liquidity pools from confirmed, repeated swing highs/lows."""
    window = int(swing_window)
    if not 2 <= window <= 10:
        raise ValueError("Liquidity swing window must be between 2 and 10.")
    if not 0.0001 <= float(cluster_tolerance_pct) <= 0.02:
        raise ValueError("Liquidity clustering tolerance is outside safe bounds.")
    highs, lows = [], []
    for index in range(window, len(candles) - window):
        current = candles[index]
        surrounding = candles[index - window:index] + candles[index + 1:index + window + 1]
        if current["high"] >= max(row["high"] for row in surrounding):
            highs.append(current["high"])
        if current["low"] <= min(row["low"] for row in surrounding):
            lows.append(current["low"])
    return {
        "buy_side": _cluster_levels(highs, cluster_tolerance_pct),
        "sell_side": _cluster_levels(lows, cluster_tolerance_pct),
    }


def _atr(candles, period=14):
    if len(candles) < period + 1:
        return None
    true_ranges = []
    for index in range(len(candles) - period, len(candles)):
        row, prior = candles[index], candles[index - 1]
        true_ranges.append(max(
            row["high"] - row["low"],
            abs(row["high"] - prior["close"]),
            abs(row["low"] - prior["close"]),
        ))
    return sum(true_ranges) / len(true_ranges)


class VolumeLiquidityStrategy:
    """Completed-candle entries based on volume-at-price and swing-liquidity sweeps.

    Volume profile distributes each candle's reported volume evenly across its
    high-low range. Liquidity levels are inferred from repeated swing highs/lows;
    they are approximations, not a view of all resting orders across venues.
    """

    def __init__(self, lookback=100, bins=32, value_area_fraction=0.70,
                 swing_window=3, cluster_tolerance_pct=0.0015,
                 volume_multiple=1.20, zone_tolerance_pct=0.003,
                 max_spread_bps=25.0):
        self.lookback = int(lookback)
        self.bins = int(bins)
        self.value_area_fraction = float(value_area_fraction)
        self.swing_window = int(swing_window)
        self.cluster_tolerance_pct = float(cluster_tolerance_pct)
        self.volume_multiple = float(volume_multiple)
        self.zone_tolerance_pct = float(zone_tolerance_pct)
        self.max_spread_bps = float(max_spread_bps)

    def evaluate(self, candles, spread_bps=None, allow_short=False):
        if not isinstance(candles, list) or len(candles) < max(50, self.lookback // 2):
            return {
                "ready": False, "action": "hold", "score": 0.0,
                "reason": "Warming up: completed candle history required",
                "indicators": {},
            }
        rows = _validate(candles)
        current = rows[-1]
        history = rows[:-1][-self.lookback:]
        profile = _volume_profile(history, self.bins, self.value_area_fraction)
        liquidity = _liquidity_zones(
            history, self.swing_window, self.cluster_tolerance_pct
        )
        atr = _atr(rows)
        recent = history[-20:]
        average_volume = sum(row["volume"] for row in recent) / len(recent)
        volume_ratio = current["volume"] / average_volume if average_volume > 0 else 0.0
        volume_confirmed = volume_ratio >= self.volume_multiple
        spread_blocked = spread_bps is not None and spread_bps > self.max_spread_bps

        def near_any(levels, price):
            return any(
                abs(price - level) / level <= self.zone_tolerance_pct
                for level in levels if level > 0
            )

        # A sweep must pierce an already-confirmed pool and close back through it.
        swept_sell_side = [
            zone["price"] for zone in liquidity["sell_side"]
            if current["low"] < zone["price"] * (1 - 0.0002)
            and current["low"] >= zone["price"] * 0.994
            and current["close"] > zone["price"]
        ]
        swept_buy_side = [
            zone["price"] for zone in liquidity["buy_side"]
            if current["high"] > zone["price"] * (1 + 0.0002)
            and current["high"] <= zone["price"] * 1.006
            and current["close"] < zone["price"]
        ]

        long_profile = (
            current["low"] <= profile["val"] * (1 + self.zone_tolerance_pct)
            or near_any(profile["lvn"], current["close"])
            or (profile["val"] <= current["close"] <= profile["poc"])
        )
        short_profile = (
            current["high"] >= profile["vah"] * (1 - self.zone_tolerance_pct)
            or near_any(profile["lvn"], current["close"])
            or (profile["poc"] <= current["close"] <= profile["vah"])
        )

        long_setup = bool(
            swept_sell_side and current["close"] > current["open"]
            and long_profile and volume_confirmed and not spread_blocked
        )
        short_setup = bool(
            swept_buy_side and current["close"] < current["open"]
            and short_profile and volume_confirmed and not spread_blocked
        )

        # "sell" is also an exit signal for an existing crypto Spot long;
        # allow_short controls whether a new short entry may be opened.
        action = "buy" if long_setup else "sell" if short_setup else "hold"
        entry_allowed = action == "buy" or (action == "sell" and allow_short)
        score = 0.0
        if long_setup or short_setup:
            score = min(1.0, 0.70 + min(0.20, max(0.0, volume_ratio - self.volume_multiple) * 0.10))
        reason = (
            "Sell-side liquidity sweep reclaimed near value-area support with volume confirmation"
            if action == "buy" else
            "Buy-side liquidity sweep rejected near value-area resistance with volume confirmation"
            if action == "sell" else
            "Crypto Spot mode: short setup observed but short entries are disabled"
            if short_setup and not allow_short else
            "No complete volume-profile and liquidity-sweep confluence"
        )
        return {
            "ready": True,
            "action": action,
            "entry_allowed": entry_allowed,
            "score": round(score, 4),
            "reason": reason,
            "indicators": {
                "poc": profile["poc"], "vah": profile["vah"], "val": profile["val"],
                "hvn": profile["hvn"], "lvn": profile["lvn"],
                "liquidity_buy_side": liquidity["buy_side"],
                "liquidity_sell_side": liquidity["sell_side"],
                "swept_buy_side": swept_buy_side,
                "swept_sell_side": swept_sell_side,
                "volume_ratio": round(volume_ratio, 4),
                "volume_confirmed": volume_confirmed,
                "atr14": atr,
                "spread_bps": spread_bps,
                "current_candle_timestamp": current["timestamp"],
                "profile_lookback": len(history),
            },
            "rationale": [
                "Volume profile uses a 70% value area and identifies POC, VAH, VAL, HVNs and LVNs.",
                "Liquidity zones are inferred from repeated confirmed swing highs and lows.",
                "Entry requires a liquidity sweep, reclaim/rejection, value-area confluence and above-average volume.",
                "Only completed candles may be supplied; no future candles are inspected.",
            ],
        }
