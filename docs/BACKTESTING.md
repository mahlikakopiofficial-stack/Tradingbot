# Historical paper backtesting

The `POST /api/backtest` endpoint accepts chronological OHLCV candles. Each candle has
`timestamp`, `open`, `high`, `low`, `close`, and optional `volume`.

Example request body:

```json
{
  "initial_equity": 10000,
  "risk_per_trade": 0.0025,
  "max_position_notional": 1000,
  "fee_bps": 6,
  "slippage_bps": 2,
  "candles": [
    {
      "timestamp": "2026-01-01T00:00:00Z",
      "open": 100,
      "high": 101,
      "low": 99,
      "close": 100.5,
      "volume": 500
    }
  ]
}
```

At least 40 valid candles are required. Signals are calculated using a completed bar and
the earliest simulated entry is the following bar's open. Stops and targets are checked
against the next bar's high/low; if both are touched, the stop is assumed to execute first.
Fees and adverse slippage are included. The report includes net P&L, return, maximum
drawdown, win rate, profit factor, trade details and an equity curve.

This is an educational research approximation. It does not model spread changes, funding,
borrow costs, market impact, queue priority, partial fills, latency, broker-specific FX
contract sizing, or all intrabar price paths. Do not interpret a backtest as a prediction.
