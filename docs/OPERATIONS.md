# Operations and execution guide

## Scope and safety

This repository is a local educational market monitor and **paper-only simulator**. It has read-only public market-data adapters and a simulated broker implemented in the application itself. It does not connect to private exchange order APIs or submit broker orders.

The safe first-run profile is:

- Local web binding: `127.0.0.1:8000`.
- `PAPER_ONLY=true` (mandatory; configuration rejects false).
- `AUTO_TRADE_ENABLED=false` (automatic simulated entries disabled).
- Virtual starting equity: `$1,000`.
- Separate database: `data/mahlika-paper-1000.db`.
- Primary decision candles: 15 minutes.
- Public FX data is indicative and has no verifiable bid/ask; FX order submission is blocked with this provider.

Do not expose the dashboard to the internet. Do not add private exchange or broker credentials. The app is not a live trading system.

## Windows installation and first launch

Use Python 3.11 or newer. Open PowerShell in the repository root:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\setup_windows.ps1
.\scripts\verify_windows.ps1
.\scripts\start_windows.ps1
```

The setup script creates a local `.venv`, creates `.env` from `.env.example` only if the file does not already exist, installs development dependencies, and runs Ruff, Pytest and an SQLite integrity/backup/restore drill. It enforces the isolated $1,000 paper profile, loopback-only host, paper-only lock, automatic-entry-off setting, public FX provider and configured timeframes. Other unrelated local `.env` entries are preserved.

After starting, open only:

```
http://127.0.0.1:8000
```

The launcher runs Uvicorn bound to loopback. Stop it with Ctrl+C in its PowerShell window. The HTTP verification script starts a temporary local server, checks the expected endpoints and static files, then stops that server.

## Runtime execution flow

1. **Application startup.** FastAPI loads validated settings, initializes the market service, the persistent paper broker, the paper automation controller and the strategy engine. The database layer creates its tables if needed.
2. **Paper-account initialization.** The broker loads saved state from `data/mahlika-paper-1000.db`. If the broker state does not exist, it seeds the account with the configured $1,000 virtual balance and first equity record. Later restarts reload saved cash, positions, risk state and pending simulated orders rather than reseeding.
3. **Market-data collection.** Bybit Spot market data is read through public REST/WebSocket interfaces. The public FX provider uses the unofficial Yahoo Finance chart feed for indicative quotes and historical candles. Multi-timeframe candle history is refreshed at the configured interval (default five minutes). Forming candles are excluded.
4. **Signal calculation.** On the primary 15-minute completed-candle series, the volume/liquidity strategy estimates a volume profile (POC, VAL, VAH, HVNs and LVNs), finds clusters of confirmed swing highs/lows, and checks for a sweep/reclaim or rejection with profile-location and volume conditions. Spread acceptance is checked where a reliable bid/ask spread exists.
5. **Paper risk allocation.** If automatic paper entries are explicitly enabled in the local environment, the controller batches eligible fresh snapshots, avoids instruments with an existing position or active simulated limit, allocates one portfolio risk budget, and derives notional/quantity from the ATR stop distance. Per-instrument notional, gross exposure, daily-loss and position-count controls are separately enforced by the simulator. Automatic entries remain off by default.
6. **Simulated order handling.** Only requests with `mode="paper"` reach `PaperBroker`. Market orders receive modeled adverse slippage and fees. Non-crossing limit orders are stored with expiry; they can receive partial simulated fills only when the quote crosses and observed depth is available. Queue priority and matching-engine behavior are not modeled.
7. **Position management and persistence.** The research loop marks positions using fresh quotes, evaluates ATR stop/target/trailing and opposite-signal exits, processes eligible simulated resting orders, and writes account/order/equity/runtime state to SQLite.

This sequence is a description of the current source implementation. Automatic simulated entries are intentionally disabled on initial setup. Manual dashboard orders also create paper simulations only.

## Strategy behavior

The active entry strategy is the volume-profile plus liquidity-sweep strategy; the EMA/RSI/MACD/Bollinger routines are indicator/research components and are not blended as a claimed profitable ensemble entry system in this active volume/liquidity path.

The volume profile is an approximation: each completed candle's reported volume is distributed evenly across its high/low range. Liquidity levels are inferred from repeated confirmed swing prices; they are not observed exchange stop orders. The other configured timeframes are collected for coverage and analysis, but the current entry logic uses the 15-minute series as its primary input rather than requiring multi-timeframe confirmation.

Crypto simulation is Bybit Spot-only and long-only; a sell signal may close an existing long but cannot open a short. Public Yahoo FX history can be used for indicative historical research, but its quote lacks verified bid/ask and FX order submission is blocked. Its volume may be absent or tick volume. FX short research through the backtest route is a historical simulation only, not an FX broker execution path.

## Dashboard and operational checks

Review these endpoints after startup:

| Endpoint | Purpose |
|---|---|
| `/api/health` | Server state, data-feed errors and stale snapshots |
| `/api/readiness` | Expected market feeds, missing candles, stale feeds and external checks |
| `/api/overview` | Paper equity, cash, realized P&L, gross exposure and feed state |
| `/api/risk` | Daily loss lock, exposure ceiling, notional and position limits |
| `/api/automation` | Whether paper automation is enabled, recent events, strategy and candle coverage |
| `/api/timeframes` | Configured timeframe history counts and missing intervals |
| `/api/markets` and `/api/signals` | Current snapshots and strategy analysis |
| `/api/positions`, `/api/orders`, `/api/equity` | Simulated account records |

A green readiness response means only that the code's market-data/candle presence and freshness checks pass. It does not certify exchange-feed accuracy, execution fidelity, profitability, or suitability.

## Backtesting

Backtest functions are already part of the project; no second backtest implementation is needed.

- The dashboard's **Fetch Bybit & backtest** control requests completed public Bybit Spot candles and runs the historical paper simulator.
- **Fetch public FX & backtest** requests indicative Yahoo FX candles. Results must be interpreted carefully because reported volume can be absent/tick volume and actual spread is unavailable.
- **Fetch MT5 FX & backtest** requests read-only MT5 historical rates when the terminal/provider is available.
- The pasted-data control sends a chronological OHLCV series to `POST /api/backtest`.
- Sequential out-of-sample research is available at `POST /api/backtest/walk-forward`.

At least 40 valid candles are required. A signal is computed only from a completed candle, and the earliest entry is the following candle's open. The simulator includes the configured fee and slippage assumptions. If a candle touches both stop and target, it conservatively assumes the stop first. The report includes net P&L, return, drawdown, win rate, profit factor, trade detail and an equity curve.

The simulator does not fully model spread changes, market impact, funding/rollover, borrow costs, latency, queue priority, broker contract specifications, partial market fills or intrabar path. The historical engine and walk-forward split are educational research approximations; neither predicts future outcomes. Refer to [BACKTESTING.md](BACKTESTING.md) for the input contract.

## FX and asset-model limitations

- Yahoo Finance is an unofficial public feed; it can be throttled, delayed or unavailable. Its price is indicative last-price data, not a guaranteed bid/ask. Current public FX orders are rejected without bid/ask.
- MT5 is optional and read-only. It requires the terminal on the Windows host and verified broker-specific symbol names/suffixes. Installing the extra does not create a trading connection.
- USD-quoted and USD-base FX conversions use simplified approximations; unsupported crosses without an independently supplied conversion are blocked.
- USDT is treated as USD-equivalent for crypto paper accounting. Crypto borrowing, margin shorts, futures/perpetual products and funding are not modeled.
- FX rollover financing, leverage/contract specifications, minimum lot and tick-size rules are not exhaustively modeled.

## Recovery, backups and remaining machine checks

SQLite stores market snapshots, simulated orders/fills, equity history and runtime state. The setup/CI drill verifies database integrity and a temporary backup/restore copy. On the target Windows machine, also perform:

1. A fresh setup and full test run using `scripts/setup_windows.ps1`.
2. The HTTP smoke test with `scripts/verify_windows.ps1`.
3. A visual browser review of the dashboard at the local URL.
4. A multi-hour market-feed freshness/reconnect/restart check.
5. A manual review of public FX symbol coverage, timestamps, volume availability and quote-conversion assumptions.
6. A backup/restore check on the actual local paper database before relying on its persistence.

These machine-specific checks cannot be certified by hosted Linux CI or a source-code review. Keep the starting configuration paper-only and automatic-entry-disabled while validating data and simulator accounting.
