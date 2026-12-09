from math import isfinite

SUPPORTED_STRATEGIES = (
    "three_swing_structure_breakout",
    "ema59_200_rsi_volume",
)


def _build_strategy(strategy_name):
    if strategy_name == "ema59_200_rsi_volume":
        from app.strategies.ema59_200_rsi_volume import Ema59_200RsiVolumeStrategy

        return Ema59_200RsiVolumeStrategy()
    from app.strategies.structure_breakout import StructureBreakoutStrategy

    return StructureBreakoutStrategy()


def _validate_candles(candles):
    if not isinstance(candles, list) or len(candles) < 40:
        raise ValueError("Provide at least 40 chronological OHLCV candles.")
    normalized = []
    previous_time = None
    for index, item in enumerate(candles):
        if not isinstance(item, dict):
            raise TypeError(f"Candle {index} must be an object.")
        try:
            candle = {
                "timestamp": str(item["timestamp"]),
                "open": float(item["open"]), "high": float(item["high"]),
                "low": float(item["low"]), "close": float(item["close"]),
                "volume": float(item.get("volume", 0.0)),
            }
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Candle {index} is missing valid OHLCV fields.") from exc
        if not all(isfinite(candle[key]) for key in ("open", "high", "low", "close", "volume")):
            raise ValueError(f"Candle {index} contains a non-finite value.")
        if min(candle["open"], candle["high"], candle["low"], candle["close"]) <= 0:
            raise ValueError(f"Candle {index} prices must be positive.")
        if candle["high"] < max(candle["open"], candle["close"], candle["low"]):
            raise ValueError(f"Candle {index} has an invalid high.")
        if candle["low"] > min(candle["open"], candle["close"], candle["high"]):
            raise ValueError(f"Candle {index} has an invalid low.")
        if candle["volume"] < 0:
            raise ValueError(f"Candle {index} volume cannot be negative.")
        if previous_time is not None and candle["timestamp"] <= previous_time:
            raise ValueError("Candles must be strictly chronological.")
        previous_time = candle["timestamp"]
        normalized.append(candle)
    return normalized


def _true_atr(candles, end_index, period=14):
    if end_index < period:
        return None
    ranges = []
    for index in range(end_index - period + 1, end_index + 1):
        current, previous_close = candles[index], candles[index - 1]["close"]
        ranges.append(max(current["high"] - current["low"],
                          abs(current["high"] - previous_close),
                          abs(current["low"] - previous_close)))
    return sum(ranges) / len(ranges)


def run_backtest(candles, initial_equity=1000.0, risk_per_trade=0.0025,
                 max_position_notional=250.0, fee_bps=6.0, slippage_bps=2.0,
                 spread_bps=10.0, stop_atr_multiple=1.5,
                 target_atr_multiple=2.25, trailing_atr_multiple=1.2,
                 allow_short=False, strategy_name="three_swing_structure_breakout"):
    """Run a paper-only OHLCV backtest with next-candle execution and modeled costs."""
    data = _validate_candles(candles)
    params = (initial_equity, risk_per_trade, max_position_notional, fee_bps,
              slippage_bps, spread_bps, stop_atr_multiple,
              target_atr_multiple, trailing_atr_multiple)
    if not all(isfinite(float(v)) for v in params):
        raise ValueError("Backtest parameters must be finite numbers.")
    if initial_equity <= 0 or max_position_notional <= 0:
        raise ValueError("Equity and maximum position notional must be positive.")
    if not 0 < risk_per_trade <= 0.02:
        raise ValueError("risk_per_trade must be between 0 and 0.02.")
    if min(fee_bps, slippage_bps, spread_bps) < 0 or min(
        stop_atr_multiple, target_atr_multiple, trailing_atr_multiple
    ) <= 0:
        raise ValueError("Fees/slippage cannot be negative and ATR multiples must be positive.")
    if not isinstance(allow_short, bool):
        raise TypeError("allow_short must be a boolean.")
    if strategy_name not in SUPPORTED_STRATEGIES:
        choices = ", ".join(sorted(SUPPORTED_STRATEGIES))
        raise ValueError(f"Unsupported strategy_name. Choose one of: {choices}.")

    strategy = _build_strategy(strategy_name)
    equity, peak, max_drawdown = float(initial_equity), float(initial_equity), 0.0
    trades, curve, position = [], [{"timestamp": data[0]["timestamp"], "equity": float(initial_equity)}], None

    def finish(exit_price, timestamp, reason):
        nonlocal equity, position
        direction = position["direction"]
        adverse = (slippage_bps + spread_bps / 2) / 10000
        executed_exit = exit_price * (1 - adverse if direction > 0 else 1 + adverse)
        exit_fee = abs(position["quantity"] * executed_exit) * fee_bps / 10000
        gross_pnl = direction * (executed_exit - position["entry"]) * position["quantity"]
        net_pnl = gross_pnl - position["entry_fee"] - exit_fee
        equity += net_pnl
        trades.append({
            "entry_time": position["entry_time"], "exit_time": timestamp,
            "side": "long" if direction > 0 else "short",
            "entry_price": round(position["entry"], 8),
            "exit_price": round(executed_exit, 8),
            "quantity": round(position["quantity"], 8),
            "gross_pnl": round(gross_pnl, 6),
            "fees": round(position["entry_fee"] + exit_fee, 6),
            "net_pnl": round(net_pnl, 6), "exit_reason": reason,
        })
        position = None

    for index, candle in enumerate(data[:-1]):
        next_candle = data[index + 1]
        signal = strategy.evaluate(data[:index + 1], spread_bps=spread_bps,
                                   allow_short=allow_short)
        atr = _true_atr(data, index)
        can_enter = signal["entry_allowed"] and signal["action"] in ("buy", "sell")
        opened = False
        if position is None and can_enter and atr:
            direction = 1 if signal["action"] == "buy" else -1
            distance = atr * stop_atr_multiple
            cost_rate = (slippage_bps + spread_bps / 2) / 10000
            round_trip_cost = next_candle["open"] * (
                2 * cost_rate + 2 * fee_bps / 10000
            )
            quantity = min(equity * risk_per_trade / (distance + round_trip_cost),
                           max_position_notional / next_candle["open"])
            if quantity > 0:
                adverse = cost_rate
                entry = next_candle["open"] * (1 + adverse if direction > 0 else 1 - adverse)
                position = {
                    "direction": direction, "quantity": quantity, "entry": entry,
                    "entry_fee": quantity * entry * fee_bps / 10000,
                    "entry_time": next_candle["timestamp"],
                    "stop": entry - direction * distance,
                    "target": entry + direction * atr * target_atr_multiple,
                }
                opened = True

        if position is not None:
            if atr and not opened:
                trailing = candle["close"] - position["direction"] * atr * trailing_atr_multiple
                position["stop"] = (
                    max(position["stop"], trailing) if position["direction"] > 0
                    else min(position["stop"], trailing)
                )
            stop_hit = (next_candle["low"] <= position["stop"] if position["direction"] > 0
                        else next_candle["high"] >= position["stop"])
            target_hit = (next_candle["high"] >= position["target"] if position["direction"] > 0
                          else next_candle["low"] <= position["target"])
            opposite = ((position["direction"] > 0 and signal["action"] == "sell")
                        or (position["direction"] < 0 and signal["action"] == "buy"))
            if stop_hit:
                price = (min(position["stop"], next_candle["open"]) if position["direction"] > 0
                         else max(position["stop"], next_candle["open"]))
                finish(price, next_candle["timestamp"], "stop_loss")
            elif target_hit:
                finish(position["target"], next_candle["timestamp"], "take_profit")
            elif opposite:
                finish(next_candle["open"], next_candle["timestamp"], "opposite_signal")

        marked = equity
        if position is not None:
            mark_cost = (slippage_bps + spread_bps / 2) / 10000
            mark_price = next_candle["close"] * (
                1 - mark_cost if position["direction"] > 0 else 1 + mark_cost
            )
            marked += (position["direction"] * (mark_price - position["entry"])
                       * position["quantity"] - position["entry_fee"]
                       - abs(position["quantity"] * next_candle["close"]) * fee_bps / 10000)
        peak = max(peak, marked)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - marked) / peak)
        curve.append({"timestamp": next_candle["timestamp"], "equity": round(marked, 6)})

    if position is not None:
        finish(data[-1]["close"], data[-1]["timestamp"], "end_of_data")
        curve.append({"timestamp": data[-1]["timestamp"], "equity": round(equity, 6)})
    wins = [t for t in trades if t["net_pnl"] > 0]
    losses = [t for t in trades if t["net_pnl"] < 0]
    gross_profit = sum(t["net_pnl"] for t in wins)
    gross_loss = abs(sum(t["net_pnl"] for t in losses))
    final_equity = equity
    limitations = (
        [
            "Yahoo USD-quoted OHLCV is a cross-venue proxy, not Bybit execution data.",
            "EMA values use completed candle closes; crossover signals are not intrabar.",
            "RSI uses Wilder smoothing; volume is compared with the prior 20-candle mean.",
            "FX volume may be tick volume or absent and is not centralized traded volume.",
            "Results are historical paper simulations and do not establish a future edge.",
        ]
        if strategy_name == "ema59_200_rsi_volume"
        else [
            "Yahoo USD-quoted OHLCV is a cross-venue proxy, not Bybit execution data.",
            "Swing levels are candle-derived pivots, not order-book liquidity.",
            "Pivots require two right-side completed candles before confirmation.",
            "Results are historical paper simulations and do not establish a future edge.",
        ]
    )
    return {
        "mode": "historical_paper_backtest", "paper_only": True,
        "strategy": strategy_name, "allow_short": allow_short,
        "bars": len(data), "initial_equity": round(initial_equity, 2),
        "final_equity": round(final_equity, 2),
        "net_pnl": round(final_equity - initial_equity, 2),
        "total_return_pct": round((final_equity / initial_equity - 1) * 100, 4),
        "trade_count": len(trades),
        "win_rate_pct": round(len(wins) / len(trades) * 100, 2) if trades else 0.0,
        "max_drawdown_pct": round(max_drawdown * 100, 4),
        "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss else None,
        "fees_included": True, "slippage_included": True,
        "spread_assumption_bps": round(float(spread_bps), 4),
        "fee_assumption_bps_per_side": round(float(fee_bps), 4),
        "slippage_assumption_bps_per_side": round(float(slippage_bps), 4),
        "trades": trades, "equity_curve": curve, "limitations": limitations,
    }
