from datetime import UTC, datetime, timedelta

from app.backtest import run_daily_ema_backtest
from app.strategies.daily_range_ema200 import DailyRangeEMA200Strategy


def candles_with_cross(count=230):
    start = datetime(2026, 12, 10, tzinfo=UTC)
    rows = []
    for index in range(count):
        close = 100.0 if index < 200 else 101.0
        if index == 201:
            close = 99.0
        if index >= 202:
            close = 98.0
        rows.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "open": close, "high": close + 0.2, "low": close - 0.2,
            "close": close, "volume": 100.0 + index,
        })
    return rows


def test_daily_range_ema200_generates_long_cross_and_exit_only():
    strategy = DailyRangeEMA200Strategy()
    rows = candles_with_cross()
    buy = strategy.evaluate(rows[:201])
    assert buy["action"] == "buy"
    assert buy["entry_allowed"] is True
    assert buy["timeframe"] == "5"
    assert buy["indicators"]["ema200"] > 100
    assert buy["indicators"]["poc"] > 0
    assert buy["indicators"]["vah"] >= buy["indicators"]["val"]

    bearish = strategy.evaluate(rows[:202])
    assert bearish["action"] == "sell"
    assert bearish["entry_allowed"] is False
    assert bearish["indicators"]["downtrend"] is True


def test_daily_range_ema200_requires_201_completed_candles():
    result = DailyRangeEMA200Strategy().evaluate(candles_with_cross(200))
    assert result["ready"] is False
    assert result["action"] == "hold"


def test_daily_ema200_backtest_is_long_only_and_costed():
    result = run_daily_ema_backtest(candles_with_cross())
    assert result["paper_only"] is True
    assert result["strategy"] == "daily_range_volume_profile_ema200_long"
    assert result["direction"] == "long_only"
    assert result["fees_included"] is True
    assert result["slippage_included"] is True
    assert all(trade["side"] == "long" for trade in result["trades"])


def test_missing_volume_marks_profile_unavailable_without_breaking_ema_signal():
    rows = candles_with_cross(201)
    for row in rows:
        row["volume"] = 0.0
    result = DailyRangeEMA200Strategy().evaluate(rows)
    assert result["action"] == "buy"
    assert result["indicators"]["poc"] is None
    assert result["indicators"]["daily_profile"]["bins"] == []
