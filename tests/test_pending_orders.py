from datetime import UTC, datetime, timedelta

from app.config import get_settings
from app.models import MarketSnapshot, PaperOrderRequest
import pytest

from app.paper import PaperBroker


def snapshot(bid=99.9, ask=100.1, depth=False, bid_depth=None, ask_depth=None):
    return MarketSnapshot(
        symbol="BTCUSDT", asset_class="crypto", bid=bid, ask=ask,
        last=(bid + ask) / 2, timestamp=datetime.now(UTC),
        source="test", depth_available=depth,
        bid_depth=bid_depth, ask_depth=ask_depth,
    )


def limit_request():
    return PaperOrderRequest(
        symbol="BTCUSDT", asset_class="crypto", side="buy",
        quantity=1.0, order_type="limit", limit_price=99.0, mode="paper"
    )


def test_resting_limit_persists_and_can_be_cancelled(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "pending.sqlite"))
    broker = PaperBroker()
    order = broker.submit(limit_request(), snapshot(), reason="test")
    assert order["status"] == "open"
    restored = PaperBroker()
    assert restored.pending_orders[0]["id"] == order["id"]
    cancelled = restored.cancel_order(order["id"])
    assert cancelled["status"] == "cancelled"
    assert restored.pending_orders == []


def test_resting_limit_partial_fill_is_capped_by_displayed_depth(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "partial.sqlite"))
    monkeypatch.setattr(settings, "paper_fill_participation_rate", 0.10)
    broker = PaperBroker()
    order = broker.submit(limit_request(), snapshot(), reason="test")
    crossed = snapshot(bid=98.8, ask=98.9, depth=True, bid_depth=50, ask_depth=10)
    results = broker.process_pending(crossed)
    assert results[0]["status"] == "partially_filled"
    assert 0 < results[0]["filled_quantity"] < 1.0
    assert broker.positions["crypto:BTCUSDT"]["quantity"] == results[0]["filled_quantity"]
    assert results[0]["fills"][0]["price"] == crossed.ask
    expected_maker_fee = results[0]["filled_quantity"] * crossed.ask * settings.maker_fee_bps / 10000
    assert results[0]["fills"][0]["fee"] == pytest.approx(expected_maker_fee)
    assert broker.pending_orders[0]["id"] == order["id"]


def test_resting_limit_does_not_fill_without_book_depth(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "no-depth.sqlite"))
    broker = PaperBroker()
    order = broker.submit(limit_request(), snapshot())
    broker.process_pending(snapshot(bid=98.8, ask=98.9))
    assert broker.pending_orders[0]["id"] == order["id"]
    assert broker.pending_orders[0]["status"] == "open"


def test_resting_limit_expires(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "expiry.sqlite"))
    broker = PaperBroker()
    broker.submit(limit_request(), snapshot())
    broker.pending_orders[0]["expires_at"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    result = broker.process_pending(snapshot())
    assert result[0]["status"] == "expired"
    assert broker.pending_orders == []
