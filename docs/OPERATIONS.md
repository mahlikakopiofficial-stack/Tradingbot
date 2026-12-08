# Operations guide

## First start

1. Clone the repository and enter its directory.
2. Create a Python 3.11+ virtual environment.
3. Install the development dependencies with `pip install -e ".[dev]"`.
4. Copy `.env.example` to `.env`.
5. Keep `PAPER_ONLY=true`. Leave `AUTO_TRADE_ENABLED=true` only if you want the simulator to create simulated positions automatically.
6. Start with `uvicorn app.main:app --host 127.0.0.1 --port 8000`.
7. Open `http://127.0.0.1:8000` and check the feed status.

## Forex data

Forex is not populated by the default manual provider. To use MT5 read-only quotes:
- Install the optional dependency: `pip install -e ".[mt5]"`.
- Set `FX_PROVIDER=mt5` in `.env`.
- Run the MetaTrader 5 desktop terminal on the same computer.
- Confirm the symbols are available in Market Watch. Some brokers append suffixes.
- Restart the MAHLIKA app and verify the feed status before relying on any display.

The adapter initializes MT5 for read-only quote and historical-rate retrieval, then shuts it down. No MT5 order functions are called.

## Persistence and reset

The default SQLite file is `data/mahlika.db`. It stores market snapshots, simulated orders, equity history and serialized runtime state. Keep a backup before manually editing or deleting it. To start a fresh paper account, stop the app and back up then remove the database file; the next start initializes a new account from `INITIAL_EQUITY`.

## Health checks

- `GET /api/health`: service status and feed errors.
- `GET /api/overview`: paper account and exposure.
- `GET /api/automation`: automatic simulator status and events.
- `GET /api/positions`: current paper positions.
- `GET /api/orders`: order audit.
- `GET /api/equity`: account equity history.

A missing FX feed with `FX_PROVIDER=manual` is expected. A missing crypto feed should be treated as a data outage; stale snapshots are rejected for new simulated orders.

## Safe operating defaults

- Keep the host at `127.0.0.1`; do not expose the dashboard to the public internet.
- Keep `PAPER_ONLY=true`.
- Do not add exchange or broker trading credentials.
- Use the backtester and paper account only for learning and software testing.
- Review CI and local test results before relying on any code behaviour.
