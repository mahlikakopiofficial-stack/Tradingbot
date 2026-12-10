from math import isfinite

from app.backtest import run_daily_ema_backtest


def walk_forward(
    candles,
    train_bars=300,
    test_bars=100,
    step_bars=None,
    min_train_bars=200,
    **backtest_options,
):
    """Evaluate sequential, non-overlapping out-of-sample windows.

    Each test window is simulated independently from a fresh paper balance.
    No parameter fitting is performed on the test window.
    """
    if not isinstance(candles, list):
        raise TypeError("candles must be a list")
    train_bars = int(train_bars)
    test_bars = int(test_bars)
    step_bars = int(step_bars or test_bars)
    min_train_bars = int(min_train_bars)
    if train_bars < 200 or min_train_bars < 200 or min(test_bars, step_bars) < 40:
        raise ValueError("Not enough candles: EMA200 walk-forward requires 200 training bars and 40 test bars.")
    if min_train_bars > train_bars:
        raise ValueError("Not enough candles: min_train_bars cannot exceed train_bars.")
    if not all(isfinite(float(v)) for v in (train_bars, test_bars, step_bars)):
        raise ValueError("Window sizes must be finite.")
    windows = []
    start = train_bars
    while start + test_bars <= len(candles):
        training = candles[start - train_bars:start]
        testing = candles[start:start + test_bars]
        combined = training + testing
        # The training segment is intentionally reported, not used to tune
        # parameters. Test metrics remain strictly out-of-sample.
        result = run_daily_ema_backtest(combined, start_index=len(training), **backtest_options)
        windows.append({
            "train_start": training[0]["timestamp"],
            "train_end": training[-1]["timestamp"],
            "test_start": testing[0]["timestamp"],
            "test_end": testing[-1]["timestamp"],
            "train_bars": len(training),
            "test_bars": len(testing),
            "out_of_sample": True,
            "metrics": {
                "net_pnl": result["net_pnl"],
                "total_return_pct": result["total_return_pct"],
                "max_drawdown_pct": result["max_drawdown_pct"],
                "trade_count": result["trade_count"],
                "win_rate_pct": result["win_rate_pct"],
                "profit_factor": result["profit_factor"],
            },
        })
        start += step_bars
    if not windows:
        raise ValueError("Not enough candles for one complete train/test window.")
    returns = [item["metrics"]["total_return_pct"] for item in windows]
    return {
        "mode": "walk_forward_paper_research",
        "paper_only": True,
        "training_used_for_parameter_fitting": False,
        "window_count": len(windows),
        "mean_oos_return_pct": round(sum(returns) / len(returns), 4),
        "positive_window_pct": round(
            sum(value > 0 for value in returns) / len(returns) * 100, 2
        ),
        "windows": windows,
        "limitations": [
            "Each out-of-sample window starts with a fresh independent paper balance.",
            "No parameter optimization is performed.",
            "Results omit portfolio interactions, market impact and real execution effects.",
            "Historical simulation is not predictive of future results.",
        ],
    }
