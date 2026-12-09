from datetime import UTC, datetime, timedelta

from app.backtest import run_backtest
from app.strategies.ema59_200_rsi_volume import Ema59_200RsiVolumeStrategy


def make_candles(direction="bull", count=360, spike_volume=True):
    rows = []
    price = 100.0
    initial_pattern = (
        [-0.15, -0.15, -0.15, 0.1, 0.1]
        if direction == "bull"
        else [0.15, 0.15, 0.15, -0.1, -0.1]
    )
    reversal_pattern = (
        [0.15, 0.15, 0.15, -0.1, -0.1]
        if direction == "bull"
        else [-0.15, -0.15, -0.15, 0.1, 0.1]
    )
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for index in range(count):
        if index:
            if index < 260:
                pattern = initial_pattern
                pattern_index = index - 1
            else:
                pattern = reversal_pattern
                pattern_index = index - 260
            price += pattern[pattern_index % len(pattern)]
        open_price = rows[-1]["close"] if rows else price
        close = price
        volume = 150.0 if spike_volume and index == 359 else 100.0
        rows.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "open": open_price,
            "high": max(open_price, close) + 0.05,
            "low": min(open_price, close) - 0.05,
            "close": close,
            "volume": volume,
        })
    return rows


def test_bullish_ema_crossover_requires_rsi_and_volume_confirmation():
    rows = make_candles()
    result = Ema59_200RsiVolumeStrategy().evaluate(rows)
    indicators = result["indicators"]

    assert result["ready"] is True
    assert result["action"] == "buy"
    assert result["entry_allowed"] is True
    assert indicators["crossed_up"] is True
    assert 52 <= indicators["rsi14"] <= 70
    assert indicators["relative_volume"] == 1.5


def test_bearish_crossover_is_a_sell_signal_but_spot_short_is_disabled_by_default():
    rows = make_candles(direction="bear")
    strategy = Ema59_200RsiVolumeStrategy()

    blocked = strategy.evaluate(rows)
    assert blocked["action"] == "sell"
    assert blocked["entry_allowed"] is False
    assert 30 <= blocked["indicators"]["rsi14"] <= 48

    enabled = Ema59_200RsiVolumeStrategy().evaluate(rows, allow_short=True)
    assert enabled["action"] == "sell"
    assert enabled["entry_allowed"] is True


def test_volume_must_be_above_the_previous_twenty_candle_average():
    rows = make_candles(spike_volume=False)
    result = Ema59_200RsiVolumeStrategy().evaluate(rows)

    assert result["ready"] is True
    assert result["action"] == "hold"
    assert result["indicators"]["crossed_up"] is True
    assert result["indicators"]["relative_volume"] == 1.0


def test_rsi_band_is_a_required_crossover_filter():
    rows = make_candles()
    strategy = Ema59_200RsiVolumeStrategy(long_rsi_min=68.0, long_rsi_max=70.0)
    result = strategy.evaluate(rows)

    assert result["indicators"]["crossed_up"] is True
    assert result["action"] == "hold"


def test_incremental_evaluation_matches_a_fresh_full_history_evaluation():
    rows = make_candles()
    incremental = Ema59_200RsiVolumeStrategy()
    incremental.evaluate(rows[:356])
    incremental_result = incremental.evaluate(rows)
    full_result = Ema59_200RsiVolumeStrategy().evaluate(rows)

    assert incremental_result["action"] == full_result["action"]
    assert incremental_result["indicators"] == full_result["indicators"]


def test_strategy_warms_up_until_ema200_has_a_previous_completed_value():
    result = Ema59_200RsiVolumeStrategy().evaluate(make_candles(count=200))

    assert result["ready"] is False
    assert result["action"] == "hold"
    assert result["entry_allowed"] is False


def test_backtest_can_run_the_new_strategy_without_changing_the_default():
    rows = make_candles(count=361)
    ema_result = run_backtest(rows, strategy_name="ema59_200_rsi_volume")
    default_result = run_backtest(rows)

    assert ema_result["paper_only"] is True
    assert ema_result["strategy"] == "ema59_200_rsi_volume"
    assert ema_result["trade_count"] >= 1
    assert default_result["strategy"] == "three_swing_structure_breakout"
