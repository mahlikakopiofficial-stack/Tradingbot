# Architecture

```text
Bybit public Spot REST + WebSocket ─┐
                                    ├─> MarketService ─> Latest snapshots
MT5 read-only terminal quotes ──────┘                         │
                                                              v
                                              StrategyEngine / AutoTrader
                                                              │
                                             indicator + risk decision
                                                              │
                                                              v
                                                   PaperBroker only
                                                              │
                                              fees / slippage / mark-to-market
                                                              │
                                                              v
                                             SQLite orders / equity / state
                                                              │
                                                              v
                                                  FastAPI + local dashboard

Historical Bybit / MT5 OHLCV ─> Backtest engine ─> metrics + trade ledger
```

## Boundaries

- Market adapters are read-only.
- The automatic strategy calls only `PaperBroker`.
- Manual order API accepts only the `paper` mode.
- `PaperBroker` rejects execution if `PAPER_ONLY` is false.
- There is no broker order API client, private trading key, exchange signing code or live execution endpoint.
- The web dashboard binds to localhost by default.
- SQLite is the local persistence layer.

## Main modules

- `app/market/`: public market-data adapters and polling orchestration.
- `app/strategies/`: indicators, ensemble and informational signal composition.
- `app/auto_trader.py`: quote-sampled paper automation and exit state.
- `app/risk.py`: exposure, stale-data and daily lockout checks.
- `app/paper.py`: simulated fills, fees, account accounting and persistence.
- `app/backtest.py`: OHLCV historical simulation.
- `app/db.py`: SQLite tables and runtime-state persistence.
- `app/main.py`: FastAPI lifecycle, JSON endpoints and dashboard.
