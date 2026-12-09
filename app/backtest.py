from math import isfinite

from app.strategies.volume_liquidity import VolumeLiquidityStrategy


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
                "open": float(item["open"]),
                "high": float(item["high"]),
                "low": float(item["low"]),
                "close": float(item["close"]),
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
    start = end_index - period + 1
    for index in range(start, end_index + 1):
        current = candles[index]
        previous_close = candles[index - 1]["close"]
        ranges.append(
            max(
                current["high"] - current["low"],
                abs(current["high"] - previous_close),
                abs(current["low"] - previous_close),
            )
        )
    return sum(ranges) / len(ranges)


def run_backtest(
    candles,
    initial_equity=1000.0,
    risk_per_trade=0.0025,
    max_position_notional=250.0,
    fee_bps=6.0,
    slippage_bps=2.0,
    spread_bps=10.0,
    stop_atr_multiple=1.5,
    target_atr_multiple=2.25,
    trailing_atr_multiple=1.2,
    allow_short=False,
):
    """Conservative OHLCV simulation using volume profile and liquidity sweeps.

    Shorts default off and should only be enabled for suitable FX research.
    The Bybit Spot simulator is long-only.
    """
    data = _validate_candles(candles)
    parameters = {
        "initial_equity": initial_equity,
        "risk_per_trade": risk_per_trade,
        "max_position_notional": max_position_notional,
        "fee_bps": fee_bps,
        "slippage_bps": slippage_bps,
        "spread_bps": spread_bps,
        "stop_atr_multiple": stop_atr_multiple,
        "target_atr_multiple": target_atr_multiple,
        "trailing_atr_multiple": trailing_atr_multiple,
    }
    if not all(isfinite(float(value)) for value in parameters.values()):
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
    from app.config import get_settings
    strategy = VolumeLiquidityStrategy(**get_settings().strategy_parameters())
    equity = float(initial_equity)
    peak = equity
    max_drawdown = 0.0
    trades = []
    curve = [{"timestamp": data[0]["timestamp"], "equity": equity}]
    position = None
    closes = []

    def finish(exit_price, timestamp, reason):
        nonlocal equity, position
        direction = position["direction"]
        adverse = (slippage_bps + spread_bps / 2) / 10000
        executed_exit = exit_price * (1 - adverse if direction > 0 else 1 + adverse)
        exit_fee = abs(position["quantity"] * executed_exit) * fee_bps / 10000
        gross_pnl = direction * (executed_exit - position["entry"]) * position["quantity"]
        net_pnl = gross_pnl - position["entry_fee"] - exit_fee
        equity += net_pnl
        trades.append(
            {
                "entry_time": position["entry_time"],
                "exit_time": timestamp,
                "side": "long" if direction > 0 else "short",
                "entry_price": round(position["entry"], 8),
                "exit_price": round(executed_exit, 8),
                "quantity": round(position["quantity"], 8),
                "gross_pnl": round(gross_pnl, 6),
                "fees": round(position["entry_fee"] + exit_fee, 6),
                "net_pnl": round(net_pnl, 6),
                "exit_reason": reason,
            }
        )
        position = None

    for index, candle in enumerate(data[:-1]):
        closes.append(candle["close"])
        next_candle = data[index + 1]
        signal = strategy.evaluate(
            data[:index + 1], spread_bps=spread_bps, allow_short=allow_short
        )
        atr = _true_atr(data, index)

        can_enter = signal["action"] == "buy" or (allow_short and signal["action"] == "sell")
        opened_this_bar = False
        if position is None and signal["ready"] and can_enter and atr:
            direction = 1 if signal["action"] == "buy" else -1
            distance = atr * stop_atr_multiple
            if distance > 0:
                execution_cost_rate = (slippage_bps + spread_bps / 2) / 10000
                round_trip_cost_per_unit = next_candle["open"] * (
                    2 * execution_cost_rate + 2 * fee_bps / 10000
                )
                quantity = min(
                    equity * risk_per_trade / (distance + round_trip_cost_per_unit),
                    max_position_notional / next_candle["open"],
                )
                if quantity > 0:
                    adverse = (slippage_bps + spread_bps / 2) / 10000
                    entry = next_candle["open"] * (
                        1 + adverse if direction > 0 else 1 - adverse
                    )
                    position = {
                        "direction": direction,
                        "quantity": quantity,
                        "entry": entry,
                        "entry_fee": quantity * entry * fee_bps / 10000,
                        "entry_time": next_candle["timestamp"],
                        "stop": entry - direction * distance,
                        "target": entry + direction * atr * target_atr_multiple,
                    }
                    opened_this_bar = True

        if position is not None:
            if atr and not opened_this_bar:
                trailing = (
                    candle["close"]
                    - position["direction"] * atr * trailing_atr_multiple
                )
                position["stop"] = (
                    max(position["stop"], trailing)
                    if position["direction"] > 0
                    else min(position["stop"], trailing)
                )

            stop_hit = (
                next_candle["low"] <= position["stop"]
                if position["direction"] > 0
                else next_candle["high"] >= position["stop"]
            )
            target_hit = (
                next_candle["high"] >= position["target"]
                if position["direction"] > 0
                else next_candle["low"] <= position["target"]
            )
            opposite = (
                signal["action"] == "sell"
                if position["direction"] > 0
                else signal["action"] == "buy"
            )
            if stop_hit:
                price = (
                    min(position["stop"], next_candle["open"])
                    if position["direction"] > 0
                    else max(position["stop"], next_candle["open"])
                )
                finish(price, next_candle["timestamp"], "stop_loss")
            elif target_hit:
                finish(position["target"], next_candle["timestamp"], "take_profit")
            elif opposite:
                finish(next_candle["open"], next_candle["timestamp"], "opposite_signal")

        marked_equity = equity
        if position is not None:
            marked_equity += (
                position["direction"]
                * (
                    next_candle["close"] * (
                        1 - (slippage_bps + spread_bps / 2) / 10000
                        if position["direction"] > 0
                        else 1 + (slippage_bps + spread_bps / 2) / 10000
                    ) - position["entry"]
                )
                * position["quantity"]
                - position["entry_fee"]
                - abs(position["quantity"] * next_candle["close"])
                * (fee_bps / 10000)
            )
        peak = max(peak, marked_equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - marked_equity) / peak)
        curve.append(
            {"timestamp": next_candle["timestamp"], "equity": round(marked_equity, 6)}
        )

    if position is not None:
        finish(data[-1]["close"], data[-1]["timestamp"], "end_of_data")
        curve.append({"timestamp": data[-1]["timestamp"], "equity": round(equity, 6)})

    winners = [trade for trade in trades if trade["net_pnl"] > 0]
    losers = [trade for trade in trades if trade["net_pnl"] < 0]
    gross_profit = sum(trade["net_pnl"] for trade in winners)
    gross_loss = abs(sum(trade["net_pnl"] for trade in losers))
    return {
        "mode": "historical_paper_backtest",
        "paper_only": True,
        "strategy": "volume_profile_liquidity_sweep",
        "allow_short": allow_short,
        "bars": len(data),
        "initial_equity": round(initial_equity, 2),
        "final_equity": round(equity, 2),
        "net_pnl": round(equity - initial_equity, 2),
        "total_return_pct": round((equity / initial_equity - 1) * 100, 4),
        "max_drawdown_pct": round(max_drawdown * 100, 4),
        "trade_count": len(trades),
        "win_rate_pct": round(len(winners) / len(trades) * 100, 2) if trades else 0.0,
        "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss else None,
        "fees_included": True,
        "slippage_included": True,
        "spread_assumption_bps": round(float(spread_bps), 4),
        "fee_assumption_bps_per_side": round(float(fee_bps), 4),
        "slippage_assumption_bps_per_side": round(float(slippage_bps), 4),
        "trades": trades,
        "equity_curve": curve,
        "limitations": [
            "Signals use completed bars and execute no earlier than the next bar.",
            "If stop and target are both touched, the stop is assumed to execute first.",
            "Spread, funding, borrow costs, liquidity, latency and partial fills are not modeled.",
            "Past simulation results do not predict future performance.",
        ],
    }
