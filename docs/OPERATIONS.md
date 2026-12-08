# Operations guide

## Project status and safe first boot

The application is a local research and paper-simulation project. It has no live execution adapter. Its safe defaults bind to localhost, keep paper-only mode enabled, and disable automatic paper entries until a later explicit configuration review.

1. Clone the repository and create a Python 3.11+ virtual environment.
2. Install dependencies with `pip install -e ".[dev]"`.
3. Copy `.env.example` to `.env`.
4. Keep `PAPER_ONLY=true` and `AUTO_TRADE_ENABLED=false`.
5. Start with `uvicorn app.main:app --host 127.0.0.1 --port 8000`.
6. Review `/api/health`, `/api/readiness`, `/api/risk`, and `/api/overview` before any later configuration decision.

Do not expose the dashboard to the public internet. Do not add exchange/broker order credentials. No live orders are supported.

## Portfolio sizing flow

The automatic paper research loop samples fresh snapshots as a batch. It stores asset-scoped quote histories, computes the ensemble signal for each market, allocates a total portfolio risk budget across eligible signals, and sizes simulated units from allocated risk divided by the ATR-based stop distance. Each candidate is additionally capped by the per-symbol notional limit and then checked by the broker's gross exposure and daily-loss controls. This is a simplified paper model and is not a risk guarantee.

The allocator's identity is the pair `(asset_class, symbol)`, so equal ticker strings in crypto and forex remain distinct. Batch allocation matters: processing every symbol as an isolated allocation would incorrectly reuse the entire portfolio budget for each symbol.

## Crypto market data

Bybit public Spot order-book, trades, quotes and historical candles are read-only. Public market data does not require an API key. The simulator must not be extended with private order endpoints.

## Forex data

Forex is optional. The default provider is manual and does not populate live FX quotes. To evaluate the read-only MT5 adapter later:
- Install `pip install -e ".[mt5]"`.
- Select the MT5 provider in a later configuration session.
- Run a local desktop terminal and verify broker symbol names/suffixes.
- Confirm the adapter only retrieves symbols, ticks and rates; do not enable broker order features.

A Windows MT5 integration check cannot be certified from hosted CI alone.

## Persistence and recovery

The default SQLite file is `data/mahlika.db`. It stores market snapshots, simulated order history, equity telemetry and serialized runtime state. Back up the database before manual modifications. The maintenance helper can prune old snapshots/equity telemetry and use SQLite's backup API, but the target-machine restore drill remains a required external verification.

## Health and readiness checks

- `GET /api/health`: feed errors and stale market keys.
- `GET /api/readiness`: feed state and external setup checks.
- `GET /api/risk`: daily lockout and portfolio limits.
- `GET /api/overview`: simulated account/equity/exposure.
- `GET /api/automation`: automatic paper simulator status.
- `GET /api/positions`, `GET /api/orders`, `GET /api/equity`: simulated audit history.

## Still environment-dependent

Before calling the project operationally ready, complete all of these on the intended computer:
- Windows MT5 read-only integration test with actual broker symbol mappings.
- SQLite backup, delete/copy-to-isolated-location and restore verification.
- Multi-hour reconnect/restart test against live public feeds.
- Browser end-to-end test against a running local FastAPI server.
- Confirm actual FX quote-to-account currency conversions and any instrument metadata needed for research.

These are not configuration shortcuts; they are required verification tasks. CI unit tests do not prove them.
