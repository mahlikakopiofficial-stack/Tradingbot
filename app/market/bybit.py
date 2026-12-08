import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import websockets

from app.models import MarketSnapshot


class BybitPublic:
    REST = "https://api.bybit.com/v5/market/orderbook"
    KLINE = "https://api.bybit.com/v5/market/kline"
    WS = "wss://stream.bybit.com/v5/public/spot"

    @staticmethod
    def _interval_end(start, interval):
        """Return the UTC close time for a Bybit candle start timestamp."""
        if interval.isdigit():
            return start + timedelta(minutes=int(interval))
        if interval == "D":
            return start + timedelta(days=1)
        if interval == "W":
            return start + timedelta(weeks=1)
        if interval == "M":
            year = start.year + (1 if start.month == 12 else 0)
            month = 1 if start.month == 12 else start.month + 1
            return start.replace(year=year, month=month, day=1)
        raise ValueError("Unsupported Bybit candle interval.")

    @staticmethod
    def _apply_levels(book, updates):
        """Apply Bybit price/size updates; a zero size removes the level."""
        for price_text, size_text in updates:
            price = float(price_text)
            size = float(size_text)
            if size == 0:
                book.pop(price, None)
            elif price > 0 and size > 0:
                book[price] = size

    async def snapshot(self, symbol):
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.get(
                self.REST,
                params={"category": "spot", "symbol": symbol, "limit": 50},
            )
            response.raise_for_status()
        body = response.json()
        if body.get("retCode") != 0:
            raise RuntimeError(body.get("retMsg", "Bybit error"))
        book = body["result"]
        timestamp = datetime.fromtimestamp(int(body.get("time", 0)) / 1000, tz=UTC)
        if not body.get("time"):
            timestamp = datetime.now(UTC)
        return self.parse_book(
            symbol, book.get("b", []), book.get("a", []), timestamp=timestamp
        )

    async def candles(self, symbol, interval="15", limit=200):
        allowed = {
            "1", "3", "5", "15", "30", "60", "120",
            "240", "360", "720", "D", "W", "M",
        }
        if interval not in allowed:
            raise ValueError("Unsupported Bybit candle interval.")
        if not 40 <= int(limit) <= 1000:
            raise ValueError("Candle limit must be between 40 and 1000.")
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                self.KLINE,
                params={
                    "category": "spot",
                    "symbol": symbol.upper(),
                    "interval": interval,
                    "limit": int(limit),
                },
            )
            response.raise_for_status()
        body = response.json()
        if body.get("retCode") != 0:
            raise RuntimeError(body.get("retMsg", "Bybit kline request failed"))
        now = datetime.now(UTC)
        rows = body.get("result", {}).get("list", [])
        candles = []
        for row in reversed(rows):
            start = datetime.fromtimestamp(int(row[0]) / 1000, tz=UTC)
            # REST klines include the currently forming candle. Never leak it
            # into historical simulation or indicator calculations.
            if self._interval_end(start, interval) > now:
                continue
            candles.append(
                {
                    "timestamp": start.isoformat(),
                    "open": float(row[1]),
                    "high": float(row[2]),
                    "low": float(row[3]),
                    "close": float(row[4]),
                    "volume": float(row[5]),
                }
            )
        if len(candles) < 40:
            raise RuntimeError("Bybit returned fewer than 40 completed historical candles.")
        return candles

    def parse_book(self, symbol, bids, asks, timestamp=None):
        if not bids or not asks:
            raise RuntimeError("Empty order book")
        return MarketSnapshot(
            symbol=symbol,
            asset_class="crypto",
            bid=float(bids[0][0]),
            ask=float(asks[0][0]),
            timestamp=timestamp or datetime.now(UTC),
            source="bybit-public",
            depth_available=True,
            quote_to_account=1.0 if symbol.upper().endswith("USDT") else None,
            bid_depth=sum(float(price) * float(quantity) for price, quantity in bids),
            ask_depth=sum(float(price) * float(quantity) for price, quantity in asks),
        )

    async def stream(self, symbol, callback):
        bids = {}
        asks = {}
        initialized = False
        async with websockets.connect(
            self.WS, ping_interval=20, ping_timeout=20
        ) as websocket:
            await websocket.send(
                json.dumps({"op": "subscribe", "args": [f"orderbook.50.{symbol}"]})
            )
            async for raw in websocket:
                message = json.loads(raw)
                data = message.get("data")
                if not data:
                    continue
                message_type = message.get("type")
                if message_type == "snapshot":
                    bids.clear()
                    asks.clear()
                    self._apply_levels(bids, data.get("b", []))
                    self._apply_levels(asks, data.get("a", []))
                    initialized = True
                elif message_type == "delta":
                    # A delta is meaningful only after a fresh snapshot. The
                    # reconnect loop naturally requests a new snapshot.
                    if not initialized:
                        continue
                    self._apply_levels(bids, data.get("b", []))
                    self._apply_levels(asks, data.get("a", []))
                else:
                    continue
                if not bids or not asks:
                    initialized = False
                    continue
                ordered_bids = sorted(bids.items(), reverse=True)[:50]
                ordered_asks = sorted(asks.items())[:50]
                exchange_ms = message.get("ts") or data.get("ts")
                timestamp = (
                    datetime.fromtimestamp(int(exchange_ms) / 1000, tz=UTC)
                    if exchange_ms
                    else datetime.now(UTC)
                )
                await callback(
                    self.parse_book(
                        symbol,
                        [[price, size] for price, size in ordered_bids],
                        [[price, size] for price, size in ordered_asks],
                        timestamp=timestamp,
                    )
                )

    async def run_stream(self, symbol, callback):
        while True:
            try:
                await self.stream(symbol, callback)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - reconnect after any transport/vendor failure
                await asyncio.sleep(5)
