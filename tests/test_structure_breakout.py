from app.strategies.structure_breakout import (
    StructureBreakoutStrategy,
    _confirmed_pivots,
)


def make_rows(count=240):
    rows = []
    price = 100.0
    for i in range(count):
        rows.append({
            "timestamp": f"2026-01-{1 + i // 24:02d}T{i % 24:02d}:00:00Z",
            "open": price, "high": price + 0.5, "low": price - 0.5,
            "close": price, "volume": 100.0,
        })
    return rows


def test_strategy_requires_warmup_before_signals():
    result = StructureBreakoutStrategy().evaluate(make_rows(219))
    assert result["ready"] is False
    assert result["action"] == "hold"
    assert result["entry_allowed"] is False


def test_flat_market_does_not_create_confirmed_swing_sequence():
    result = StructureBreakoutStrategy().evaluate(make_rows(240))
    assert result["ready"] is True
    assert result["action"] == "hold"
    assert result["entry_allowed"] is False


def test_pivot_is_only_confirmed_after_right_side_bars_exist():
    rows = make_rows(9)
    highs = [1, 2, 5, 2, 1, 2, 3, 2, 1]
    for row, high in zip(rows, highs):
        row["high"] = high
        row["open"] = min(row["open"], high - 0.1)
        row["close"] = min(row["close"], high - 0.1)
        row["low"] = min(row["low"], row["open"] - 0.1)
    pivots, _ = _confirmed_pivots(rows, left=2, right=2)
    assert (2, 5) in pivots
    assert all(index <= len(rows) - 3 for index, _ in pivots)
