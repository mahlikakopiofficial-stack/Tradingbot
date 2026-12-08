# Paper risk and accounting model

## Entry controls

For an order that increases a symbol's absolute exposure, the simulator checks:
- Market snapshot age (maximum 20 seconds).
- Positive, valid market price and positive order quantity.
- Incremental notional against the account gross-exposure limit.
- Projected per-symbol notional against the configured maximum.
- Daily equity drawdown lockout.
- The hard paper-only configuration boundary.

Default risk budget is 0.25% of current simulated equity per automatic entry. Position size is capped by both stop distance and the maximum per-symbol notional. Gross exposure defaults to no more than 1.0 times simulated equity.

## Exit priority

Risk lockout blocks new exposure but does not block reducing or closing an existing paper position. This prevents a daily loss lockout from trapping a simulated position. Stop, target and opposite-signal exits are recorded with their actual reason.

## Accounting

Market buys are filled at ask and sells at bid when available, then adverse simulated slippage is applied to market orders. Fees are charged using configured maker/taker basis points. Cash, net quantity, average entry price, mark price, realized P&L and equity are stored. Equity is cash plus marked position value.

The account and risk state are persisted in SQLite. The system restores them on restart.

## What this does not guarantee

This is a simplified simulator, not a broker statement or margin engine. It does not model all contract multipliers, liquidation rules, funding, borrow costs, FX swaps, margin calls, partial fills or market impact. Simulated stops can differ materially from real fills. Limits are not guarantees of maximum loss.
