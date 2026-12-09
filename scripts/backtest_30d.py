import argparse
import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.backtest import SUPPORTED_STRATEGIES, run_backtest
from app.config import get_settings
from app.market.yahoo_crypto import YahooCryptoPublic


def _range(days, interval_minutes=5):
    if not isinstance(days, int) or not 1 <= days <= 60:
        raise ValueError("days must be an integer between 1 and 60 for Yahoo 5m history.")
    if not isinstance(interval_minutes, int) or interval_minutes <= 0:
        raise ValueError("interval_minutes must be a positive integer.")
    now_seconds = int(datetime.now(UTC).timestamp())
    step = interval_minutes * 60
    last_completed_start = (now_seconds // step) * step - step
    end = datetime.fromtimestamp(last_completed_start, tz=UTC)
    start = end - timedelta(days=days) + timedelta(seconds=step)
    return start, end


def _validate_window(symbol, candles, start, end, expected, step_seconds=300):
    if not candles:
        raise RuntimeError(f"{symbol}: Yahoo Finance returned no candles; refusing to backtest.")
    timestamps = []
    for index, candle in enumerate(candles):
        try:
            stamp = datetime.fromisoformat(candle["timestamp"].replace("Z", "+00:00"))
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise RuntimeError(f"{symbol}: candle {index} has an invalid timestamp.") from exc
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise RuntimeError(f"{symbol}: candle {index} timestamp is not timezone-aware.")
        timestamps.append(stamp.astimezone(UTC))
    if any(current <= previous for previous, current in zip(timestamps, timestamps[1:])):
        raise RuntimeError(f"{symbol}: candle timestamps are duplicated or out of order.")
    gaps = [
        {"after": timestamps[i - 1].isoformat(), "before": timestamps[i].isoformat(),
         "minutes": int((timestamps[i] - timestamps[i - 1]).total_seconds() / 60)}
        for i in range(1, len(timestamps))
        if (timestamps[i] - timestamps[i - 1]).total_seconds() != step_seconds
    ]
    if len(candles) != expected or gaps or timestamps[0] != start or timestamps[-1] != end:
        raise RuntimeError(
            f"{symbol}: refusing incomplete backtest; expected {expected} bars, "
            f"received {len(candles)}, gaps={len(gaps)}, "
            f"first={timestamps[0].isoformat()}, last={timestamps[-1].isoformat()}."
        )
    return timestamps, gaps


async def _run(days, symbols, spread_bps, strategy_name="three_swing_structure_breakout"):
    if not 1 <= days <= 60:
        raise ValueError("days must be between 1 and 60 for Yahoo Finance 5m history.")
    if not symbols or any(not isinstance(s, str) or not s.strip() for s in symbols):
        raise ValueError("At least one non-empty symbol is required.")
    symbols = list(dict.fromkeys(symbol.strip().upper() for symbol in symbols))
    if not 0 <= spread_bps <= 500:
        raise ValueError("spread_bps must be between 0 and 500.")
    if strategy_name not in SUPPORTED_STRATEGIES:
        raise ValueError(f"Unsupported strategy_name: {strategy_name}")
    settings = get_settings()
    adapter = YahooCryptoPublic()
    start, end = _range(days)
    step = 5 * 60
    results = {}
    for symbol in symbols:
        candles = await adapter.candles_range(symbol=symbol, interval="5", start=start, end=end)
        expected = days * 24 * 12
        timestamps, gaps = _validate_window(symbol, candles, start, end, expected, step)
        report = run_backtest(
            candles, initial_equity=settings.initial_equity,
            risk_per_trade=settings.risk_per_trade,
            max_position_notional=settings.max_position_notional,
            fee_bps=settings.taker_fee_bps, slippage_bps=settings.sim_slippage_bps,
            spread_bps=spread_bps, stop_atr_multiple=settings.stop_atr_multiple,
            target_atr_multiple=settings.target_atr_multiple,
            trailing_atr_multiple=settings.trailing_atr_multiple, allow_short=False,
            strategy_name=strategy_name,
        )
        report.update({
            "symbol": symbol, "timeframe": "5m", "requested_days": days,
            "data_start": timestamps[0].isoformat(), "data_end": timestamps[-1].isoformat(),
            "missing_candle_gaps": len(gaps),
            "data_source": "Yahoo Finance public crypto OHLCV (USD-quoted proxy)",
            "spread_assumption_bps": spread_bps,
        })
        results[symbol] = report
    return {
        "generated_at": datetime.now(UTC).isoformat(), "paper_only": True,
        "strategy": strategy_name, "timeframe": "5m",
        "days": days, "initial_equity_per_symbol_usd": settings.initial_equity,
        "symbols": results,
        "note": (
            "Independent per-symbol paper simulations; not a combined portfolio. "
            "Yahoo USD-quoted prices are a cross-venue proxy, not Bybit execution prices. "
            "Spread, fees and slippage are assumptions. Historical simulation does not "
            "predict future performance or prove a durable edge. RSI and volume filters "
            "are candle-derived and do not represent centralized trade flow."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description="Paper-only 5m historical strategy backtest.")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT")
    parser.add_argument("--spread-bps", type=float, default=10.0)
    parser.add_argument("--strategy", choices=sorted(SUPPORTED_STRATEGIES),
                        default="three_swing_structure_breakout")
    parser.add_argument("--output", default="reports/backtest-30d.json")
    args = parser.parse_args()
    if not 1 <= args.days <= 60:
        parser.error("--days must be between 1 and 60; Yahoo Finance 5m history is limited.")
    symbols = [p.strip().upper() for p in args.symbols.split(",") if p.strip()]
    if not symbols:
        parser.error("At least one symbol is required.")
    if args.spread_bps < 0 or args.spread_bps > 500:
        parser.error("--spread-bps must be between 0 and 500")
    report = asyncio.run(_run(args.days, symbols, args.spread_bps, args.strategy))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for symbol, result in report["symbols"].items():
        print(
            f"{symbol}: strategy={args.strategy} bars={result['bars']} "
            f"trades={result['trade_count']} net_pnl={result['net_pnl']:.2f} USD "
            f"return={result['total_return_pct']:.4f}% "
            f"win_rate={result['win_rate_pct']:.2f}% "
            f"max_drawdown={result['max_drawdown_pct']:.4f}% "
            f"profit_factor={result['profit_factor']}"
        )
    print(f"Saved report: {output.resolve()}")


if __name__ == "__main__":
    main()
