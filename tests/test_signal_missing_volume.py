from datetime import UTC, datetime, timedelta

from app.models import MarketSnapshot
from app.strategies.engine import StrategyEngine


def test_signal_engine_handles_fx_candles_without_volume():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    candles = []
    for index in range(60):
        price = 1.1 + index * 0.0001
        candles.append({
            "timestamp": (start + timedelta(minutes=15 * index)).isoformat(),
            "open": price, "high": price + 0.0002,
            "low": price - 0.0002, "close": price + 0.00005,
            "volume": 0,
        })
    snapshot = MarketSnapshot(
        symbol="EURUSD", asset_class="forex", last=1.106,
        timestamp=datetime.now(UTC), source="public-test",
    )
    signal = StrategyEngine().evaluate(snapshot, candles)
    assert signal.score == 0
    assert signal.components["volume_liquidity_strategy"]["ready"] is False
    assert signal.components["volume_liquidity_strategy"]["entry_allowed"] is False
