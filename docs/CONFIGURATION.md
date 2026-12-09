# Configuration

This release is a **local, educational paper simulator**. It does not route orders to an exchange or broker. Keep the safety settings below unchanged.

## First-time setup

On Windows PowerShell, from the repository root:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\setup_windows.ps1
```

The setup script creates `.venv`, copies `.env.example` to `.env` only when `.env` does not already exist, installs the project and development tools, then runs Ruff, Pytest and the SQLite backup/restore check. It enforces the local paper profile values described below while preserving other unrelated local environment entries.

## Runtime defaults

| Variable | Default | Meaning |
|---|---:|---|
| `APP_NAME` | `MAHLIKA Institutional Trader` | Dashboard/API title |
| `HOST` | `127.0.0.1` | Local loopback only; non-loopback addresses are rejected |
| `PORT` | `8000` | Local web-server port |
| `DATABASE_PATH` | `data/mahlika-paper-1000.db` | New isolated SQLite paper account; not the legacy database |
| `PAPER_ONLY` | `true` | Mandatory safety lock; the configuration validator rejects false |
| `AUTO_TRADE_ENABLED` | `false` | Automatic simulated entries are off at first boot |
| `INITIAL_EQUITY` | `1000` | Starting virtual account value, seeded only on first initialization |
| `FX_PROVIDER` | `public` | Yahoo Finance public indicative FX history/quotes; this source does not provide verified bid/ask |
| `FX_ACCOUNT_CURRENCY` | `USD` | Currency used for the simplified paper-account conversion |
| `CRYPTO_SYMBOLS` | `BTCUSDT,ETHUSDT,SOLUSDT` | Bybit Spot instruments |
| `FX_SYMBOLS` | `EURUSD,GBPUSD,USDJPY,AUDUSD` | Explicitly mapped public FX pairs |

The paper account is isolated by its database path. Its initial balance is written once when no broker state exists; subsequent starts reload the saved balance, positions, risk state and pending simulated orders. Do not delete or replace this database to “reset” the account unless you intentionally want a fresh paper history.

## Strategy and market history

| Variable | Default | Meaning |
|---|---:|---|
| `STRATEGY_TIMEFRAME` | `15` | Primary strategy decision interval: 15 minutes |
| `MARKET_TIMEFRAMES` | `1,5,15,30,60,240,D,W` | Collect 1m, 5m, 15m, 30m, 1h, 4h, 1d and 1w history |
| `STRATEGY_HISTORY_LIMIT` | `200` | Requested history depth per instrument/interval |
| `CANDLE_REFRESH_SECONDS` | `300` | Background candle-history refresh interval (5 minutes) |
| `VP_LOOKBACK` | `100` | Completed candles used for the approximate volume profile |
| `VP_BINS` | `32` | Price bins for estimated volume-at-price |
| `VP_VALUE_AREA_FRACTION` | `0.70` | Value-area volume fraction |
| `LIQUIDITY_SWING_WINDOW` | `3` | Bars on each side used to confirm a swing |
| `LIQUIDITY_CLUSTER_TOLERANCE_PCT` | `0.0015` | Clustering tolerance for repeated swing prices |
| `ENTRY_VOLUME_MULTIPLE` | `1.20` | Current volume threshold versus recent average |
| `ENTRY_ZONE_TOLERANCE_PCT` | `0.003` | Profile/liquidity proximity tolerance |
| `MAX_SPREAD_BPS` | `25` | Maximum accepted quoted spread where a real bid/ask exists |

The 15-minute candles are the primary strategy input. The other intervals are collected for coverage and analysis; they are **not** multi-timeframe entry confirmations in this release. The volume profile spreads each candle's reported volume evenly across its high/low range, and inferred liquidity pools are repeated swing-price estimates—not a view of actual resting stop orders.

## Paper risk and simulated fills

| Variable | Default | Meaning |
|---|---:|---|
| `MAX_DAILY_LOSS` | `0.02` | Daily paper-account loss lock at 2% of start-of-day equity |
| `MAX_GROSS_EXPOSURE` | `1.0` | Maximum gross notional relative to account equity |
| `MAX_POSITION_NOTIONAL` | `250` | Maximum simulated notional per instrument/order |
| `RISK_PER_TRADE` | `0.0025` | Per-entry sizing ceiling of 0.25% of equity |
| `MAX_PORTFOLIO_RISK_FRACTION` | `0.005` | Aggregate paper risk budget ceiling of 0.5% of equity |
| `MAX_POSITIONS` | `5` | Maximum occupied instrument slots, including active resting limits |
| `STOP_ATR_MULTIPLE` | `1.5` | Initial ATR stop distance |
| `TARGET_ATR_MULTIPLE` | `2.25` | Initial ATR target distance |
| `TRAILING_ATR_MULTIPLE` | `1.2` | Trailing-stop distance |
| `TAKER_FEE_BPS` | `6` | Simulated taker fee |
| `MAKER_FEE_BPS` | `2` | Simulated maker fee assumption |
| `SIM_SLIPPAGE_BPS` | `2` | Adverse market-fill slippage assumption |
| `PAPER_LIMIT_ORDER_TTL_SECONDS` | `300` | Simulated resting-limit expiry |
| `PAPER_FILL_PARTICIPATION_RATE` | `0.10` | Maximum fraction of observed depth used per simulated fill increment |

These are simulation assumptions and guardrails, not guarantees of actual loss limits or real-market fills. Bybit support is Spot-only and long-only; USDT is treated as USD-equivalent. The project does not model crypto borrowing, futures/perpetual funding, FX rollover or broker-specific leveraged contract rules.

## FX provider limitations

- `public`: uses an unofficial Yahoo Finance chart feed for indicative last-price snapshots and historical candles. It does **not** provide a verifiable bid/ask spread, so the paper broker blocks FX order submission from this feed. Volume can be missing or represent tick activity rather than centralized traded volume.
- `manual`: no live FX provider is started; FX data is not invented.
- `mt5`: optional read-only MetaTrader 5 adapter. It requires the MT5 terminal and broker-specific symbol mapping on the same Windows machine. Install with `pip install -e ".[dev,mt5]"` and verify actual data before considering this provider for paper research. No MT5 order functions are part of this application.

Cross-currency conversions without a supported direct/inverse conversion source are blocked. The current USD-quoted and USD-base conversions are simplified research approximations and must not be treated as broker settlement calculations.

## Backtest interfaces

- `GET /api/backtest/bybit/{symbol}?interval=15&limit=200` downloads completed public Bybit Spot candles and simulates them.
- `GET /api/backtest/fx/{symbol}?interval=15&limit=200` uses public indicative FX candles; absent/tick volume and unknown spread can materially limit interpretation.
- `GET /api/backtest/mt5/{symbol}?timeframe=M15&limit=200` uses read-only MT5 rates when MT5 is configured and available.
- `POST /api/backtest` accepts a JSON object containing at least 40 chronological OHLCV candles.
- `POST /api/backtest/walk-forward` performs sequential out-of-sample windows without parameter fitting.

All are simulations. The engine includes configured fees and slippage, enters no earlier than the next candle after a signal, and assumes the stop is hit first when stop and target are both touched within one candle. Spread changes, funding/rollover, market impact, latency, queue position, and full intrabar price paths are not modeled. Read [BACKTESTING.md](BACKTESTING.md) before interpreting results.

## Local configuration files

The tracked `.env.example` is a safe template. The real `.env` is local-only and should remain ignored by Git. Do not add passwords, API keys, private account information, or exchange credentials. This project does not need them for its read-only market feeds or paper simulation.

Inspect `/api/health`, `/api/readiness`, `/api/risk`, `/api/overview` and `/api/timeframes` after startup. `ready_to_configure` only describes feed/candle coverage and freshness checks; it is not evidence that a strategy is profitable or that any trading setup is suitable.
