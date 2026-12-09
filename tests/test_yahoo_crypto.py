from datetime import UTC, datetime, timedelta

import pytest

from app.market import yahoo_crypto


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        return None

    def json(self):
        return self.body


class FakeClient:
    def __init__(self, body):
        self.body = body
        self.url = None
        self.params = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def get(self, url, params):
        self.url = url
        self.params = params
        return FakeResponse(self.body)


@pytest.mark.asyncio
async def test_yahoo_crypto_range_maps_symbol_and_returns_completed_ohlcv(monkeypatch):
    base = datetime(2024, 1, 1, tzinfo=UTC)
    timestamps = [
        int((base + timedelta(minutes=15 * index)).timestamp())
        for index in range(41)
    ]
    body = {
        "chart": {
            "error": None,
            "result": [{
                "timestamp": timestamps,
                "indicators": {
                    "quote": [{
                        "open": [100.0] * 41,
                        "high": [102.0] * 41,
                        "low": [99.0] * 41,
                        "close": [101.0] * 41,
                        "volume": [10.0] * 41,
                    }]
                },
            }],
        }
    }
    fake = FakeClient(body)
    monkeypatch.setattr(yahoo_crypto.httpx, "AsyncClient", lambda **_kwargs: fake)

    result = await yahoo_crypto.YahooCryptoPublic().candles_range(
        "BTCUSDT",
        interval="15",
        start=base,
        end=base + timedelta(minutes=15 * 40),
    )

    assert fake.url.endswith("/BTC-USD")
    assert fake.params["interval"] == "15m"
    assert len(result) == 41
    assert result[0]["timestamp"] == base.isoformat()
    assert result[-1]["timestamp"] == (base + timedelta(minutes=15 * 40)).isoformat()


@pytest.mark.asyncio
async def test_yahoo_crypto_rejects_unknown_symbol():
    with pytest.raises(ValueError, match="Unsupported Yahoo crypto symbol"):
        await yahoo_crypto.YahooCryptoPublic().candles_range(
            "DOGEUSDT",
            interval="15",
            start=datetime(2024, 1, 1, tzinfo=UTC),
            end=datetime(2024, 1, 2, tzinfo=UTC),
        )


@pytest.mark.asyncio
async def test_yahoo_crypto_does_not_mislabel_hourly_data_as_four_hour():
    with pytest.raises(ValueError, match="Unsupported Yahoo crypto interval"):
        await yahoo_crypto.YahooCryptoPublic().candles_range(
            "BTCUSDT",
            interval="240",
            start=datetime(2024, 1, 1, tzinfo=UTC),
            end=datetime(2024, 1, 2, tzinfo=UTC),
        )
