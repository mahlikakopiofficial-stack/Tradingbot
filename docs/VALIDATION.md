# Validation checklist

## Automated checks

The CI workflow runs:
1. Python 3.11 setup.
2. Editable installation with development dependencies.
3. Ruff static checks over `app` and `tests`.
4. Pytest suite.

Local equivalent:

```bash
ruff check app tests
pytest -q
```

## Covered areas

- Indicator calculation and strategy warm-up.
- Backtest input validation, OHLC consistency and metrics shape.
- Paper account persistence across broker reconstruction.
- Position close behaviour while risk lockout is active.
- Stale data, per-position notional and explicit risk lockout checks.

## Still requiring deeper validation

- Multi-symbol concurrency and reconnect behaviour under prolonged outages.
- Full broker-specific MT5 symbol and candle compatibility.
- Statistical-arbitrage cointegration and out-of-sample validation.
- Market impact, queue position, partial fills and spread-aware historical fills.
- Long-duration soak testing and SQLite backup/restore drills.
- Independent review of all risk assumptions.

Do not describe the system as production-grade or profitable unless these checks have been completed and independently reviewed.
