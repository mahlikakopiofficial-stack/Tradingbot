# 30-Day EMA200 Strategy Backtest

**Run date:** 2026-12-10  
**Strategy:** Daily fixed-range Volume Profile + 5m EMA200, long-only  
**Mode:** Historical paper simulation  
**Source:** Yahoo Finance public crypto OHLCV, USD-quoted proxy  
**Bars per symbol:** 8,640 (30 days of 5-minute bars)  
**Initial paper equity:** USD 1,000 per symbol, simulated independently  
**Modeled costs:** 10 bps spread, 6 bps fee per side, 2 bps slippage per side

## Results

| Symbol | Trades | Net P&L | Return | Win rate | Max drawdown | Profit factor |
|---|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 130 | -$103.40 | -10.3397% | 7.69% | 11.5691% | 0.3222 |
| ETHUSDT | 164 | -$138.69 | -13.8690% | 6.71% | 14.3573% | 0.2823 |
| SOLUSDT | 144 | -$111.63 | -11.1628% | 10.42% | 11.2965% | 0.2888 |

## Interpretation

The strategy was unprofitable on all three tested symbols in this 30-day sample. Profit factors were below 1 and drawdowns were material. These results do **not** support claiming that the strategy has a positive edge. Automatic paper entries should remain disabled while the strategy is reviewed and tested on additional out-of-sample periods.

## Limitations

- Yahoo USD-quoted prices are a cross-venue proxy, not Bybit execution prices.
- Spread, fees and slippage are fixed assumptions; actual costs vary by venue and market conditions.
- The daily volume profile is approximate OHLCV volume-at-price, not trade-level volume-at-price.
- FX results are not covered by this crypto backtest; public FX volume can be tick volume.
- Each symbol is an independent USD 1,000 simulation, not one combined portfolio.
- Historical performance does not predict future results.
