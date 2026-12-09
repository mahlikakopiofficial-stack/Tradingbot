from datetime import UTC, datetime

from app.auto_trader import AutoTrader
from app.models import MarketSnapshot


class FakeBroker:
    def __init__(self):
        self.positions = {}
        self.pending_orders = []
        self.calls = []
    @staticmethod
    def position_key(asset_class, symbol):
        return f"{asset_class}:{symbol.upper()}"
    def equity(self):
        return 10000
    @staticmethod
    def _conversion(snapshot):
        return snapshot.quote_to_account or 1.0
    def submit(self, request, snapshot, reason=""):
        self.calls.append((request, reason))
        return {"status": "filled", "fill_price": snapshot.mid}
    def close_position(self, snapshot, reason):
        return {"status": "filled", "reason": reason}


def test_auto_trader_is_disabled_by_default(monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "auto_trade_enabled", False)
    monkeypatch.setattr("app.auto_trader.load_runtime_state", lambda key, default=None: default)
    trader = AutoTrader(FakeBroker())
    assert trader.enabled is False


def test_batch_records_separate_crypto_and_forex_histories(tmp_path, monkeypatch):
    from app.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "auto.db"))
    monkeypatch.setattr(settings, "auto_trade_enabled", False)
    monkeypatch.setattr("app.auto_trader.load_runtime_state", lambda key, default=None: default)
    monkeypatch.setattr("app.auto_trader.save_runtime_state", lambda key, payload: None)
    trader = AutoTrader(FakeBroker())
    snapshots = [
        MarketSnapshot(symbol="SAME", asset_class="crypto", bid=10, ask=10.1,
                       last=10.05, timestamp=datetime.now(UTC)),
        MarketSnapshot(symbol="SAME", asset_class="forex", bid=10, ask=10.1,
                       last=10.05, timestamp=datetime.now(UTC)),
    ]
    assert trader.process_batch(snapshots) == [None, None]
    assert "crypto:SAME" in trader.history
    assert "forex:SAME" in trader.history
    assert len(trader.history["crypto:SAME"]) == 1
    assert len(trader.history["forex:SAME"]) == 1


def test_auto_trader_sizes_fx_in_account_currency(monkeypatch, tmp_path):
    from app.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "auto_trade_enabled", True)
    monkeypatch.setattr(settings, "paper_only", True)
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "auto-fx.db"))
    monkeypatch.setattr("app.auto_trader.load_runtime_state", lambda key, default=None: default)
    monkeypatch.setattr("app.auto_trader.save_runtime_state", lambda key, payload: None)
    broker = FakeBroker()
    trader = AutoTrader(broker)
    trader.enabled = True
    trader.strategy.evaluate = lambda candles, spread_bps=None, allow_short=False: {
        "ready": True, "action": "buy", "entry_allowed": True, "score": 0.9,
        "indicators": {"atr14": 1.0, "current_candle_timestamp": candles[-1]["timestamp"]},
    }
    snapshot = MarketSnapshot(
        symbol="USDJPY", asset_class="forex", bid=149.99, ask=150.01,
        last=150.0, timestamp=datetime.now(UTC), quote_to_account=1 / 150
    )
    candles = []
    for index in range(60):
        price = 1.08 + index * 0.0001
        candles.append({
            "timestamp": f"2026-12-08T{index // 4:02d}:{(index % 4) * 15:02d}:00Z",
            "open": price - 0.00005, "high": price + 0.0001,
            "low": price - 0.0001, "close": price, "volume": 100 + index,
        })
    result = trader.process(snapshot, candles)
    assert result["action"] == "entry"
    assert broker.calls[0][0].quantity > 100
