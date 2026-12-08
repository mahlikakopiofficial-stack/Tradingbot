# Architecture

Public venue/broker adapters -> normalized market snapshots -> SQLite -> strategy analytics -> risk gates -> paper broker -> FastAPI -> browser dashboard.

## Hard safety boundaries
- No private exchange API client, API-key storage or live order endpoint.
- MT5 adapter reads quotes only; it does not call order_send.
- FX depth is broker-specific, not a consolidated market-wide book.
- Pair analysis is research-only pending cointegration, stability and cost validation.

## MVP gaps before unattended runtime
Paper account positions and cash are in memory and reset on restart although the order/equity audit data persists. Add ledger replay, stale timestamp enforcement, trade stream aggregation, historical candle/VWAP aggregation and full test execution before unattended use.
