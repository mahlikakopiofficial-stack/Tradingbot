# Configuration

Copy .env.example to .env.

| Setting | Default | Purpose |
|---|---:|---|
| PAPER_ONLY | true | Mandatory paper-only lock |
| INITIAL_EQUITY | 10000 | Starting virtual cash |
| MAX_DAILY_LOSS | 0.02 | Daily loss circuit breaker |
| MAX_GROSS_EXPOSURE | 1.0 | Gross notional/equity ceiling |
| MAX_POSITION_NOTIONAL | 1000 | Maximum single order notional |
| TAKER_FEE_BPS | 6 | Simulated taker fee |
| MAKER_FEE_BPS | 2 | Simulated maker fee |
| SIM_SLIPPAGE_BPS | 2 | Market fill slippage |
| CRYPTO_SYMBOLS | BTCUSDT,ETHUSDT,SOLUSDT | Bybit spot symbols |
| FX_PROVIDER | manual | Set mt5 for broker quotes |

Install optional MT5 integration using pip install -e '.[mt5]'; run MetaTrader 5 on the same Windows machine and authenticate to a demo account. FX order-book depth may be unavailable. Missing sources are reported as errors.
