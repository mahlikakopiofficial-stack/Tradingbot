# Daily Fixed-Range Volume Profile + 5m EMA200 Strategy

**Strategy ID:** `daily_range_volume_profile_ema200_long`  
**Version:** `1.0.0`  
**Primary timeframe:** 5-minute completed candles  
**Direction:** Long-only  
**Execution mode:** Paper simulation only

## Session and profile

The profile resets when the provider's candle timestamp changes to a new calendar date. The current day's completed 5-minute OHLCV candles form the developing daily range. The terminal displays:

- Daily high and low
- Point of Control (POC)
- Value Area High (VAH)
- Value Area Low (VAL)
- Volume-at-price histogram bins

The default profile uses 32 price bins and a 70% value area. Because the available feed is candle OHLCV rather than individual trades, each candle's reported volume is distributed evenly across its high-low range. This is an approximation, not exchange-native volume-at-price. FX volume can be tick volume and is not centralized traded volume. If a provider reports no positive volume, the profile is marked unavailable while EMA200 signals remain independently evaluable.

## Signal rules

1. Calculate EMA 200 from 5-minute closes, using the first 200 closes for the seed.
2. Wait for at least 201 completed 5-minute candles and at least two completed candles in the current daily range.
3. **Enter long:** the prior completed close is at or below its EMA200 and the latest completed close is above its EMA200.
4. **Exit long:** the latest completed close is below EMA200 while EMA200 is falling, or the latest completed candle crosses below EMA200.
5. A bearish signal is exit-only. It cannot open a short position, including on forex.
6. POC/VAH/VAL and daily high/low are displayed as context. They do not currently block or authorize an EMA200 entry.
7. Ignore stale quotes, incomplete candles, duplicate signal candles, missing profile volume, and invalid data. The paper risk engine remains responsible for portfolio limits and protective stop/target handling.

## Backtest model

The historical simulation enters at the next candle open after a completed signal and exits at the next candle open after a bearish signal. It models configured fees, spread and slippage. It is long-only and does not claim that the strategy has a positive edge.

## Validation still required

- Compare 30/90/180-day results across multiple liquid crypto symbols and FX pairs.
- Use broker bid/ask and contract metadata for FX before treating FX simulations as execution-quality.
- Compare the approximate OHLCV profile with trade-level volume-at-price where available.
- Test daily session boundaries against the broker's D1 candle, especially for MT5 feeds.
- Run restart, reconnect, stale-feed and Windows/MT5 smoke tests.

No result from a backtest guarantees future performance.
