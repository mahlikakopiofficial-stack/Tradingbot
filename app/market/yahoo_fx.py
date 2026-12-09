from datetime import UTC, datetime, timedelta
from typing import ClassVar

import httpx

from app.forex import fx_quote_to_account
from app.models import MarketSnapshot


class YahooFXPublic:
    """Unofficial Yahoo Finance public chart feed; read-only and best-effort."""

    CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
    TICKERS: ClassVar[dict[str, str]] = {
        "EURUSD": "EURUSD=X",
        "GBPUSD": "GBPUSD=X",
        "USDJPY": "USDJPY=X",
        "AUDUSD": "AUDUSD=X",
    }
    INTERVALS: ClassVar[dict[str, str]] = {
        "1": "1m", "5": "5m", "15": "15m", "30": "30m",
        "60": "60m", "240": "60m", "D": "1d", "W": "1wk",
    }

    @classmethod
    def ticker(cls, symbol):
        try:
            return cls.TICKERS[symbol.upper()]
        except KeyError as exc:
            raise ValueError(
                f"Unsupported public FX symbol {symbol}; add an explicit Yahoo ticker mapping."
            ) from exc

    async def _chart(self, symbol, interval, limit):
        ticker = self.ticker(symbol)
        yahoo_interval = self.INTERVALS[interval]
        # Yahoo limits intraday history by interval. Request a practical range
        # and trim to the requested number of completed bars below.
        days = 7 if interval == "1" else 60 if interval in {"5", "15", "30"} else 730
        if interval in {"D", "W"}:
            days = 3650
        period2 = int(datetime.now(UTC).timestamp())
        period1 = period2 - days * 86400
        params = {
            "period1": period1, "period2": period2,
            "interval": yahoo_interval, "events": "history",
        }
        headers = {"User-Agent": "Mozilla/5.0 MAHLIKA-paper-research/1.0"}
        async with httpx.AsyncClient(timeout=20, headers=headers) as client:
            response = await client.get(self.CHART.format(ticker=ticker), params=params)
            response.raise_for_status()
        body = response.json()
        chart = body.get("chart", {})
        if chart.get("error"):
            raise RuntimeError(str(chart["error"]))
        results = chart.get("result") or []
        if not results:
            raise RuntimeError(f"No public FX history returned for {symbol}.")
        return results[0], limit

    async def snapshot(self, symbol):
        result, _ = await self._chart(symbol, "1", 10)
        meta = result.get("meta", {})
        price = meta.get("regularMarketPrice")
        timestamp = meta.get("regularMarketTime")
        if price is None or float(price) <= 0 or timestamp is None:
            raise RuntimeError(f"Public FX quote unavailable for {symbol}.")
        price = float(price)
        quote_conversion = fx_quote_to_account(
            symbol.upper(), price, "USD"
        )
        return MarketSnapshot(
            symbol=symbol.upper(), asset_class="forex", last=price,
            timestamp=datetime.fromtimestamp(int(timestamp), tz=UTC),
            source="yahoo-finance-public-indicative",
            depth_available=False, quote_to_account=quote_conversion,
        )

    async def candles(self, symbol, interval="15", limit=200):
        if interval not in self.INTERVALS:
            raise ValueError(f"Unsupported public FX interval: {interval}")
        if not 40 <= int(limit) <= 1000:
            raise ValueError("Candle limit must be between 40 and 1000.")
        result, _ = await self._chart(symbol, interval, int(limit))
        timestamps = result.get("timestamp") or []
        quote = (result.get("indicators", {}).get("quote") or [{}])[0]
        opens, highs = quote.get("open") or [], quote.get("high") or []
        lows, closes = quote.get("low") or [], quote.get("close") or []
        volumes = quote.get("volume") or []
        rows = []
        for index, stamp in enumerate(timestamps):
            if index >= min(len(opens), len(highs), len(lows), len(closes)):
                continue
            values = (opens[index], highs[index], lows[index], closes[index])
            if any(value is None for value in values):
                continue
            start = datetime.fromtimestamp(int(stamp), tz=UTC)
            rows.append({
                "timestamp": start.isoformat(),
                "open": float(values[0]), "high": float(values[1]),
                "low": float(values[2]), "close": float(values[3]),
                # Yahoo FX volume is often absent or tick volume, not centralized traded volume.
                "volume": float(volumes[index] or 0) if index < len(volumes) else 0.0,
            })
        if interval == "240":
            rows = self._aggregate_four_hour(rows)
        now = datetime.now(UTC)
        duration = {
            "1": timedelta(minutes=1), "5": timedelta(minutes=5),
            "15": timedelta(minutes=15), "30": timedelta(minutes=30),
            "60": timedelta(hours=1), "240": timedelta(hours=4),
            "D": timedelta(days=1), "W": timedelta(days=7),
        }[interval]
        completed = [
            row for row in rows
            if datetime.fromisoformat(row["timestamp"]) + duration <= now
        ]
        completed = completed[-int(limit):]
        if len(completed) < 40:
            raise RuntimeError(
                f"Public FX feed returned only {len(completed)} completed {interval} candles for {symbol}."
            )
        return completed

    @staticmethod
    def _aggregate_four_hour(hourly):
        buckets = {}
        for row in hourly:
            stamp = datetime.fromisoformat(row["timestamp"])
            bucket = stamp.replace(hour=(stamp.hour // 4) * 4, minute=0, second=0, microsecond=0)
            key = bucket.isoformat()
            if key not in buckets:
                buckets[key] = {
                    "timestamp": key, "open": row["open"], "high": row["high"],
                    "low": row["low"], "close": row["close"], "volume": row["volume"],
                    "_count": 1,
                }
            else:
                item = buckets[key]
                item["high"] = max(item["high"], row["high"])
                item["low"] = min(item["low"], row["low"])
                item["close"] = row["close"]
                item["volume"] += row["volume"]
                item["_count"] += 1
        return [
            {key: value for key, value in row.items() if key != "_count"}
            for row in buckets.values() if row["_count"] == 4
        ]
