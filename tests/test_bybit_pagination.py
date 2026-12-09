from datetime import UTC, datetime, timedelta

import pytest

from app.market import bybit


class FakeResponse:
    def __init__(self, rows):
        self.rows = rows

    def raise_for_status(self):
        return None

    def json(self):
        return {"retCode": 0, "result": {"list": self.rows}}


class FakeClient:
    def __init__(self, pages):
        self.pages = pages
        self.calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def get(self, *_args, **_kwargs):
        page = self.pages[self.calls]
        self.calls += 1
        return FakeResponse(page)


@pytest.mark.asyncio
async def test_candles_range_paginates_deduplicates_and_sorts(monkeypatch):
    base = datetime(2024, 1, 1, tzinfo=UTC)
    rows = []
    for index in range(41):
        stamp = int((base + timedelta(minutes=15 * index)).timestamp() * 1000)
        rows.append([str(stamp), "100", "102", "99", "101", "10", "1000"])

    # Bybit returns newest-first. The second page deliberately repeats the
    # oldest row from page one to verify timestamp-keyed deduplication.
    page_one = list(reversed(rows[1:]))
    page_two = [rows[1], rows[0]]
    fake_client = FakeClient([page_one, page_two])
    monkeypatch.setattr(bybit.httpx, "AsyncClient", lambda **_kwargs: fake_client)

    result = await bybit.BybitPublic().candles_range(
        "BTCUSDT",
        interval="15",
        start=base,
        end=base + timedelta(minutes=15 * 40),
    )

    assert len(result) == 41
    assert fake_client.calls == 2
    assert result[0]["timestamp"] == base.isoformat()
    assert result[-1]["timestamp"] == (base + timedelta(minutes=15 * 40)).isoformat()
