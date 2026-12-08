from datetime import UTC, datetime, timedelta

import pytest

from app.walkforward import walk_forward


def sample_candles(count=420):
    start = datetime(2025, 1, 1, tzinfo=UTC)
    rows = []
    price = 100.0
    for index in range(count):
        price += 0.05
        rows.append({
            "timestamp": (start + timedelta(minutes=15 * index)).isoformat(),
            "open": price - 0.02,
            "high": price + 0.1,
            "low": price - 0.1,
            "close": price,
            "volume": 100 + index,
        })
    return rows


def test_walk_forward_produces_sequential_out_of_sample_windows():
    result = walk_forward(
        sample_candles(), train_bars=200, test_bars=100, step_bars=100
    )
    assert result["paper_only"] is True
    assert result["window_count"] == 2
    assert all(item["out_of_sample"] for item in result["windows"])
    assert result["windows"][0]["test_end"] < result["windows"][1]["test_start"]


def test_walk_forward_rejects_insufficient_history():
    with pytest.raises(ValueError, match="Not enough candles"):
        walk_forward(sample_candles(120), train_bars=100, test_bars=100)
