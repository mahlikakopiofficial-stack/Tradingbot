from datetime import UTC, datetime, timedelta
from pathlib import Path
from runpy import run_path

import pytest

_runner = run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "backtest_30d.py"))
_range = _runner["_range"]
_validate_window = _runner["_validate_window"]


def make_candles(start, count, step_seconds=300):
    return [
        {"timestamp": (start + timedelta(seconds=i * step_seconds)).isoformat()}
        for i in range(count)
    ]


def test_validate_window_accepts_complete_chronological_history():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    candles = make_candles(start, 4)
    timestamps, gaps = _validate_window(
        "BTCUSDT", candles, start, start + timedelta(minutes=15), 4
    )
    assert len(timestamps) == 4
    assert gaps == []


def test_validate_window_rejects_empty_history_without_index_error():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    with pytest.raises(RuntimeError, match="returned no candles"):
        _validate_window("BTCUSDT", [], start, start, 1)


def test_validate_window_rejects_missing_bars():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    candles = make_candles(start, 3)
    with pytest.raises(RuntimeError, match="incomplete backtest"):
        _validate_window(
            "BTCUSDT", candles, start, start + timedelta(minutes=15), 4
        )


def test_validate_window_rejects_duplicate_or_out_of_order_timestamps():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    candles = make_candles(start, 4)
    candles[2]["timestamp"] = candles[1]["timestamp"]
    with pytest.raises(RuntimeError, match="duplicated or out of order"):
        _validate_window(
            "BTCUSDT", candles, start, start + timedelta(minutes=15), 4
        )


def test_validate_window_rejects_naive_timestamps():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    candles = make_candles(start, 4)
    candles[0]["timestamp"] = "2026-01-01T00:00:00"
    with pytest.raises(RuntimeError, match="not timezone-aware"):
        _validate_window(
            "BTCUSDT", candles, start, start + timedelta(minutes=15), 4
        )


def test_range_rejects_beyond_provider_5m_history_window():
    with pytest.raises(ValueError, match="between 1 and 60"):
        _range(61)
