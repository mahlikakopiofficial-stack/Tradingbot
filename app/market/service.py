import asyncio
import time

from app.config import get_settings
from app.db import save_snapshot
from app.market.bybit import BybitPublic
from app.market.mt5 import MT5ReadOnly
from app.market.yahoo_fx import YahooFXPublic


class MarketService:
    def __init__(self):
        self.cfg = get_settings()
        self.latest = {}
        self.candle_history = {}
        self.multi_timeframe_history = {}
        self.errors = {}
        self.last_persist = {}
        self.crypto = BybitPublic()
        self.fx = MT5ReadOnly()
        self.public_fx = YahooFXPublic()

    async def _store(self, snapshot):
        key = f"{snapshot.asset_class}:{snapshot.symbol}"
        self.latest[key] = snapshot
        self.errors.pop(key, None)
        now = time.monotonic()
        if now - self.last_persist.get(key, 0.0) >= 5:
            await asyncio.to_thread(save_snapshot, snapshot)
            self.last_persist[key] = now

    def stale_keys(self, max_age_seconds=20):
        now = time.time()
        return [
            key for key, snapshot in self.latest.items()
            if (now - snapshot.timestamp.timestamp()) > max_age_seconds
            or (now - snapshot.timestamp.timestamp()) < -5
        ]

    async def _one(self, symbol, asset, adapter):
        key = f"{asset}:{symbol}"
        try:
            await self._store(await adapter.snapshot(symbol))
        except Exception as exc:  # noqa: BLE001 - adapter errors are vendor-specific
            self.errors[key] = str(exc)

    async def _crypto_loop(self, symbol):
        key = f"crypto:{symbol}"
        while True:
            try:
                await self.crypto.stream(symbol, self._store)
                self.errors[key] = "Bybit WebSocket closed; reconnecting."
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - reconnect after transport/vendor errors
                self.errors[key] = str(exc)
            await asyncio.sleep(5)

    async def _fx_loop(self, adapter):
        while True:
            for symbol in self.cfg.symbols("forex"):
                await self._one(symbol, "forex", adapter)
            await asyncio.sleep(30 if adapter is self.public_fx else 5)

    async def _candle_loop(self, symbol, asset, adapter):
        base_key = f"{asset}:{symbol}"
        while True:
            for interval in self.cfg.timeframe_list:
                try:
                    if asset == "crypto":
                        candles = await adapter.candles(
                            symbol, interval, self.cfg.strategy_history_limit
                        )
                    elif adapter is self.public_fx:
                        candles = await adapter.candles(
                            symbol, interval, self.cfg.strategy_history_limit
                        )
                    else:
                        mt5_timeframes = {
                            "1": "M1", "5": "M5", "15": "M15", "30": "M30",
                            "60": "H1", "240": "H4", "D": "D1",
                        }
                        if interval == "W":
                            continue
                        candles = await adapter.candles(
                            symbol, timeframe=mt5_timeframes[interval],
                            limit=self.cfg.strategy_history_limit,
                        )
                    self.multi_timeframe_history[f"{base_key}:{interval}"] = candles
                    if interval == self.cfg.strategy_timeframe:
                        self.candle_history[base_key] = candles
                    self.errors.pop(f"candles:{base_key}:{interval}", None)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001 - isolate timeframe/provider failures
                    self.errors[f"candles:{base_key}:{interval}"] = str(exc)
            await asyncio.sleep(self.cfg.candle_refresh_seconds)

    async def run(self):
        jobs = []
        for symbol in self.cfg.symbols("crypto"):
            await self._one(symbol, "crypto", self.crypto)
            jobs.append(asyncio.create_task(self._crypto_loop(symbol)))
            jobs.append(asyncio.create_task(self._candle_loop(symbol, "crypto", self.crypto)))

        if self.cfg.fx_provider in {"public", "mt5"}:
            adapter = self.public_fx if self.cfg.fx_provider == "public" else self.fx
            jobs.append(asyncio.create_task(self._fx_loop(adapter)))
            for symbol in self.cfg.symbols("forex"):
                jobs.append(asyncio.create_task(self._candle_loop(symbol, "forex", adapter)))
        else:
            for symbol in self.cfg.symbols("forex"):
                self.errors[f"forex:{symbol}"] = "No FX quote source is configured."
        try:
            await asyncio.gather(*jobs)
        finally:
            for task in jobs:
                task.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
