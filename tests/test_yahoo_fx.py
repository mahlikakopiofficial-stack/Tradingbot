import pytest

from app.market.yahoo_fx import YahooFXPublic


def test_public_fx_symbol_mapping():
    assert YahooFXPublic.ticker("EURUSD") == "EURUSD=X"
    assert YahooFXPublic.ticker("USDJPY") == "USDJPY=X"
    with pytest.raises(ValueError, match="Unsupported public FX symbol"):
        YahooFXPublic.ticker("EURGBP")


def test_four_hour_aggregation_requires_four_hourly_bars():
    hourly = []
    for hour in range(5):
        hourly.append({
            "timestamp": f"2026-12-01T{hour:02d}:00:00+00:00",
            "open": 1.0 + hour * 0.001,
            "high": 1.01 + hour * 0.001,
            "low": 0.99 + hour * 0.001,
            "close": 1.005 + hour * 0.001,
            "volume": 10.0,
        })
    bars = YahooFXPublic._aggregate_four_hour(hourly)
    assert len(bars) == 1
    assert bars[0]["timestamp"] == "2026-12-01T00:00:00+00:00"
    assert bars[0]["open"] == 1.0
    assert bars[0]["high"] == 1.013
    assert bars[0]["low"] == 0.99
    assert bars[0]["close"] == pytest.approx(1.008)
    assert bars[0]["volume"] == 40.0


@pytest.mark.asyncio
async def test_fx_candles_exclude_forming_bar(monkeypatch):
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    stamps = [int((now - timedelta(minutes=50 - i)).timestamp()) for i in range(51)]
    quote = {
        "open": [1.1] * 51, "high": [1.11] * 51,
        "low": [1.09] * 51, "close": [1.105] * 51,
        "volume": [100] * 51,
    }
    async def fake_chart(self, symbol, interval, limit):
        return {"timestamp": stamps, "indicators": {"quote": [quote]}}, limit
    monkeypatch.setattr(YahooFXPublic, "_chart", fake_chart)
    bars = await YahooFXPublic().candles("EURUSD", "1", 40)
    assert len(bars) == 40
    assert all(
        datetime.fromisoformat(row["timestamp"]) + timedelta(minutes=1) <= now
        for row in bars
    )
