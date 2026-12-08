# Strategy and automatic trading specification
The automated MVP samples quote mid-prices every five seconds; these are not OHLC candles.
Indicators: EMA 9/21 trend, RSI 14, MACD 12/26/9 momentum, Bollinger 20/2 context and sampled ATR proxy (14 absolute quote changes).
Composite score: 50% EMA direction, 35% MACD direction, 15% outer-band mean-reversion vote.
Long: score >= 0.65 and RSI 48-72. Short: score <= -0.65 and RSI 28-52. Entries are blocked when spread exceeds 25 bps.
Automatic exits: stop at 1.5x sampled ATR proxy, target at 2.25x, trailing stop at 1.2x, or opposite signal. One position per symbol.
Other research modules include order-book imbalance, trade pressure, indicative two-sided quotes, VWAP helper, realized volatility helper and pairs z-score.
Limitations: no candle-based ATR, historical backtest, cointegration validation, queue-position model, calibrated fill model or account-state replay. These are research hypotheses, not validated profitable strategies. No live execution is implemented.
