# MAHLIKA Institutional Trader

An independent **crypto + forex market research and paper-trading simulator**. It is kept separate from every other repository and bot. It has no live order-routing implementation, no broker trading credentials, and no endpoint capable of placing real orders.

> **Simulation only.** This software is an educational engineering project, not a recommendation to trade. Simulated results are not evidence of future returns.

## Included

- Public Bybit Spot order-book monitoring over REST + WebSocket.
- Optional MetaTrader 5 read-only FX quotes and historical rates.
- Completed-candle volume profile (POC, VAH, VAL, HVNs and LVNs) plus repeated swing-high/low liquidity-sweep entry strategy.
- Unified dashboard and automatic paper engine using the Volume Profile + Liquidity Sweep research strategy.
- Separate historical 5-minute HH/HL and LL/LH structure-breakout backtest runner with EMA200 and relative-volume filters.
- Automatic simulated entries and exits: stop, target, trailing stop and opposite-signal exit.
- Paper account with fee/slippage simulation, mark-to-market equity and SQLite persistence.
- Risk guardrails: per-position notional, gross exposure, per-trade risk, daily loss lockout and stale-data rejection.
- OHLCV historical backtesting with next-bar execution, true-range ATR, fees, slippage, trade ledger, equity curve and drawdown metrics.
- Sequential out-of-sample walk-forward research endpoint (no automatic parameter fitting).
- Portfolio risk-budget allocation is integrated into batch automatic paper sizing; crypto and forex symbols are namespaced independently.
- Risk/readiness endpoints expose lockout state and later-configuration prerequisites.
- FX pip-value/position-sizing helpers.
- SQLite telemetry retention and consistent backup utility.
- Local FastAPI dashboard and JSON API.
- Unit tests and GitHub Actions CI.

## Local setup

Python 3.11 or newer is required.

### Windows PowerShell

Run the safe setup script from the repository root:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\setup_windows.ps1
.\scripts\verify_windows.ps1
.\scripts\start_windows.ps1
```

Then open `http://127.0.0.1:8000` in your browser. Setup selects Python 3.11+ (preferring 3.11), creates the virtual environment, preserves unrelated local settings, enforces loopback + paper-only + automatic-entry-off settings, runs Ruff/Pytest and performs a SQLite backup/restore drill.

If MetaTrader 5 is installed on this Windows PC and you want its read-only package installed, run ` .\scripts\setup_windows.ps1 -WithMt5`. The default remains `FX_PROVIDER=manual`; change it to `mt5` only after confirming the terminal is installed, logged into the intended demo environment, and the broker's exact symbols are known. No MT5 trading or order permissions are used.

### macOS / Linux

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. The API schema is available at `http://127.0.0.1:8000/docs`.

The app binds to `127.0.0.1` by default, so it is local to the machine. The isolated SQLite database is created at `data/mahlika-paper-1000.db`, separate from the legacy database. Its initial $1,000 paper balance is seeded once; subsequent restarts load the persisted balance.

## Data sources

### Crypto
Bybit public Spot market data is used for BTCUSDT, ETHUSDT and SOLUSDT by default. No API key is required for public quotes or historical candles. Historical crypto backtests can be launched from the dashboard or:

`GET /api/backtest/bybit/BTCUSDT?interval=15&limit=200`

Supported intervals include 1, 3, 5, 15, 30, 60, 120, 240, 360, 720 minutes, D, W and M.

### Forex
Forex quote and historical data default to a best-effort public Yahoo Finance chart adapter. It is unofficial, may be rate-limited or unavailable, and provides indicative last prices rather than guaranteed executable bid/ask quotes. FX volume can be absent or tick volume, not centralized traded volume. The current Yahoo quote path does not supply a verified bid/ask, so FX is monitor/history/backtest-only and FX paper orders are blocked until a quote source with bid/ask is added. The adapter maps EURUSD, GBPUSD, USDJPY and AUDUSD. MetaTrader 5 remains an optional alternative read-only feed; install the optional dependency with:

`pip install -e ".[mt5]"`

Set `FX_PROVIDER=mt5` in `.env`, ensure the terminal is running and the required symbols are visible, then restart the app. MT5 backtests use closed candles only:

`GET /api/backtest/mt5/EURUSD?timeframe=M15&limit=200`

Supported timeframes: M1, M5, M15, M30, H1, H4 and D1. A broker may use different symbol suffixes.

## Automation behaviour

The live dashboard's existing paper engine uses the completed-candle Volume Profile + Liquidity Sweep strategy. Its default crypto history is 100 completed 15-minute candles. It builds POC, VAH, VAL, high-volume nodes and low-volume nodes, then identifies repeated swing-high and swing-low liquidity pools. An entry candidate requires a sweep and reclaim/rejection at a relevant profile area, above-average candle volume and an acceptable spread.

The separate historical research runner uses a 5-minute three-swing structure-breakout strategy: three successively higher confirmed swing highs and lows for a bullish setup, or three successively lower confirmed swing lows and highs for a bearish setup. A completed-candle close must break the latest confirmed swing level; EMA200 and relative-volume confirmation are required. Swing points use two bars on each side and are not usable until the right-side confirmation bars have closed. Spot backtests keep shorts disabled. The runner enters no earlier than the next candle open and models ATR-based stops, targets, trailing stops, fees, spread and slippage. It is not the same strategy as the dashboard's existing Volume Profile + Liquidity Sweep paper engine.

The market service collects completed-candle histories for 1m, 5m, 15m, 30m, 1h, 4h, 1d and 1w. The 15m series remains the primary input for the dashboard strategy; other timeframes are exposed for analysis and are not yet mandatory entry confirmations. Four-hour FX candles are aggregated from completed hourly bars. The live loop refreshes completed-candle history periodically and evaluates it against fresh public quotes. Paper entries execute from the next fresh quote after the signal candle, and the same completed signal candle cannot repeatedly trigger entries. Stops, targets and trailing stops use completed-candle true-range ATR. The live paper engine and the separate historical structure-breakout runner are intentionally documented as distinct strategies.

The profile distributes each candle's volume evenly across its high-low range, so it is an OHLCV estimate rather than tick-level volume-at-price. Liquidity pools are inferred from repeated confirmed swing highs/lows, not actual global stop-order locations. Neither approach guarantees execution or profitable results.

## Risk defaults

| Setting | Default |
|---|---:|
| Starting paper equity | $1,000 |
| Risk budget per simulated entry | 0.25% |
| Maximum position notional | $250 |
| Maximum gross exposure | 1.0 × paper equity |
| Daily loss lockout | 2% |
| Maximum entry spread | 25 bps |
| Simulated taker fee | 6 bps |
| Simulated slippage | 2 bps |
| Stop / target | 1.5× / 2.25× ATR proxy |

The risk controls are safeguards for the simulator, not guarantees against loss or evidence that a strategy is safe.

## Main API

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Service and feed health |
| `GET /api/overview` | Paper equity, cash, P&L and exposure |
| `GET /api/markets` | Latest market snapshots |
| `GET /api/signals` | Research signals and indicator details |
| `GET /api/automation` | Automation status and recent events |
| `GET /api/positions` | Simulated open positions |
| `GET /api/orders` | Simulated order history |
| `GET /api/equity` | Paper equity history |
| `POST /api/paper/order` | Submit a manual simulated market or limit order |
| `DELETE /api/paper/order/{order_id}` | Cancel a resting simulated limit order |
| `POST /api/backtest` | Backtest supplied OHLCV JSON |
| `POST /api/backtest/walk-forward` | Sequential out-of-sample paper research |
| `GET /api/portfolio/allocation` | Portfolio allocation preview used by automatic paper sizing |
| `GET /api/risk` | Daily risk and portfolio guardrail status |
| `GET /api/readiness` | Feed and external configuration readiness checklist |
| `GET /api/backtest/bybit/{symbol}` | Fetch Bybit candles and backtest |
| `GET /api/backtest/fx/{symbol}` | Fetch public indicative FX candles and backtest |
| `GET /api/backtest/mt5/{symbol}` | Fetch MT5 candles and backtest |

## Research and data maintenance

Walk-forward research requires enough chronologically ordered candles for at least one training/test window. Example request body:

```json
{"candles": [], "train_bars": 300, "test_bars": 100, "step_bars": 100}
```

The walk-forward helper reports sequential test windows; it does not optimize strategy parameters. Each test window is independently initialized, so the results are not a continuous portfolio simulation.

FX pip helpers in `app/forex.py` require an explicit quote-currency-to-account-currency conversion for non-matching account currencies. They are research utilities and are not wired to live orders.

Database maintenance is an explicit offline operation. Call `maintain_database(retain_days=180, backup_path="backups/mahlika.sqlite")` from a controlled maintenance script after stopping application writes. Orders and runtime state are retained; only old snapshots and equity telemetry are pruned. Keep backups outside the repository and verify restore procedures.

## Tests

```bash
ruff check app tests
pytest -q
```

CI must complete successfully before treating the project as validated. See `docs/OPERATIONS.md`, `docs/ARCHITECTURE.md`, `docs/RISK_MODEL.md`, `docs/STRATEGIES.md` and `docs/BACKTESTING.md` for details and limitations.


## Resting simulated orders
Non-crossing paper limit orders are persisted with expiry and can be cancelled. They only receive partial simulated fills when fresh public order-book data crosses the limit and displayed depth is available. Fill quantity is capped by a configurable participation fraction. Queue priority and matching-engine behavior are not modelled. Copy `.env.example` to `.env` for local configuration; never commit the local `.env` file.


## Asset accounting limitations
FX paper accounting requires an explicit quote-to-account conversion. The included USD conversion handles pairs quoted in USD and USD-base pairs using the reciprocal spot price; unsupported cross-currency pairs are blocked unless a conversion is supplied. Crypto is Bybit Spot simulation only: USDT is treated as USD-equivalent, and short positions, borrowing, perpetual funding and derivatives are not implemented. FX rollover/swap financing is not modelled.


## Safe runtime configuration

The application rejects non-loopback host bindings and rejects `PAPER_ONLY=false`. The configured profile uses `HOST=127.0.0.1`, `PAPER_ONLY=true`, `AUTO_TRADE_ENABLED=false`, `INITIAL_EQUITY=1000`, `DATABASE_PATH=data/mahlika-paper-1000.db`, `FX_PROVIDER=public`, and `MARKET_TIMEFRAMES=1,5,15,30,60,240,D,W`. The new database path isolates this account from previous project data. The Windows setup script reapplies those safety settings without replacing other local settings. Never expose this dashboard to a public network. No exchange trading API keys are needed or supported.

For local diagnostics, run `python scripts/verify_local.py --database-only` while the app is stopped. On Windows, `scripts/verify_windows.ps1` starts a temporary local server, checks the read-only API and dashboard assets, then stops that server. It does not submit a paper order.

## Alternative EMA59/EMA200 research strategy

A separate, selectable historical paper strategy combines a fresh EMA59/EMA200 cross with Wilder RSI(14) and relative volume confirmation. Long entries require RSI 52–70; short signals require RSI 30–48; signal-candle volume must be at least 1.20× the previous 20-candle average. The backtest enters on the next candle and uses the shared ATR stop, target, trailing and cost model. Crypto Spot shorts remain disabled by default.

Run it independently from the existing structure-breakout research strategy:

    python scripts/backtest_30d.py --days 30 --strategy ema59_200_rsi_volume --symbols BTCUSDT,ETHUSDT,SOLUSDT --spread-bps 10

This is not the dashboard's active strategy and does not enable automatic execution. EMA crossover systems can whipsaw in sideways conditions; the RSI and volume filters are hypotheses to validate, not proof of profitability. Evaluate longer historical periods and untouched walk-forward windows before drawing conclusions.
