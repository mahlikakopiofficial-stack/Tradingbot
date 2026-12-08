# MAHLIKA Institutional Trader
Independent crypto + forex market monitoring and paper trading. No connection to other trading bots. Live execution is not implemented.
Includes Bybit public market data, optional read-only MT5 FX quotes, EMA/RSI/MACD/Bollinger/sampled-ATR indicators, ensemble strategy, automatic paper entries and exits, risk limits, SQLite audit, FastAPI dashboard, tests and CI.
Auto entries use EMA 9/21 trend and MACD confirmation with RSI and spread filters. Exits use stop loss, take profit, trailing stop and opposite signals. The five-second sampled ATR is a proxy, not true candle ATR.
Windows setup: install Python 3.11+, create venv, install with pip install -e ".[dev]", copy .env.example to .env, keep PAPER_ONLY=true, run uvicorn app.main:app --reload. MT5 requires the desktop terminal on the same machine and FX_PROVIDER=mt5. See docs/STRATEGIES.md for limitations.


Development note: automatic entries and exits are paper-only and remain under validation. CI status must be green before local setup.
