from datetime import datetime, timezone

from app.config import get_settings
from app.models import MarketSnapshot, PaperOrderRequest
from app.paper import PaperBroker


def make_snapshot():
    return MarketSnapshot(
        symbol="BTCUSDT",
        asset_class="crypto",
        bid=99.9,
        ask=100.1,
        last=100.0,
        timestamp=datetime.now(timezone.utc),
        source="test",
    )


def test_paper_account_persists_and_can_close_during_lockout(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "paper.db"))
    broker = PaperBroker()
    request = PaperOrderRequest(
        symbol="BTCUSDT",
        asset_class="crypto",
        side="buy",
        quantity=0.1,
        mode="paper",
    )
    entry = broker.submit(request, make_snapshot())
    assert entry["status"] == "filled"
    assert broker.positions["BTCUSDT"]["quantity"] == 0.1

    restored = PaperBroker()
    assert restored.positions["BTCUSDT"]["quantity"] == 0.1
    assert restored.cash == broker.cash

    restored.risk.locked = True
    exit_order = restored.close_position(make_snapshot(), "test_exit")
    assert exit_order["reason"] == "test_exit"
    assert "BTCUSDT" not in restored.positions
