from app.strategies.volume_liquidity import (
    VolumeLiquidityStrategy,
    _liquidity_zones,
    _volume_profile,
)


def sample_candles(count=100):
    rows = []
    for index in range(count):
        # Repeated range structure creates confirmed local highs and lows.
        if index % 8 == 4:
            high, low = 105.0, 95.0
        else:
            high = 101.0 + (index % 3) * 0.1
            low = 99.0 - (index % 3) * 0.1
        close = (high + low) / 2
        rows.append({
            "timestamp": f"2026-01-{1 + index // 24:02d}T{index % 24:02d}:00:00Z",
            "open": close - 0.05,
            "high": high,
            "low": low,
            "close": close,
            "volume": 100 + index,
        })
    return rows


def test_volume_profile_reports_poc_value_area_and_volume_nodes():
    candles = sample_candles()
    profile = _volume_profile(candles[:-1], bins=24, value_area_fraction=0.70)
    assert profile["val"] <= profile["poc"] <= profile["vah"]
    assert abs(profile["total_volume"] - sum(row["volume"] for row in candles[:-1])) < 1e-8
    assert len(profile["bins"]) == 24
    assert isinstance(profile["hvn"], list)
    assert isinstance(profile["lvn"], list)


def test_liquidity_zones_cluster_repeated_confirmed_swing_levels():
    candles = sample_candles()
    zones = _liquidity_zones(candles, swing_window=2, cluster_tolerance_pct=0.002)
    assert zones["buy_side"]
    assert zones["sell_side"]
    assert any(zone["touches"] >= 2 for zone in zones["buy_side"])
    assert any(zone["touches"] >= 2 for zone in zones["sell_side"])


def test_strategy_uses_latest_completed_candle_and_returns_context():
    candles = sample_candles()
    result = VolumeLiquidityStrategy(lookback=80).evaluate(candles, allow_short=False)
    assert result["ready"] is True
    assert result["action"] in ("buy", "sell", "hold")
    assert result["indicators"]["current_candle_timestamp"] == candles[-1]["timestamp"]
    assert "poc" in result["indicators"]
    assert "vah" in result["indicators"]
    assert "val" in result["indicators"]
    assert "liquidity_buy_side" in result["indicators"]
    assert "liquidity_sell_side" in result["indicators"]


def test_strategy_requires_completed_candle_warmup():
    result = VolumeLiquidityStrategy().evaluate(sample_candles(30))
    assert result["ready"] is False
    assert result["action"] == "hold"


def test_short_entry_is_disabled_unless_explicitly_enabled():
    candles = sample_candles()
    # The strategy's default is safe for the Bybit Spot paper model.
    result = VolumeLiquidityStrategy(lookback=80).evaluate(candles)
    assert result["entry_allowed"] in (True, False)
    assert result["action"] != "sell" or result["entry_allowed"] is False
