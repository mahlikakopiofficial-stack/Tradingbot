import asyncio
from datetime import UTC, datetime

from app.config import get_settings
from app.forex import fx_quote_to_account
from app.models import MarketSnapshot


class MT5ReadOnly:
    def __init__(self):
        # MT5 initialize/shutdown is process-global. Serialize quote and history
        # reads so concurrent polling tasks cannot shut down each other's session.
        self._terminal_lock = asyncio.Lock()

    async def snapshot(self, symbol):
        async with self._terminal_lock:
            return await asyncio.to_thread(self._snapshot_sync, symbol)

    async def candles(self, symbol, timeframe="M15", limit=200):
        if not 40 <= int(limit) <= 5000:
            raise ValueError("MT5 candle limit must be between 40 and 5000.")
        async with self._terminal_lock:
            return await asyncio.to_thread(
                self._candles_sync, symbol, timeframe.upper(), int(limit)
            )

    @staticmethod
    def _module():
        try:
            import MetaTrader5 as mt5
        except ImportError as exc:
            raise RuntimeError(
                "Install optional package: pip install -e '.[mt5]'"
            ) from exc
        return mt5

    @classmethod
    def _snapshot_sync(cls, symbol):
        mt5 = cls._module()
        if not mt5.initialize():
            raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
        try:
            if not mt5.symbol_select(symbol, True):
                raise RuntimeError(f"MT5 symbol unavailable: {symbol}")
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                raise RuntimeError(f"No MT5 tick for {symbol}")
            bid = float(tick.bid)
            ask = float(tick.ask)
            mid = (bid + ask) / 2
            conversion = fx_quote_to_account(
                symbol, mid, get_settings().fx_account_currency
            )
            return MarketSnapshot(
                symbol=symbol, asset_class="forex", bid=bid, ask=ask,
                last=float(tick.last) if tick.last else None,
                timestamp=datetime.fromtimestamp(tick.time, tz=UTC),
                source="mt5-read-only-quote", depth_available=False,
                quote_to_account=conversion,
            )
        finally:
            mt5.shutdown()

    @classmethod
    def _candles_sync(cls, symbol, timeframe, limit):
        mt5 = cls._module()
        timeframes = {
            "M1": mt5.TIMEFRAME_M1,
            "M5": mt5.TIMEFRAME_M5,
            "M15": mt5.TIMEFRAME_M15,
            "M30": mt5.TIMEFRAME_M30,
            "H1": mt5.TIMEFRAME_H1,
            "H4": mt5.TIMEFRAME_H4,
            "D1": mt5.TIMEFRAME_D1,
        }
        if timeframe not in timeframes:
            raise ValueError("Supported MT5 timeframes: M1, M5, M15, M30, H1, H4, D1.")
        if not mt5.initialize():
            raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
        try:
            if not mt5.symbol_select(symbol, True):
                raise RuntimeError(f"MT5 symbol unavailable: {symbol}")
            # start_pos=1 excludes the currently forming, incomplete candle.
            rates = mt5.copy_rates_from_pos(symbol, timeframes[timeframe], 1, limit)
            if rates is None or len(rates) < 40:
                raise RuntimeError(f"MT5 returned insufficient history: {mt5.last_error()}")
            candles = []
            for rate in rates:
                candles.append(
                    {
                        "timestamp": datetime.fromtimestamp(
                            int(rate["time"]), tz=UTC
                        ).isoformat(),
                        "open": float(rate["open"]),
                        "high": float(rate["high"]),
                        "low": float(rate["low"]),
                        "close": float(rate["close"]),
                        "volume": float(rate["tick_volume"]),
                    }
                )
            return sorted(candles, key=lambda item: item["timestamp"])
        finally:
            mt5.shutdown()
