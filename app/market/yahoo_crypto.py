from datetime import UTC, datetime, timedelta
from typing import ClassVar

import httpx


class YahooCryptoPublic:
    """Unofficial Yahoo Finance public chart feed for read-only crypto history.

    These USD-quoted Yahoo candles are proxy market data, not Bybit execution
    prices or historical bid/ask quotes.
    """

    CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
    TICKERS: ClassVar[dict[str, str]] = {
        "BTCUSDT": "BTC-USD",
        "ETHUSDT": "ETH-USD",
        "SOLUSDT": "SOL-USD",
    }
    INTERVALS: ClassVar[dict[str, str]] = {"1": "1m", "5": "5m", "15": "15m", "30": "30m",
                 "60": "60m", "240": "60m", "D": "1d", "W": "1wk"}

    async def candles_range(self, symbol, interval="15", start=None, end=None):
        if interval not in self.INTERVALS:
            raise ValueError(f"Unsupported Yahoo crypto interval: {interval}")
        if start is None or end is None or start.tzinfo is None or end.tzinfo is None:
            raise ValueError("start and end must be timezone-aware datetimes.")
        if start >= end:
            raise ValueError("start must be earlier than end.")
        try:
            ticker = self.TICKERS[symbol.upper()]
        except KeyError as exc:
            raise ValueError(f"Unsupported Yahoo crypto symbol: {symbol}") from exc

        duration = {
            "1": timedelta(minutes=1), "5": timedelta(minutes=5),
            "15": timedelta(minutes=15), "30": timedelta(minutes=30),
            "60": timedelta(hours=1), "240": timedelta(hours=4),
            "D": timedelta(days=1), "W": timedelta(days=7),
        }[interval]
        period1 = int(start.timestamp())
        period2 = int((end + duration).timestamp())
        headers = {"User-Agent": "Mozilla/5.0 MAHLIKA-paper-research/1.0"}
        params = {
            "period1": period1,
            "period2": period2,
            "interval": self.INTERVALS[interval],
            "events": "history",
        }
        async with httpx.AsyncClient(timeout=30, headers=headers) as client:
            response = await client.get(self.CHART.format(ticker=ticker), params=params)
            response.raise_for_status()

        body = response.json()
        chart = body.get("chart", {})
        if chart.get("error"):
            raise RuntimeError(f"Yahoo Finance chart error: {chart['error']}")
        results = chart.get("result") or []
        if not results:
            raise RuntimeError(f"Yahoo Finance returned no history for {ticker}.")
        result = results[0]
        timestamps = result.get("timestamp") or []
        quote = (result.get("indicators", {}).get("quote") or [{}])[0]
        opens = quote.get("open") or []
        highs = quote.get("high") or []
        lows = quote.get("low") or []
        closes = quote.get("close") or []
        volumes = quote.get("volume") or []
        now = datetime.now(UTC)
        candles = {}
        for index, stamp in enumerate(timestamps):
            if index >= min(len(opens), len(highs), len(lows), len(closes)):
                continue
            values = (opens[index], highs[index], lows[index], closes[index])
            if any(value is None for value in values):
                continue
            candle_start = datetime.fromtimestamp(int(stamp), tz=UTC)
            if candle_start < start or candle_start > end:
                continue
            if candle_start + duration > now:
                continue
            candles[int(stamp)] = {
                "timestamp": candle_start.isoformat(),
                "open": float(values[0]),
                "high": float(values[1]),
                "low": float(values[2]),
                "close": float(values[3]),
                "volume": (
                    float(volumes[index] or 0.0) if index < len(volumes) else 0.0
                ),
            }
        return [candles[key] for key in sorted(candles)]
