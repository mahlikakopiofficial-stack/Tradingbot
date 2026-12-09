import pytest

from app.backtest import run_backtest


def sample_candles(count=80):
    candles = []
    price = 100.0
    for index in range(count):
        drift = 0.16 if index % 7 not in (3, 4) else -0.11
        open_price = price
        close = open_price + drift
        high = max(open_price, close) + 0.35
        low = min(open_price, close) - 0.35
        candles.append(
            {
                "timestamp": f"2026-01-{1 + index // 24:02d}T{index % 24:02d}:00:00Z",
                "open": open_price,
                "high": high,
                "low": low,
                "close": close,
                "volume": 100 + index,
            }
        )
        price = close
    return candles


def test_backtest_returns_metrics_and_is_paper_only():
    result = run_backtest(sample_candles())
    assert result["paper_only"] is True
    assert result["bars"] == 80
    assert result["initial_equity"] == 1000.0
    assert result["final_equity"] > 0
    assert result["max_drawdown_pct"] >= 0
    assert result["fees_included"] is True
    assert result["slippage_included"] is True


def test_backtest_rejects_non_chronological_data():
    candles = sample_candles()
    candles[5]["timestamp"] = candles[4]["timestamp"]
    with pytest.raises(ValueError, match="chronological"):
        run_backtest(candles)


def test_backtest_rejects_bad_ohlc():
    candles = sample_candles()
    candles[10]["high"] = candles[10]["low"] - 1
    with pytest.raises(ValueError, match="invalid high"):
        run_backtest(candles)



def test_backtest_records_execution_cost_assumptions():
    result = run_backtest(sample_candles(), spread_bps=12.0, fee_bps=6.0, slippage_bps=3.0)
    assert result["spread_assumption_bps"] == 12.0
    assert result["fee_assumption_bps_per_side"] == 6.0
    assert result["slippage_assumption_bps_per_side"] == 3.0


def test_backtest_rejects_negative_spread_assumption():
    with pytest.raises(ValueError, match="Fees/slippage"):
        run_backtest(sample_candles(), spread_bps=-1.0)
