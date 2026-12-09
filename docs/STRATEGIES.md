# Strategy and automatic simulation specification

## Primary entry model: volume profile + liquidity sweeps

The automatic paper strategy and historical backtester use the same completed-candle entry framework.

### 1. Volume profile

The default profile uses the previous 100 completed 15-minute candles, 32 price bins and a 70% value area. It reports:
- **POC:** price bin with the largest estimated traded volume.
- **VAH / VAL:** upper and lower boundaries of the 70% value area.
- **HVN / LVN:** local high-volume and low-volume nodes inside the profile.

The current signal candle is excluded from the profile calculation. Candle volume is distributed evenly across each candle's high-low price range. This is a practical OHLCV approximation, not exchange tick-by-tick volume-at-price.

### 2. Liquidity areas

Potential buy-side and sell-side liquidity pools are inferred from confirmed repeated swing highs and lows. A pivot is confirmed only after the configured number of candles to its right have closed. Similar prices are clustered using the configured percentage tolerance.

These zones are estimated from the selected instrument's candle history. They are not a global order book, do not show hidden liquidity, and do not prove that stop orders exist at those prices.

### 3. Entry confirmation

A long candidate requires:
- Price to sweep below a previously identified sell-side liquidity pool and close back above it.
- The current candle to close bullish.
- Price location to agree with the profile (near VAL, in the lower value area, or near an LVN).
- Current candle volume to be at least 1.20 times the previous 20-candle average.
- Spread to be within the configured maximum.

A short candidate uses the mirrored buy-side sweep/rejection conditions, upper value-area context, bearish candle close, volume confirmation and spread filter. Short entries are disabled for crypto Spot. A crypto sell-side setup can only signal an exit from an existing long.

### 4. Entry and exit execution

Signals are evaluated from completed candles only. Automatic paper entries execute from the next fresh quote, not from the candle close that generated the signal. The same completed signal candle cannot trigger a second entry after an exit.

Initial stop and target distances use the completed-candle true-range ATR:
- Initial stop: 1.5 × ATR.
- Target: 2.25 × ATR.
- Trailing stop: 1.2 × ATR.
- Opposite liquidity-sweep signal can close an open position.

The portfolio allocator distributes one capped portfolio risk budget across eligible signals. Per-position notional, gross exposure, stale-data and daily-loss controls remain separate limits. Automatic paper entries remain disabled by default.

## Timeframes and data

Crypto strategy history is fetched from Bybit Spot public OHLCV using the configured interval (default 15 minutes). The adapter excludes the currently forming candle. Forex history is optional and comes from MT5 read-only data on M15, also excluding the forming candle. Forex short simulation is allowed in research mode; crypto simulation remains Spot-only and long-only.

## Historical backtesting

The OHLCV backtester calls the same volume-profile/liquidity strategy using only candles available at each decision point, then simulates execution no earlier than the next candle open. It includes fees, adverse slippage, true-range ATR, stops, targets, trade ledger, equity curve and drawdown. FX backtests may enable short entries; Bybit Spot backtests default to long-only.

If stop and target are both touched in one candle, the backtester assumes the stop executes first. Walk-forward windows are independent out-of-sample paper simulations and do not optimize parameters.

## Research limitations

- The volume profile is estimated from OHLCV ranges, not trade-level volume-at-price.
- Swing high/low clusters are liquidity proxies, not observed stop orders or a full depth heatmap.
- No cross-venue order book aggregation, queue priority, hidden liquidity or market impact is modelled.
- Live automatic entries are paper-only and depend on fresh quote data after a completed-candle signal.
- Forex contract multipliers, broker-specific minimum lots, swap/rollover and margin mechanics are not exhaustively modelled.
- Historical results and indicator confluence are not evidence of profitability or predictive accuracy.
