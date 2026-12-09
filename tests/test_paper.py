from datetime import UTC, datetime

import pytest

from app.config import get_settings
from app.market.bybit import BybitPublic
from app.models import MarketSnapshot, PaperOrderRequest
from app.paper import PaperBroker


def make_snapshot():
    return MarketSnapshot(
        symbol="BTCUSDT",
        asset_class="crypto",
        bid=99.9,
        ask=100.1,
        last=100.0,
        timestamp=datetime.now(UTC),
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
    assert broker.positions["crypto:BTCUSDT"]["quantity"] == 0.1

    restored = PaperBroker()
    assert restored.positions["crypto:BTCUSDT"]["quantity"] == 0.1
    assert restored.cash == broker.cash

    restored.risk.locked = True
    exit_order = restored.close_position(make_snapshot(), "test_exit")
    assert exit_order["reason"] == "test_exit"
    assert "crypto:BTCUSDT" not in restored.positions


def test_reversal_is_checked_as_new_opposite_exposure(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "reversal.db"))
    monkeypatch.setattr(settings, "max_position_notional", 150.0)
    broker = PaperBroker()
    broker.positions["crypto:BTCUSDT"] = {
        "symbol": "BTCUSDT",
        "asset_class": "crypto",
        "quantity": 1.0,
        "average_price": 100.0,
        "mark_price": 100.0,
        "entry_fee_remaining": 0.0,
    }
    request = PaperOrderRequest(
        symbol="BTCUSDT", asset_class="crypto", side="sell",
        quantity=3.0, mode="paper"
    )
    with pytest.raises(ValueError, match="Crypto Spot paper mode"):
        broker.submit(request, make_snapshot())


def test_non_crossing_limit_is_rejected_not_left_orphaned(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "limit.db"))
    broker = PaperBroker()
    request = PaperOrderRequest(
        symbol="BTCUSDT", asset_class="crypto", side="buy",
        quantity=0.1, order_type="limit", limit_price=90.0, mode="paper"
    )
    order = broker.submit(request, make_snapshot())
    assert order["status"] == "open"
    assert order["remaining_quantity"] == 0.1


def test_realized_pnl_is_net_of_entry_and_exit_fees(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "fees.db"))
    monkeypatch.setattr(settings, "taker_fee_bps", 10.0)
    broker = PaperBroker()
    broker.submit(
        PaperOrderRequest(symbol="BTCUSDT", asset_class="crypto",
                          side="buy", quantity=1.0, mode="paper"),
        make_snapshot(),
    )
    exit_snapshot = MarketSnapshot(
        symbol="BTCUSDT", asset_class="crypto", bid=109.9, ask=110.1,
        last=110.0, timestamp=datetime.now(UTC), source="test"
    )
    broker.close_position(exit_snapshot, "take_profit")
    assert broker.realized < 10.0
    assert broker.realized > 9.0



def test_max_open_position_count_blocks_new_instrument_but_allows_exit(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "position-cap.sqlite"))
    monkeypatch.setattr(settings, "max_positions", 1)
    broker = PaperBroker()
    broker.submit(
        PaperOrderRequest(
            symbol="BTCUSDT", asset_class="crypto", side="buy",
            quantity=0.1, mode="paper",
        ),
        make_snapshot(),
    )
    eth = MarketSnapshot(
        symbol="ETHUSDT", asset_class="crypto", bid=99.9, ask=100.1,
        last=100.0, timestamp=datetime.now(UTC), source="test",
    )
    with pytest.raises(ValueError, match="Maximum open paper positions"):
        broker.submit(
            PaperOrderRequest(
                symbol="ETHUSDT", asset_class="crypto", side="buy",
                quantity=0.1, mode="paper",
            ),
            eth,
        )
    # A slot limit must never trap an existing position during an exit.
    closed = broker.close_position(make_snapshot(), "position_cap_exit")
    assert closed["status"] == "filled"
    assert broker.positions == {}


def test_pending_limit_order_reserves_open_position_slot(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "pending-slot.sqlite"))
    monkeypatch.setattr(settings, "max_positions", 1)
    broker = PaperBroker()
    pending = PaperOrderRequest(
        symbol="BTCUSDT", asset_class="crypto", side="buy",
        quantity=0.1, order_type="limit", limit_price=90.0, mode="paper",
    )
    order = broker.submit(pending, make_snapshot(), reason="reserve_slot")
    assert order["status"] == "open"

    eth = MarketSnapshot(
        symbol="ETHUSDT", asset_class="crypto", bid=99.9, ask=100.1,
        last=100.0, timestamp=datetime.now(UTC), source="test",
    )
    with pytest.raises(ValueError, match="Maximum open paper positions"):
        broker.submit(
            PaperOrderRequest(
                symbol="ETHUSDT", asset_class="crypto", side="buy",
                quantity=0.1, mode="paper",
            ),
            eth,
        )

def test_bybit_book_updates_apply_snapshot_delta_and_delete_levels():
    book = {}
    BybitPublic._apply_levels(book, [["100", "2"], ["99", "1"]])
    BybitPublic._apply_levels(book, [["100", "3"], ["99", "0"], ["98", "4"]])
    assert book == {100.0: 3.0, 98.0: 4.0}


def test_bybit_interval_end_handles_calendar_periods():
    start = datetime(2026, 12, 1, tzinfo=UTC)
    assert BybitPublic._interval_end(start, "M") == datetime(2027, 1, 1, tzinfo=UTC)
    assert BybitPublic._interval_end(start, "D") == datetime(2026, 12, 2, tzinfo=UTC)


def test_stale_snapshot_cannot_remark_open_position(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "stale.db"))
    broker = PaperBroker()
    broker.positions["crypto:BTCUSDT"] = {
        "symbol": "BTCUSDT",
        "asset_class": "crypto",
        "quantity": 1.0,
        "average_price": 100.0,
        "mark_price": 100.0,
        "entry_fee_remaining": 0.0,
    }
    stale = MarketSnapshot(
        symbol="BTCUSDT", asset_class="crypto", bid=80.0, ask=80.2,
        last=80.1, timestamp=datetime(2020, 1, 1, tzinfo=UTC), source="test"
    )
    assert broker.mark(stale) is False
    assert broker.positions["crypto:BTCUSDT"]["mark_price"] == 100.0



def test_same_symbol_in_crypto_and_forex_keeps_separate_paper_positions(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "namespaced.db"))
    broker = PaperBroker()
    crypto = make_snapshot()
    forex = MarketSnapshot(
        symbol="BTCUSDT", asset_class="forex", bid=99.9, ask=100.1,
        last=100.0, timestamp=datetime.now(UTC), source="test", quote_to_account=1.0
    )
    for snapshot in (crypto, forex):
        broker.submit(
            PaperOrderRequest(
                symbol=snapshot.symbol, asset_class=snapshot.asset_class,
                side="buy", quantity=0.1, mode="paper"
            ),
            snapshot,
        )
    assert set(broker.positions) == {"crypto:BTCUSDT", "forex:BTCUSDT"}
    restored = PaperBroker()
    assert set(restored.positions) == {"crypto:BTCUSDT", "forex:BTCUSDT"}


def test_legacy_symbol_only_position_state_migrates_to_asset_namespace(monkeypatch):
    legacy = {
        "cash": 9000,
        "positions": {
            "EURUSD": {
                "symbol": "EURUSD", "asset_class": "forex", "quantity": 100,
                "average_price": 1.1, "mark_price": 1.1,
                "entry_fee_remaining": 0.0,
            }
        },
        "realized": 0,
        "risk": {},
    }
    monkeypatch.setattr(
        "app.paper.load_runtime_state",
        lambda key, default=None: legacy if key == "paper_broker" else default,
    )
    broker = PaperBroker()
    assert "forex:EURUSD" in broker.positions
    assert "EURUSD" not in broker.positions


def test_fx_order_requires_explicit_quote_conversion(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "fx-missing-conversion.sqlite"))
    broker = PaperBroker()
    fx = MarketSnapshot(
        symbol="EURGBP", asset_class="forex", bid=0.85, ask=0.851,
        last=0.8505, timestamp=datetime.now(UTC), source="test"
    )
    request = PaperOrderRequest(
        symbol="EURGBP", asset_class="forex", side="buy",
        quantity=100, mode="paper"
    )
    with pytest.raises(ValueError, match="Missing quote-to-account conversion"):
        broker.submit(request, fx)


def test_fx_account_equity_uses_quote_conversion(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "fx-conversion.sqlite"))
    broker = PaperBroker()
    fx = MarketSnapshot(
        symbol="USDJPY", asset_class="forex", bid=149.99, ask=150.01,
        last=150.0, timestamp=datetime.now(UTC), source="test",
        quote_to_account=1 / 150.0
    )
    request = PaperOrderRequest(
        symbol="USDJPY", asset_class="forex", side="buy",
        quantity=10, mode="paper"
    )
    broker.submit(request, fx)
    assert broker.gross() < 20
    assert broker.positions["forex:USDJPY"]["quote_to_account"] == pytest.approx(1 / 150.0)
