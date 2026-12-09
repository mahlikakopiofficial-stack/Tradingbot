# Project completion and readiness audit

Updated: 2026-12-08

## Implemented in the repository

- Read-only public Bybit Spot market snapshots, reconstructed order-book updates and completed-candle history.
- Read-only MetaTrader 5 quote and historical-rate adapter; adapter calls run off the asyncio event loop.
- Indicator/ensemble research signals, historical backtesting and sequential walk-forward evaluation.
- Paper account with persisted positions, fees, simulated slippage, equity history and risk lockouts.
- Cross-asset namespaced position identity so equal crypto/FX symbols cannot collide.
- Batch portfolio risk allocation wired into automatic paper sizing.
- Automatic paper entries are disabled by default and can only submit simulated orders.
- Persistent resting paper limit orders with expiry, cancellation, restart persistence and depth-capped partial fills.
- Simulated resting fills use the current executable quote and maker-fee assumption. This is an approximation, not queue simulation.
- FX quote-to-account conversion for USD-quoted and USD-base pairs; unsupported cross pairs without a supplied conversion are blocked.
- Crypto scope is Bybit Spot and long-only, with USDT treated as USD-equivalent for paper accounting. Borrowing, margin shorts, perpetual funding and derivatives are deliberately not represented. FX swap/rollover financing and leveraged contract mechanics are also not modelled.
- SQLite backup utility plus automated backup/restore regression coverage.
- Health, risk, readiness, portfolio, automation, orders and positions APIs.
- Windows setup script creates a local virtual environment, copies .env.example to .env only if missing, installs dev dependencies and runs checks.

## Configuration files

- .env.example is tracked and contains safe non-secret defaults.
- The local .env file is ignored by Git and should be created by copying the example. The setup script does this without overwriting an existing local file.
- PAPER_ONLY=true and AUTO_TRADE_ENABLED=false are the safe defaults.
- No exchange or broker credentials are required or supported for order execution.

## Volume-profile strategy completion

- The primary entry strategy now uses completed-candle volume profile: POC, 70% value area (VAH/VAL), HVNs and LVNs.
- Liquidity zones are inferred from clustered confirmed swing highs/lows; entries require a sweep/reclaim or rejection, profile confluence, volume confirmation and spread acceptance.
- Auto paper trading consumes refreshed closed-candle history, and historical backtests use the same strategy at each historical decision point.
- Duplicate entries from the same signal candle are blocked.
- Crypto Spot sell signals are exit-only; the simulator cannot open crypto short positions. FX short research remains available through the MT5 backtest path.
- Volume profile is estimated by distributing candle volume across the candle's high-low range. Liquidity levels are proxies rather than observed exchange stop orders.

## Risk-cap follow-up

- The paper broker enforces the maximum number of unique open instruments, counting resting and partially filled simulated limit orders as occupied slots.
- Existing instrument exposure can be reduced or closed at the position cap.
- Automatic allocation respects both the aggregate portfolio risk ceiling and the configured per-entry risk ceiling.
- Portfolio previews exclude already occupied instruments and use remaining available slots.

## Explicit model limitations

- The limit fill model does not simulate queue priority, hidden liquidity, venue matching engines, or guaranteed fills.
- Market orders use simplified spread/slippage assumptions and do not guarantee realistic execution under thin liquidity.
- The crypto model is Spot-only, long-only; it does not model borrow, margin, funding, perpetual swaps or futures.
- FX conversion is supported for pairs quoted in the account currency or with the account currency as base; other crosses need an independently supplied conversion rate.
- Broker-specific contract sizes, minimum lots and tick-size rules are not yet exhaustively mapped.
- Strategy indicators are research signals, not evidence of profitability.

## External validation still required

These tasks cannot be honestly certified by hosted Linux unit tests alone:

1. Run scripts/setup_windows.ps1 on the target Windows PC.
2. Verify MT5 is installed and logged into a demo environment, then test actual broker symbol names/suffixes and read-only quotes/history.
3. Run a multi-hour feed/reconnect/restart soak test on the target PC.
4. Open the dashboard in a real browser and perform an end-to-end interaction check.
5. Perform a backup/restore drill against the actual target database file.
6. Confirm any FX account currency and cross-rate conversion inputs before enabling FX paper research.

## Safe configuration workflow

1. Complete the Windows setup and review /api/readiness, /api/health and /api/risk.
2. Keep automatic entries disabled while verifying data and accounting.
3. Run historical and walk-forward research using completed candles.
4. Review simulator behavior and model limitations before any later configuration decisions.

This repository is a local educational paper simulator, not a live trading system. No live order execution is implemented.


## Windows configuration and verification tooling follow-up

- Added safe Windows setup, launcher and HTTP smoke-test scripts.
- Setup accepts Python 3.11+ (prefers 3.11), preserves unrelated local .env values and enforces loopback-only, paper-only, automatic-entry-disabled and manual-FX defaults.
- Added a local SQLite integrity and backup/restore drill that writes only to a temporary restore file and does not replace the user's database.
- Readiness now checks all configured quote feeds and completed-candle history and ignores intentionally unconfigured FX when `FX_PROVIDER=manual`.
- Runtime configuration rejects public host binding, disabling paper-only mode, unsupported FX provider values and invalid risk bounds.

## Still requires the user's target Windows PC

Run `scripts/setup_windows.ps1`, then `scripts/verify_windows.ps1`, and inspect the dashboard in a browser using `scripts/start_windows.ps1`. Public FX feed availability/freshness, Yahoo rate limits, multi-hour reconnect soak and visual browser review cannot be certified by hosted CI. MT5 terminal checks apply only if that optional provider is selected. The project must remain paper-only; no live exchange order pathway is implemented.

## Fresh $1,000 paper profile and public FX / timeframe implementation

- The new profile uses `data/mahlika-paper-1000.db`, separate from the legacy `data/mahlika.db` file.
- The paper broker seeds its starting balance and first equity record only when the selected database has no paper-broker state; subsequent restarts load persisted state.
- Defaults are $1,000 initial paper equity, public FX data, both asset classes, 15m primary strategy interval and configured 1m/5m/15m/30m/1h/4h/1d/1w histories.
- Bybit crypto history is collected for each configured interval. Public FX uses an unofficial Yahoo Finance chart adapter with explicit symbol mapping; quote is indicative last-price data, not a guaranteed executable bid/ask.
- Yahoo FX volume can be absent or tick volume and is not centralized traded volume. Four-hour FX candles are aggregated from hourly bars. External availability, rate limits and freshness require target-machine verification.
- The 15m series remains the primary strategy input. Other timeframes are collected and exposed through `/api/timeframes`; multi-timeframe confirmation logic is a later research stage, not claimed as implemented.
- Windows setup enforces the isolated DB path, $1,000 profile, public FX provider and selected timeframe list while keeping automatic entries disabled.


- The current public Yahoo FX adapter supplies indicative last-price quotes without a verifiable bid/ask. FX is therefore monitor/history/backtest-only in this profile: dashboard signals are marked entry-ineligible and the paper broker rejects FX orders until a read-only source with real bid/ask quotes is configured.
