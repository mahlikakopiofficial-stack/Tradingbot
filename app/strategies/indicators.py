import math


def ema(values, period):
    if period <= 0 or len(values) < period:
        return None
    alpha = 2 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = alpha * value + (1 - alpha) * result
    return result


def rsi(values, period=14):
    if len(values) < period + 1:
        return None
    changes = [
        values[index] - values[index - 1]
        for index in range(1, len(values))
    ][-period:]
    gains = sum(max(change, 0) for change in changes) / period
    losses = sum(max(-change, 0) for change in changes) / period
    if losses == 0 and gains:
        return 100.0
    if losses == 0:
        return 50.0
    return 100 - 100 / (1 + gains / losses)


def atr_from_prices(values, period=14):
    if len(values) < period + 1:
        return None
    changes = [
        abs(values[index] - values[index - 1])
        for index in range(len(values) - period, len(values))
    ]
    return sum(changes) / period


def bollinger(values, period=20, deviations=2):
    if len(values) < period:
        return None
    sample = values[-period:]
    middle = sum(sample) / period
    standard_deviation = math.sqrt(
        sum((value - middle) ** 2 for value in sample) / period
    )
    return {
        "middle": middle,
        "upper": middle + deviations * standard_deviation,
        "lower": middle - deviations * standard_deviation,
    }


def macd(values, fast=12, slow=26, signal_period=9):
    if len(values) < slow + signal_period:
        return None
    series = [
        ema(values[:index], fast) - ema(values[:index], slow)
        for index in range(slow, len(values) + 1)
    ]
    line = series[-1]
    signal = ema(series, signal_period)
    return {"line": line, "signal": signal, "histogram": line - signal}


def imbalance(bid_depth, ask_depth):
    if bid_depth is None or ask_depth is None or bid_depth + ask_depth <= 0:
        return None
    return max(-1, min(1, (bid_depth - ask_depth) / (bid_depth + ask_depth)))


def trade_pressure(buy_volume, sell_volume):
    total = buy_volume + sell_volume
    return (buy_volume - sell_volume) / total if total > 0 else None


def vwap(prices, quantities):
    total_quantity = sum(quantities)
    if prices and len(prices) == len(quantities) and total_quantity > 0:
        return sum(price * quantity for price, quantity in zip(prices, quantities)) / total_quantity
    return None


def zscore(value, history):
    if len(history) < 3:
        return None
    mean = sum(history) / len(history)
    standard_deviation = math.sqrt(
        sum((item - mean) ** 2 for item in history) / (len(history) - 1)
    )
    return (value - mean) / standard_deviation if standard_deviation else None


def realized_volatility(returns):
    if len(returns) < 2:
        return None
    mean = sum(returns) / len(returns)
    return math.sqrt(
        sum((value - mean) ** 2 for value in returns) / (len(returns) - 1)
    )
