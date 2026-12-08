# MAHLIKA Institutional Trader

Independent crypto + FX market monitoring and paper-execution research platform. Live orders are not implemented.

## Scope
- Public Bybit spot data (order-book snapshots and WebSocket depth)
- Optional read-only MetaTrader 5 quote adapter for FX
- Strategy research: market-making quote model, depth imbalance, trade pressure, VWAP, volatility and pairs z-score modules
- Simulated market/limit order execution with fees and slippage
- Risk gates, SQLite history, FastAPI API and browser dashboard
- Tests and GitHub Actions CI

## Safety
This repository is independent of EMA-BAND and forex-research. It contains no private exchange client or live order function. All orders are paper-only. FX is decentralized; broker depth is not a consolidated market-wide order book. Missing data is reported as unavailable, never invented.

## Windows quick start
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -e ".[dev]"
Copy-Item .env.example .env
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000. Optional MT5 support: `pip install -e ".[mt5]"`, set `FX_PROVIDER=mt5`, and keep the terminal open on a demo account. The adapter reads data only.

## API
`/api/health`, `/api/overview`, `/api/markets`, `/api/signals`, `/api/orders`, `/api/positions`, `/api/equity`, and `POST /api/paper/order`.

Run tests with `pytest`. See `docs/` for architecture, strategy definitions and configuration.
