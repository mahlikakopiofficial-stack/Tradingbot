from datetime import UTC, datetime, timedelta

from app.strategies.ema_vwap_profile import EmaVwapProfileStrategy


def rising_candles(count=120):
    rows = []
    price = 100.0
    start = datetime(2026, 12, 1, tzinfo=UTC)
    for index in range(count):
        open_price = price
        close = price + 0.03
        rows.append({
            "timestamp": (start + timedelta(minutes=15 * index)).isoformat(),
            "open": open_price,
            "high": close + 0.08,
            "low": open_price - 0.04,
            "close": close,
            "volume": 100.0 + index,
        })
        price = close
    return rows


def test_ema_vwap_profile_outputs_all_requested_indicators():
    result = EmaVwapProfileStrategy().evaluate(rising_candles())
    assert result["ready"] is True
    indicators = result["indicators"]
    assert indicators["ema20_close"] > 0
    assert indicators["ema20_hlc3"] > 0
    assert indicators["ema20_open"] > 0
    assert indicators["vwap_utc_session"] > 0
    assert indicators["poc"] > 0
    assert indicators["vah"] >= indicators["val"]


def test_ema_vwap_profile_requires_warmup_history():
    result = EmaVwapProfileStrategy().evaluate(rising_candles(60))
    assert result["ready"] is False
    assert result["action"] == "hold"
