# Historical strategy validation

## Scope

The historical runner uses Yahoo Finance's public crypto chart feed for BTC-USD, ETH-USD and SOL-USD, mapped to the project's BTCUSDT, ETHUSDT and SOLUSDT research labels. It is read-only and runs the existing strategy through the paper backtest engine. Yahoo's USD-quoted series are a cross-venue proxy; they are not Bybit's own execution prices. It does not connect to private endpoints or submit orders.

The current runner uses 30 calendar days of 5-minute BTCUSDT, ETHUSDT and SOLUSDT candles (8,640 completed candles per symbol). Yahoo Finance's 5-minute history is limited to a recent window, so the runner accepts 1–60 days. It refuses to emit a report for empty data, naive or malformed timestamps, duplicate/out-of-order candles, missing bars, gaps, or an unexpected first/last timestamp.

## Cost model

The simulator includes:
- configured taker fee on entry and exit;
- configured market slippage on entry and exit;
- an explicit full-spread assumption (default 10 bps), charged as half-spread on each side;
- risk sizing adjusted for estimated round-trip fees, spread and slippage;
- mark-to-market equity that includes estimated exit-side costs.

The spread is an assumption, not measured historical spread. Yahoo OHLCV does not contain historical bid/ask quotes or order-book depth. A positive result under this model is not proof of executable profitability.

## Current historical strategy: 5-minute structure breakout

The historical runner uses a separate three-swing structure-breakout strategy, not the dashboard's Volume Profile + Liquidity Sweep paper strategy:
- bullish structure requires three successively higher confirmed swing highs and three successively higher confirmed swing lows;
- bearish structure requires three successively lower confirmed swing lows and three successively lower confirmed swing highs;
- a completed candle must close through the latest confirmed swing level;
- EMA200 trend direction and at least 1.2× the prior 20 completed candles' average volume are required;
- pivots use two left and two right candles and cannot be used until the right-side candles have completed;
- spot simulation keeps short entries disabled;
- entry is no earlier than the next candle open, with ATR-based stop, target and trailing-stop simulation.

This is an OHLCV price-structure proxy, not a view of actual resting orders or exchange-wide liquidity. The backtest uses a conservative stop-first rule if a candle touches both stop and target. It does not model historical order-book depth, queue position, market impact, partial fills, outages, funding, or latency. It also does not prove a durable statistical edge.

The dashboard's separate Volume Profile + Liquidity Sweep strategy estimates a volume profile by distributing candle volume across each high-low range and infers liquidity pools from repeated swing highs/lows. These are approximations, not exchange-native volume-at-price or actual resting stop/order data.

The trailing stop is not advanced using the pre-entry signal candle before the first post-entry bar has completed.

## What counts as evidence of an edge

A 30-day report is a smoke test of wiring and historical behavior, not proof of a durable edge. A strategy should not be described as having an edge unless it also passes:
1. a longer history covering different volatility and trend regimes;
2. chronological train/validation/test splits, with parameters frozen before the final holdout;
3. walk-forward evaluation without tuning on the holdout;
4. sensitivity checks for higher spread, fees and slippage;
5. enough closed trades to make the statistics meaningful;
6. positive out-of-sample expectancy after all modeled costs, with drawdown and losing streaks within predefined limits;
7. comparison against simple baselines and a no-trade benchmark.

Do not tune parameters against the same period used to claim performance. Do not interpret a single positive period as a recommendation or prediction.

## Run locally

```powershell
python scripts/backtest_30d.py --days 30 --symbols BTCUSDT,ETHUSDT,SOLUSDT --spread-bps 10
```

The JSON report records the data period, source, per-symbol results, trade list, equity curve and assumed execution costs. The 5-minute Yahoo runner supports at most 60 days and expects 8,640 bars for a complete 30-day window. The market data source must not be misrepresented as Bybit data.


## Previous strategy baseline: Volume Profile + Liquidity Sweep (2026-12-09)

The GitHub Actions run used 2,880 completed 15-minute Yahoo Finance crypto candles per symbol and completed successfully. Each symbol was simulated independently from a $1,000 starting balance. The assumed costs were 10 bps full spread, 6 bps taker fee per side, and 2 bps slippage per side.

| Symbol proxy | Bars | Trades | Net P&L | Return | Win rate | Max drawdown | Profit factor |
|---|---:|---:|---:|---:|---:|---:|---:|
| BTC-USD (BTCUSDT label) | 2,880 | 39 | -$15.05 | -1.5047% | 28.21% | 2.0570% | 0.5514 |
| ETH-USD (ETHUSDT label) | 2,880 | 37 | -$38.48 | -3.8482% | 16.22% | 3.8482% | 0.1340 |
| SOL-USD (SOLUSDT label) | 2,880 | 35 | -$24.45 | -2.4454% | 22.86% | 2.5686% | 0.4072 |

**Interpretation:** this sample did not demonstrate a positive edge after the modeled costs. All three independent simulations lost money, and each profit factor was below 1. Do not describe the strategy as profitable or ready for live use. A longer, pre-registered out-of-sample and walk-forward evaluation would be required before drawing broader conclusions.

The initial Bybit request from the GitHub-hosted runner returned HTTP 403. Bybit's official API documentation states that US and Mainland China IP addresses are restricted; the run therefore used Yahoo's public USD-quoted crypto series rather than attempting to evade that restriction. This is a cross-venue proxy and must not be represented as Bybit-native execution data.


## EMA20 + VWAP + Volume Profile strategy (2026-12-09)

The latest 30-day paper run uses the simplified strategy requested for research:
- EMA 20 on close, HLC3 (typical/average price), and open.
- Crypto session VWAP reset at 00:00 UTC.
- Rolling Volume Profile over the prior 96 completed 15-minute candles, with 24 bins and a 70% value area. The signal candle is excluded from the profile.
- Long signal: all three EMA values slope upward, the signal candle tests the EMA/VWAP area and closes above all three EMAs and VWAP, and price is between POC and the upper value area (with a small ATR allowance).
- Short signal: the inverse conditions. The crypto Spot backtest has short entries disabled.
- Paper execution: next-candle open, existing ATR stop/target/trailing rules, stop-first assumption if both stop and target are touched.

### Observed 30-day paper results

The run used 2,880 completed 15-minute candles per symbol from Yahoo Finance's public USD-quoted crypto history. Each symbol was an independent $1,000 paper simulation. Costs were assumed at 10 bps full spread, 6 bps taker fee per side, and 2 bps slippage per side.

| Symbol proxy | Bars | Trades | Net P&L | Return | Win rate | Max drawdown | Profit factor |
|---|---:|---:|---:|---:|---:|---:|---:|
| BTC-USD (BTCUSDT label) | 2,880 | 75 | -$68.83 | -6.8834% | 12.00% | 7.1681% | 0.1758 |
| ETH-USD (ETHUSDT label) | 2,880 | 74 | -$57.86 | -5.7864% | 17.57% | 6.2288% | 0.2921 |
| SOL-USD (SOLUSDT label) | 2,880 | 72 | -$32.90 | -3.2905% | 27.78% | 3.6536% | 0.5672 |

**Interpretation:** this specific 30-day sample was negative on all three symbols after modeled costs. The strategy did not demonstrate a positive edge in this test. This is not a forecast and should not be used as a basis for real-money trading.

### Data limitations

- Yahoo Finance USD-quoted candles are a cross-venue proxy, not Bybit-native prices or historical bid/ask quotes.
- Volume Profile is estimated by distributing each candle's reported volume evenly across its high-low range; it is not true trade-level volume-at-price.
- VWAP uses the crypto UTC calendar day as its reset session. Different session anchors may change results.
- A 30-day test is a small sample. Longer, untouched out-of-sample and walk-forward tests are needed before drawing broader conclusions.


## EMA59/EMA200 + RSI + volume strategy (new paper research candidate)

The candidate uses a fresh EMA59/EMA200 cross on a completed 5-minute candle, Wilder RSI(14) confirmation, and signal-candle volume at least 1.20× the previous 20-candle mean. Long RSI band: 52–70. Short RSI band: 30–48. Entries are simulated at the next candle open. Crypto Spot runs remain long-only; an opposite bearish signal may close an existing long. The existing 1.5× ATR stop, 2.25× ATR target, 1.2× ATR trailing stop, modeled costs and stop-first assumption are retained.

The new historical workflow runs this candidate on the same 30-day BTC-USD, ETH-USD and SOL-USD Yahoo public 5-minute proxy data, with $1,000 independent paper equity per symbol and the existing cost assumptions. The report must be reviewed for trade count, net return after costs, drawdown and profit factor. No profitability claim should be made from a single 30-day sample. The dashboard's active Volume Profile + Liquidity Sweep strategy and the three-swing structure-breakout baseline remain separate and unchanged.


### Observed 30-day EMA59/EMA200 paper results — 2026-12-09

The final validated 30-day run used 8,640 completed 5-minute candles per symbol from Yahoo Finance public USD-quoted crypto OHLCV. Each symbol was an independent $1,000 paper simulation. Assumed costs: 10 bps full spread, 6 bps fee per side and 2 bps slippage per side.

| Symbol proxy | Trades | Net P&L | Return | Win rate | Max drawdown | Profit factor |
|---|---:|---:|---:|---:|---:|---:|
| BTC-USD (BTCUSDT label) | 4 | -$3.68 | -0.3679% | 0.00% | 0.3679% | 0.0000 |
| ETH-USD (ETHUSDT label) | 5 | -$2.31 | -0.2309% | 20.00% | 0.2309% | 0.2529 |
| SOL-USD (SOLUSDT label) | 3 | -$1.52 | -0.1518% | 33.33% | 0.2905% | 0.4783 |

All three samples were negative after modeled costs, with only 3–5 trades per symbol. This sample does not demonstrate a positive edge and is far too small to infer reliable performance. Yahoo USD-quoted candles are cross-venue proxies rather than Bybit execution data; historical bid/ask spreads are unavailable and costs are assumptions. The candidate remains an unactivated research strategy. Do not interpret the result as a forecast or real-money recommendation.
