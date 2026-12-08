# Strategy modules

- Market making: indicative two-sided quote model around mid using observed spread and a minimum one-basis-point half-spread; not queue-aware.
- Depth imbalance: (bid notional - ask notional) / total depth, only where order-book depth is supplied.
- Trade flow: aggressor buy/sell pressure; currently unavailable until the trade stream is wired.
- VWAP: engine accepts VWAP input; candle aggregation is a follow-on and missing data remains null.
- Volatility: sample standard deviation helper requires timestamp-aligned return observations.
- Statistical arbitrage: spread z-score helper; does not itself establish cointegration or stationarity.
- Composite: mean of available normalized components, clamped to [-1,1]; not calibrated expected return or trading advice.
