# MAHLIKA Tradingbot — website and bot gap audit

**Audit date:** 2026-12-10  
**Audited base:** `main` at `2af8a59aa40d7821c0af11f89de71e9ec06db7491c9526fa0f12593f840635a1`  
**Development branch:** `feat/institutional-dashboard-completion`

## Executive assessment

The repository is a working local market-monitoring and paper-simulation foundation. It is not a live trading system, a public hosted SaaS, or a strategy with demonstrated positive expectancy. The dashboard has been upgraded on the development branch with an instrument chart and the new daily-profile/5m EMA200 strategy. The project is still not a public hosted SaaS or a strategy with demonstrated positive expectancy.

## Implemented in this development branch

- Reworked the dashboard into a responsive institutional-style research terminal.
- Added account metric cards, market table, multi-timeframe coverage, strategy eligibility, risk summary, positions, automation events and recent paper orders.
- Added an equity-history line visualization using the existing `GET /api/equity` endpoint.
- Added readiness and service diagnostics using existing health, readiness and risk endpoints.
- Retained historical backtest controls for Bybit, public FX, MT5 and supplied OHLCV.
- Retained manual order submission as paper-only.
- No changes to live order routing, exchange credentials, broker permissions, the separate EMA-BAND bot or its repository.

## Existing bot capabilities confirmed from source

- Public Bybit Spot market data and order-book stream.
- Optional read-only MT5 adapter.
- Public Yahoo FX indicative quotes and history.
- Daily fixed-range Volume Profile (POC/VAH/VAL/daily high/low) displayed with a 5m EMA200 long-only cross strategy.
- Automated simulated entry/exit controller, disabled by default.
- ATR-based stop, target and trailing management.
- SQLite account, order, risk and equity persistence.
- Risk sizing, gross exposure, max-position and daily loss controls.
- Historical OHLCV backtesting and sequential walk-forward endpoint routed through the same daily-profile EMA200 strategy.
- Timeframe history collection for 1m, 5m, 15m, 30m, 1h, 4h, 1d and 1w.

## Priority gaps before calling the bot complete

### P0 — correctness and data quality

1. Add a verified executable bid/ask FX provider and broker-specific symbol/contract metadata before enabling FX paper orders.
2. Improve historical backtest cost modeling: dynamic spread, FX rollover, crypto funding only if derivatives are ever in scope, realistic session liquidity, and conservative fill assumptions.
3. Ensure dashboard signals, automated paper entries and each research runner clearly identify their strategy version and timeframe.
4. Add deterministic end-to-end tests that prove the dashboard's signal, the automation controller and historical runner cannot silently diverge.
5. Verify stop/target behavior through gaps, stale quotes, missing candles, restart recovery and partial/pending fills.

### P1 — strategy research

1. Multi-timeframe confirmation is not currently part of the active entry gate. Histories are collected, but 15m is the primary strategy input.
2. The 5m structure-breakout runner and the 15m Volume Profile + Liquidity Sweep engine are separate strategies.
3. EMA59/EMA200 research is in a separate open PR and is not the active dashboard strategy.
4. EMA/VWAP and ensemble modules exist but are not the active AutoTrader strategy.
5. Add a transparent strategy registry and per-strategy metrics before adding a selector.
6. Expand out-of-sample tests across symbols, regimes and longer periods; report trade count and confidence limitations alongside profit factor and drawdown. Avoid tuning on the same holdout data.

### P1 — website and operator workflow

1. The current application is intentionally loopback-only and local. A public-facing hosted deployment is not included and should not be created by exposing this trading dashboard directly.
2. Add browser-level end-to-end tests and accessibility checks.
3. A basic 5m instrument detail chart with candles, EMA200 and daily profile levels/histogram is implemented; persistent signal history remains missing.
4. Add a searchable event/audit log with timestamps, data source and strategy version.
5. Add explicit export of backtest reports and paper ledger.
6. Add clear stale-feed, incomplete-candle, FX-entry-blocked and risk-lock states.
7. Add authentication and tenant isolation only if a separate SaaS architecture is designed; do not expose the local API to the public internet.

### P2 — operations

1. Run the Windows setup and browser smoke test on the actual target PC.
2. Verify MT5 installation, terminal login, symbol suffixes and read-only history.
3. Perform multi-hour reconnect and restart soak tests.
4. Perform backup/restore against the target database.
5. Add monitoring for API latency, provider rate limits and data gaps.

## Strategy evidence and caution

The repository's open EMA59/EMA200 PR records 30-day 5m proxy results of:
- BTC-USD: 4 trades, net -0.3679%, profit factor 0.0000.
- ETH-USD: 5 trades, net -0.2309%, profit factor 0.2529.
- SOL-USD: 3 trades, net -0.1518%, profit factor 0.4783.

These are small samples from Yahoo Finance USD-quoted proxies, not exchange execution data. They do not establish a profitable edge. The EMA59/EMA200 strategy remains research-only and must not be promoted based on these results.

The main branch's latest CI run before this development branch was successful. That is evidence of unit/static checks only, not target-machine, browser, feed or profitability validation.

## Safety invariants

- `PAPER_ONLY=true` remains mandatory.
- `HOST=127.0.0.1` remains mandatory.
- `AUTO_TRADE_ENABLED=false` remains the default.
- No live order-routing adapter or exchange/broker trading credentials are introduced.
- The Tradingbot remains separate from the EMA-BAND bot and its service/repository.
- No real-money or live-trading activation is part of this development work.

## Completion criteria

Do not call the project production-ready until:
- CI passes on the final branch head.
- Browser-level tests pass against the updated dashboard.
- Windows and MT5 checks are completed on the target PC.
- Market-feed recovery and persistence soak tests pass.
- Backtest and walk-forward reports have adequate sample sizes and disclose all assumptions.
- Strategy results are independently reproducible and do not depend on look-ahead or data leakage.

A complete software build and a profitable trading strategy are separate milestones.
