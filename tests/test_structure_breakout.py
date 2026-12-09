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


def test_three_confirmed_higher_highs_and_lows_breakout_generates_long_signal():
    rows = []
    for index in range(240):
        price = 100.0 + index * 0.01
        rows.append({
            "timestamp": f"2026-01-{1 + index // 24:02d}T{index % 24:02d}:00:00Z",
            "open": price, "high": price + 0.2, "low": price - 0.2,
            "close": price, "volume": 100.0,
        })

    for index, increment in ((215, 1.0), (221, 2.0), (227, 3.0)):
        price = 100.0 + index * 0.01
        rows[index]["high"] = price + increment
    for index, decrement in ((218, 1.0), (224, 0.5), (230, 0.1)):
        price = 100.0 + index * 0.01
        rows[index]["low"] = price - decrement
        for neighbor in (index - 2, index - 1, index + 1, index + 2):
            neighbor_price = 100.0 + neighbor * 0.01
            rows[neighbor]["low"] = max(rows[neighbor]["low"], neighbor_price - 0.05)

    for index in [221, 227, *range(231, 239)]:
        price = 100.0 + index * 0.01
        rows[index]["low"] = price - 0.05

    rows[-1]["open"] = 105.8
    rows[-1]["close"] = 106.0
    rows[-1]["high"] = 106.2
    rows[-1]["low"] = 105.7
    rows[-1]["volume"] = 200.0

    strategy = StructureBreakoutStrategy()
    for end in range(220, len(rows) + 1):
        result = strategy.evaluate(rows[:end])

    assert result["action"] == "buy"
    assert result["entry_allowed"] is True
    assert result["indicators"]["bullish_structure"] is True


def test_invalid_ohlcv_is_rejected():
    rows = make_rows(240)
    rows[-1]["high"] = rows[-1]["low"] - 1
    try:
        StructureBreakoutStrategy().evaluate(rows)
    except ValueError as exc:
        assert "invalid OHLCV" in str(exc)
    else:
        raise AssertionError("Invalid OHLCV must be rejected.")
