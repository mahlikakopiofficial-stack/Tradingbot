from app.strategies.indicators import zscore


def research_pair(history, threshold=2.0):
    if len(history) < 30:
        return {
            "status": "insufficient_history",
            "zscore": None,
            "bias": "neutral",
        }
    value = zscore(history[-1], history[:-1])
    if value is None:
        return {"status": "zero_variance", "zscore": None, "bias": "neutral"}
    if value >= threshold:
        bias = "short_spread"
    elif value <= -threshold:
        bias = "long_spread"
    else:
        bias = "neutral"
    return {
        "status": "research_only",
        "zscore": value,
        "bias": bias,
        "warning": "Cointegration and trading costs are not validated.",
    }
