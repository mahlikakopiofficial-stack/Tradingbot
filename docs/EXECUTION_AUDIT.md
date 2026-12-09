# MAHLIKA Tradingbot — execution and configuration audit

**Audit date:** 2026-12-09  
**Scope:** source-level review of the Tradingbot repository and its paper-simulation execution path. This is not a live-market certification, broker certification, or proof of strategy performance.

## Release intent

The application is a local educational market monitor with a simulated account. It should remain:

- Loopback-only: `HOST=127.0.0.1`.
- Paper-only: `PAPER_ONLY=true` (the configuration validator rejects false).
- Automatic simulated entries disabled at first boot: `AUTO_TRADE_ENABLED=false`.
- Isolated account database: `data/mahlika-paper-1000.db`.
- Initial virtual equity: `$1,000`, seeded once when no saved broker state exists.
- Crypto market data limited to public Bybit Spot feeds; public FX is indicative Yahoo Finance chart data.

The audit did not identify a private exchange/broker order adapter in the reviewed application path. The `PaperBroker` rejects requests that are not in paper mode and has no live-order adapter. Do not add real credentials or public network exposure.

## Execution path, end to end

### 1. Boot and configuration

FastAPI loads validated settings from the process environment and the local `.env`. The configuration enforces a loopback address and paper-only mode. The app constructs:

- `MarketService` for read-only feeds and candle history.
- `PaperBroker` for simulated cash, positions, orders, fills, risk state and equity history.
- `AutoTrader` for optional paper-only signal evaluation and simulated entries.
- `StrategyEngine` for dashboard signal output.

The SQLite layer creates its schema as needed. The default account database is separate from the legacy database. On first initialization, broker state is seeded with the configured initial equity. On subsequent starts, saved cash/positions/risk/orders are restored; the starting balance is not reset on every restart.

### 2. Market-data ingestion

**Crypto:** the Bybit adapter uses public Spot market endpoints. It obtains order-book snapshots and applies WebSocket snapshots/deltas, and retrieves OHLCV history through the public Kline endpoint. The Kline adapter filters out the still-forming candle and checks that a usable history has been returned.

**FX:** `FX_PROVIDER=public` uses the unofficial Yahoo Finance chart endpoint and explicit mappings for EURUSD, GBPUSD, USDJPY and AUDUSD. These are indicative last-price snapshots and historical bars, not verified bid/ask quotes. FX order submission is rejected when the snapshot has no bid/ask. Yahoo FX volume can be absent or tick volume, not centralized traded volume. The optional MT5 adapter is read-only; it requires the terminal and verified broker symbol names on the target Windows machine.

**Intervals:** 1m, 5m, 15m, 30m, 1h, 4h, 1d and 1w histories are requested. The 15m series is the active primary strategy input. The other intervals are coverage/research data, not implemented multi-timeframe entry confirmations.

### 3. Signal generation

The current active entry strategy is Volume Profile + Liquidity Sweep:

1. Use completed candles only.
2. Estimate volume-at-price and derive POC, value-area high/low (VAH/VAL), and approximate high/low-volume nodes (HVN/LVN).
3. Identify repeated, confirmed swing highs and lows as proxy liquidity pools.
4. Look for a price sweep beyond a prior pool followed by a close back through the level.
5. Require location/profile confluence, candle direction, volume confirmation and an acceptable quoted spread where spread is available.
6. Produce a buy/sell/hold result with indicator context and an entry-eligibility flag.

Important approximation: each candle's reported volume is spread evenly across its high-low range. Repeated swing prices are estimates; they are not actual exchange stop-order data. The indicator library also includes EMA, RSI, ATR, MACD and Bollinger calculations, but this audit does not claim that all indicators are combined into the live entry decision.

### 4. Optional automatic paper-entry loop

The background loop runs separately from the feed refresh. It sees fresh market snapshots, marks existing paper positions, processes eligible simulated resting limits and passes fresh snapshots plus completed candle history to `AutoTrader`.

At initial boot, `AUTO_TRADE_ENABLED=false`, so `AutoTrader.enabled` is false and no automatic simulated entries are placed. If that local flag is changed, the controller still only calls the paper broker. It:

- Rejects stale or repeated snapshots.
- Requires completed candle history and a signal marked entry-eligible.
- Requires a known FX bid/ask for FX order entry; the default public Yahoo snapshot does not provide it, so FX entries remain blocked.
- Prevents duplicate entries from the same signal candle and avoids instruments already occupied by positions or active pending paper orders.
- Builds a portfolio-level risk allocation and derives simulated size from ATR stop distance.
- Disallows opening short positions in crypto Spot mode.
- Routes the request with `mode="paper"` to `PaperBroker`.

This release leaves automatic entries disabled. A readiness response is not permission to enable automation; it only reports data-feed and candle-coverage state.

### 5. Simulated order lifecycle

The dashboard's manual order form and the optional AutoTrader call the same paper endpoint/broker path. The broker verifies paper mode, instrument match, quote freshness, account-currency conversion, supported asset rules and risk limits.

- A simulated market fill uses the current quote-side price where available plus configured adverse slippage and a modeled fee.
- A non-crossing simulated limit order is saved with an expiry. It can be cancelled or expire. Partial simulated fills are considered only when the observed quote crosses and order-book depth exists; each increment is capped by the configured participation fraction.
- A filled/reduced position updates cash, average price, realized P&L and remaining entry-fee allocation.
- Crypto Spot cannot borrow or open shorts.
- Public Yahoo FX cannot submit orders because it lacks a verified bid/ask quote.
- Orders, pending orders, broker state, risk state and equity history are persisted in SQLite.

The simulator does not reproduce exchange queue priority, matching-engine behavior, hidden liquidity, guaranteed fills, broker-specific contract sizes, or all real-world slippage.

### 6. Position management and exit path

Open paper positions are marked only from fresh snapshots. The automatic paper controller tracks an ATR-derived stop and target, adjusts a trailing stop when an ATR estimate is available, and can close a position on stop, target or opposite signal. Closing still uses the paper broker and its fee/slippage/risk checks. A stale/missing quote must not be interpreted as an executable exit price.

## Backtest audit

Backtesting is already implemented; this project does **not** need a second backtest engine to be created.

| Interface | Purpose |
|---|---|
| `GET /api/backtest/bybit/{symbol}?interval=15&limit=200` | Fetch public Bybit Spot candles and run a paper simulation |
| `GET /api/backtest/fx/{symbol}?interval=15&limit=200` | Fetch indicative Yahoo FX candles and run a historical simulation |
| `GET /api/backtest/mt5/{symbol}?timeframe=M15&limit=200` | Fetch read-only MT5 historical rates when available |
| `POST /api/backtest` | Run a simulation against caller-supplied chronological OHLCV candles |
| `POST /api/backtest/walk-forward` | Run sequential out-of-sample windows |

The backtest engine validates a minimum 40-bar chronological OHLCV list. It evaluates a signal from a completed bar and enters no earlier than the following bar's open. Position sizing is limited by risk-per-trade and maximum notional. It includes the configured modeled fee and slippage. When stop and target are both touched within a candle, the stop is assumed first.

Returned metrics include ending equity, net P&L, return, maximum drawdown, trade count, win rate, profit factor, trade records and equity curve.

### Backtest model risks

- Spread is not modeled as a dynamic series; the strategy backtest passes a zero spread value to signal evaluation. The reported fee/slippage assumptions do not replace a real bid/ask spread.
- Funding, borrow costs, FX rollover, liquidity impact, latency, queue priority, partial market fills and broker contract mechanics are not fully modeled.
- Intrabar price ordering is unknown from OHLCV; stop-first is the conservative assumption when both stop and target are inside one candle.
- Public FX volume may be missing or tick volume. Because this strategy requires volume confirmation, a feed with absent volume can produce few or no eligible entries.
- Walk-forward windows restart with an independent virtual balance and do not optimize or fit parameters; they are a robustness check, not a forecast.

**Execution evidence:** this audit confirms the backtest code and API/dashboard wiring exist. It does not claim that a genuine Bybit/FX historical run has completed or that any performance metrics have been measured. Do not treat synthetic test fixtures as market results. Run the dashboard backtest controls on the target PC or submit a genuine historical dataset to the API, then retain the returned report with symbol, interval, provider and data range.

## Configuration reference

The authoritative defaults are in `app/config.py` and `.env.example`. The current main values are:

| Setting | Value |
|---|---:|
| Paper balance | $1,000 |
| Per-position simulated notional cap | $250 |
| Daily loss circuit-breaker threshold | 2% |
| Per-entry risk sizing ceiling | 0.25% equity |
| Aggregate portfolio risk ceiling | 0.5% equity |
| Gross exposure ceiling | 1.0× equity |
| Maximum occupied positions | 5 |
| Stop / target / trailing ATR multiples | 1.5 / 2.25 / 1.2 |
| Taker / maker fee assumptions | 6 / 2 bps |
| Market slippage assumption | 2 bps |
| Candle history refresh | 300 seconds |
| Strategy timeframe | 15 minutes |

See [CONFIGURATION.md](CONFIGURATION.md) for every environment variable, provider constraints and installation instructions.

## Findings and closure criteria

### Addressed in this branch

- Corrected Ruff's import-order failure in `app/config.py`.
- Replaced the stale configuration guide that described a $10,000 account, $1,000 notional cap and manual FX defaults.
- Replaced stale operations claims about the database filename, FX provider, candle refresh interval and setup behavior.
- Documented the actual paper execution path, entry gating, risk controls, backtest interfaces and data-model caveats.

### Must pass before merge

- GitHub Actions Ruff, Pytest and SQLite backup/restore checks on the final branch commit.
- PR mergeability and final-head verification.

### Target-machine checks after merge

- Run `scripts/setup_windows.ps1` on the target Windows PC.
- Run `scripts/verify_windows.ps1` for local HTTP endpoint and static asset smoke tests.
- Open the dashboard in a browser and inspect the rendered UI.
- Check public-feed timestamps/freshness and reconnect behavior over a multi-hour run.
- Inspect whether the chosen FX provider returns sufficient completed candles and meaningful volume; do not assume it does.
- Perform a backup/restore check on the actual local paper database.

Hosted Linux CI cannot prove Windows MT5 availability, Yahoo/Bybit feed quality on the target network, long-duration reconnect behavior, or visual browser quality. These checks must be reported as pending until performed on that machine.

## Audit conclusion

The source contains a wired, paper-only monitoring and simulated-execution architecture, a volume/liquidity strategy, persisted paper-account state, risk guardrails and historical/walk-forward backtest interfaces. It is not certified as a production trading system, it has no live order routing, and the strategy has no validated profitability claim. Merge approval should depend on green final CI; local feed and browser verification remain separate follow-up acceptance checks.
