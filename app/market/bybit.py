import asyncio
import json
from datetime import UTC, datetime

import httpx
import websockets

from app.models import MarketSnapshot


class BybitPublic:
    REST = "https://api.bybit.com/v5/market/orderbook"
    KLINE = "https://api.bybit.com/v5/market/kline"
    WS = "wss://stream.bybit.com/v5/public/spot"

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
        return self.parse_book(symbol, book.get("b", []), book.get("a", []))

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
        rows = body.get("result", {}).get("list", [])
        candles = []
        for row in reversed(rows):
            candles.append(
                {
                    "timestamp": datetime.fromtimestamp(
                        int(row[0]) / 1000, tz=UTC
                    ).isoformat(),
                    "open": float(row[1]),
                    "high": float(row[2]),
                    "low": float(row[3]),
                    "close": float(row[4]),
                    "volume": float(row[5]),
                }
            )
        if len(candles) < 40:
            raise RuntimeError("Bybit returned fewer than 40 historical candles.")
        return candles

    def parse_book(self, symbol, bids, asks):
        if not bids or not asks:
            raise RuntimeError("Empty order book")
        return MarketSnapshot(
            symbol=symbol,
            asset_class="crypto",
            bid=float(bids[0][0]),
            ask=float(asks[0][0]),
            timestamp=datetime.now(UTC),
            source="bybit-public",
            depth_available=True,
            bid_depth=sum(float(price) * float(quantity) for price, quantity in bids),
            ask_depth=sum(float(price) * float(quantity) for price, quantity in asks),
        )

    async def stream(self, symbol, callback):
        async with websockets.connect(
            self.WS, ping_interval=20, ping_timeout=20
        ) as websocket:
            await websocket.send(
                json.dumps({"op": "subscribe", "args": [f"orderbook.50.{symbol}"]})
            )
            async for raw in websocket:
                data = json.loads(raw).get("data")
                if data and data.get("b") and data.get("a"):
                    await callback(self.parse_book(symbol, data["b"], data["a"]))

    async def run_stream(self, symbol, callback):
        while True:
            try:
                await self.stream(symbol, callback)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - reconnect after any transport/vendor failure
                await asyncio.sleep(5)
