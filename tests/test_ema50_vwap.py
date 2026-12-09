from datetime import UTC, datetime, timedelta

from app.strategies.ema50_vwap import Ema50VwapStrategy


def candles(count=100, trend=0.1):
    rows = []
    price = 100.0
    start = datetime(2026, 12, 1, tzinfo=UTC)
    for index in range(count):
        close = price + trend
        rows.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "open": price,
            "high": max(price, close) + 0.1,
            "low": min(price, close) - 0.1,
            "close": close,
            "volume": 100.0,
        })
        price = close
    return rows


def test_ema50_vwap_strategy_warms_up_and_reports_indicators():
    result = Ema50VwapStrategy().evaluate(candles())
    assert result["ready"] is True
    assert result["indicators"]["ema50_close"] > 0
    assert result["indicators"]["vwap_utc_session"] > 0


def test_ema50_vwap_strategy_requires_52_bars():
    result = Ema50VwapStrategy().evaluate(candles(51))
    assert result["ready"] is False
    assert result["action"] == "hold"
