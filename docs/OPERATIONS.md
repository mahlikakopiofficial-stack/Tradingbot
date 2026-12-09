# Operations guide

## Safe first boot
The project is a local paper-only research simulator. It has no live execution adapter. Defaults bind to localhost, keep paper-only mode enabled and disable automatic entries.

1. Use Python 3.11 or newer and create a virtual environment. On Windows, `scripts/setup_windows.ps1` performs local environment creation, installs development dependencies and runs Ruff/Pytest.
2. Copy `.env.example` to `.env` if the setup script has not already done so.
3. Keep `PAPER_ONLY=true` and `AUTO_TRADE_ENABLED=false`.
4. Start: `uvicorn app.main:app --host 127.0.0.1 --port 8000`.
5. Review `/api/health`, `/api/readiness`, `/api/risk` and `/api/overview`.

Never expose the dashboard publicly or add private broker/exchange credentials. The tracked `.env.example` is a template; the actual local `.env` is intentionally ignored by Git.

## Simulated order lifecycle
Market orders are immediate simulated fills. Non-crossing limit orders are persisted in SQLite runtime state with an expiry. They can be cancelled through `DELETE /api/paper/order/{order_id}`, expire automatically, or fill in partial increments when the read-only order book shows a crossing quote and displayed depth. Each increment is capped to a configured participation fraction of displayed depth. If depth is absent, no resting limit fill is assumed. Each increment creates a simulated fill record linked from the parent order. Open simulated limits are restored after restart.

This is a simplified quote/depth model. It does not model queue priority, hidden liquidity, matching-engine behavior or guaranteed execution, and is not a prediction of real fills.

## Portfolio sizing and risk
The automatic research loop batches fresh market snapshots, calculates eligible signals, allocates one portfolio risk budget, and derives simulated quantity from the ATR stop distance. Per-symbol notional, gross exposure and daily-loss controls remain separate hard limits. This simplified model is not a risk guarantee.

## Portfolio guardrails

The paper broker enforces `MAX_POSITIONS` across open instruments and unfilled resting limits. Automatic sizing applies both `MAX_PORTFOLIO_RISK_FRACTION` and the per-entry `RISK_PER_TRADE` ceiling. A portfolio preview reflects already occupied position and pending-order slots. These are simulator controls, not guarantees about live broker risk.

## Volume-profile and liquidity strategy runtime

The paper automation refreshes completed Bybit OHLCV history on a configurable interval (default 60 seconds) and evaluates it against fresh public quotes. FX uses completed MT5 M15 rates when that optional provider is configured. A missing candle history blocks new strategy entries; open positions continue to be managed by valid quote-based stop/target checks. Signals are not evaluated from the still-forming candle.

## Market data
Crypto data comes from public Bybit Spot market endpoints only. No private endpoints or order credentials are used. FX defaults to `FX_PROVIDER=manual`; no FX quotes are invented. For a USD account, USD-quoted pairs use a 1:1 quote conversion and USD-base pairs such as USDJPY use the reciprocal live pair price. Cross pairs without a direct/inverse conversion source are blocked from paper orders. The conversion is a simplified spot approximation and must be validated against broker/account conventions. MT5 can be evaluated later with the optional dependency on a Windows machine and verified broker symbol mapping. The adapter only reads market data.

The crypto adapter is Bybit Spot only and the simulator treats USDT as USD-equivalent for paper accounting. It blocks crypto short positions and does not simulate margin borrowing, perpetual funding or futures. FX swap/rollover financing and leveraged FX contract mechanics are also not modelled. Do not interpret this as a complete derivatives or leveraged-FX simulator.

## Persistence and recovery
SQLite is stored at `data/mahlika.db`. It stores market snapshots, orders/fills, equity telemetry and runtime state. The maintenance helper can prune old telemetry and create a consistent SQLite backup. Perform a restore drill on the target machine before relying on persistence.

## Required environment checks
- Windows MT5 read-only integration with the actual terminal and symbol suffixes.
- SQLite backup/restore drill on the target computer.
- Multi-hour public-feed reconnect/restart test.
- Browser end-to-end test against a running local server.
- FX account-currency conversion feed and contract metadata before FX-specific sizing research. Missing conversion must remain an explicit block, not an assumed rate.


## Windows setup and local verification

From PowerShell at the repository root, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then ` .\scripts\setup_windows.ps1`, ` .\scripts\verify_windows.ps1`, and finally ` .\scripts\start_windows.ps1`. Open only `http://127.0.0.1:8000`. The setup script prefers Python 3.11, accepts newer Python versions, installs development dependencies, enforces `HOST=127.0.0.1`, `PAPER_ONLY=true`, `AUTO_TRADE_ENABLED=false` and `FX_PROVIDER=manual`, then runs static checks, unit tests and a SQLite backup/restore integrity drill.

Use ` .\scripts\setup_windows.ps1 -WithMt5` only when the local MetaTrader 5 terminal is installed. This installs the optional read-only Python package but does not change `FX_PROVIDER` from `manual`. After the terminal is verified and broker symbol names are confirmed, change only `FX_PROVIDER=mt5` in the local ignored `.env`, restart the local app, and inspect `/api/readiness` and `/api/health`. Do not put MT5 passwords or exchange keys in the project configuration.

The HTTP smoke script checks the health, overview, market, signal, automation, risk, readiness, positions, orders and equity endpoints, plus dashboard HTML/JavaScript assets. It never sends an order. A visual browser inspection and multi-hour feed soak still require the target PC. The readiness endpoint checks every configured market feed and completed-candle history, rather than treating one successful feed as sufficient.