import argparse
import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.backtest import run_backtest
from app.config import get_settings
from app.market.yahoo_crypto import YahooCryptoPublic


def _range(days, interval_minutes=15):
    now_seconds = int(datetime.now(UTC).timestamp())
    step = interval_minutes * 60
    last_completed_start = (now_seconds // step) * step - step
    end = datetime.fromtimestamp(last_completed_start, tz=UTC)
    start = end - timedelta(days=days) + timedelta(seconds=step)
    return start, end


async def _run(days, symbols, spread_bps):
    settings = get_settings()
    adapter = YahooCryptoPublic()
    start, end = _range(days)
    expected_step = 15 * 60
    results = {}
    for symbol in symbols:
        candles = await adapter.candles_range(
            symbol=symbol, interval="15", start=start, end=end
        )
        timestamps = [
            datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00"))
            for item in candles
        ]
        gaps = [
            {
                "after": timestamps[index - 1].isoformat(),
                "before": timestamps[index].isoformat(),
                "minutes": int((timestamps[index] - timestamps[index - 1]).total_seconds() / 60),
            }
            for index in range(1, len(timestamps))
            if (timestamps[index] - timestamps[index - 1]).total_seconds() != expected_step
        ]
        expected_bars = days * 24 * 4
        if (
            len(candles) != expected_bars
            or gaps
            or timestamps[0] != start
            or timestamps[-1] != end
        ):
            raise RuntimeError(
                f"{symbol}: refusing an incomplete backtest; "
                f"expected {expected_bars} bars, received {len(candles)}, "
                f"gaps={len(gaps)}."
            )
        report = run_backtest(
            candles,
            initial_equity=settings.initial_equity,
            risk_per_trade=settings.risk_per_trade,
            max_position_notional=settings.max_position_notional,
            fee_bps=settings.taker_fee_bps,
            slippage_bps=settings.sim_slippage_bps,
            spread_bps=spread_bps,
            stop_atr_multiple=settings.stop_atr_multiple,
            target_atr_multiple=settings.target_atr_multiple,
            trailing_atr_multiple=settings.trailing_atr_multiple,
            allow_short=False,
        )
        report.update({
            "symbol": symbol,
            "timeframe": "15m",
            "requested_days": days,
            "data_start": timestamps[0].isoformat(),
            "data_end": timestamps[-1].isoformat(),
            "missing_candle_gaps": len(gaps),
            "data_source": "Yahoo Finance public crypto OHLCV (USD-quoted proxy)",
            "spread_assumption_bps": spread_bps,
        })
        results[symbol] = report
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "paper_only": True,
        "strategy": "volume_profile_liquidity_sweep",
        "timeframe": "15m",
        "days": days,
        "initial_equity_per_symbol_usd": settings.initial_equity,
        "symbols": results,
        "note": (
            "Independent per-symbol simulations; not a combined portfolio. "
            "Yahoo USD-quoted prices are a cross-venue proxy, not Bybit execution prices. "
            "Spread, fees and slippage are assumptions. Results are historical "
            "simulation only and do not predict future performance."
        ),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Run a paper-only Yahoo Finance crypto 15m historical backtest."
    )
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT")
    parser.add_argument("--spread-bps", type=float, default=10.0)
    parser.add_argument("--output", default="reports/backtest-30d.json")
    args = parser.parse_args()
    if not 1 <= args.days <= 365:
        parser.error("--days must be between 1 and 365")
    symbols = [part.strip().upper() for part in args.symbols.split(",") if part.strip()]
    if not symbols:
        parser.error("At least one symbol is required.")
    if args.spread_bps < 0 or args.spread_bps > 500:
        parser.error("--spread-bps must be between 0 and 500")

    report = asyncio.run(_run(args.days, symbols, args.spread_bps))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for symbol, result in report["symbols"].items():
        print(
            f"{symbol}: bars={result['bars']} trades={result['trade_count']} "
            f"net_pnl={result['net_pnl']:.2f} USD "
            f"return={result['total_return_pct']:.4f}% "
            f"win_rate={result['win_rate_pct']:.2f}% "
            f"max_drawdown={result['max_drawdown_pct']:.4f}% "
            f"profit_factor={result['profit_factor']}"
        )
    print(f"Saved report: {output.resolve()}")


if __name__ == "__main__":
    main()
