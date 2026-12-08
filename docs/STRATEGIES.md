# Strategy and automatic simulation specification

## Live quote-sampled paper strategy

The automatic paper engine samples the latest quote approximately every five seconds. It requires 35 distinct, fresh quote observations per symbol before considering an entry.

Indicators:
- EMA 9 and EMA 21 for trend direction.
- RSI 14 as an entry filter.
- MACD 12/26/9 histogram for momentum direction.
- Bollinger Bands 20/2 for an outer-band context vote.
- ATR proxy: average absolute change in sampled mid-prices, not candle true-range ATR.

Composite score:
- 50% EMA direction.
- 35% MACD histogram direction.
- 15% outer-band mean-reversion vote.

A buy candidate requires score at least +0.65 and RSI between 48 and 72. A sell candidate requires score at most -0.65 and RSI between 28 and 52. Entries are blocked when spread exceeds the configured maximum (25 bps by default).

Exits:
- Initial stop: 1.5 × sampled ATR proxy.
- Target: 2.25 × sampled ATR proxy.
- Trailing stop: 1.2 × sampled ATR proxy.
- Opposite qualifying signal.

The engine maintains one net position per symbol. Positions, account cash, risk state, sampled history and recent events are persisted to SQLite.

## Other research signals

Order-book imbalance, trade pressure, VWAP edge, realized volatility and pairs z-score helpers are available as research inputs. The order-book and trade-flow components are not yet calibrated as a full execution model. Indicative bid/ask calculations are not a queue-aware market-making simulator.

## Historical OHLCV backtester

The backtester uses completed candles, true-range ATR and next-bar entry execution. It includes simulated fees and adverse slippage. If both stop and target are touched in one candle, it assumes the stop executes first. See `BACKTESTING.md`.

## Important limitations

- The live automatic engine still uses sampled quotes rather than candle indicators.
- Historical backtests are single-symbol and do not model spread changes, funding, borrow costs, liquidity, market impact, queue priority, latency or partial fills.
- FX contract sizing and broker-specific trading costs are not modeled.
- Statistical arbitrage is not integrated into the automatic strategy.
- The project has no live trading adapter and must remain paper-only.
- These rules are engineering hypotheses, not validated profitable strategies.
