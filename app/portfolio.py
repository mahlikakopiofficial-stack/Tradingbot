from math import isfinite


def allocate_signal_budgets(signals, equity, risk_fraction=0.0025, max_positions=5):
    """Allocate a capped paper risk budget across independent research signals.

    Scores determine relative weights only; this is not a forecast or a live
    order instruction. Inputs are expected to be pre-screened signals.
    """
    equity = float(equity)
    risk_fraction = float(risk_fraction)
    max_positions = int(max_positions)
    if not isfinite(equity) or equity <= 0:
        raise ValueError("equity must be a positive finite number")
    if not 0 < risk_fraction <= 0.02:
        raise ValueError("risk_fraction must be between 0 and 0.02")
    if max_positions < 1:
        raise ValueError("max_positions must be positive")
    candidates = []
    seen = set()
    for signal in signals:
        symbol = str(signal.get("symbol", "")).strip().upper()
        asset = str(signal.get("asset_class", "")).strip().lower()
        score = float(signal.get("score", 0))
        if not symbol or asset not in ("crypto", "forex") or not isfinite(score):
            continue
        if symbol in seen or abs(score) < 0.65 or signal.get("action") not in ("buy", "sell"):
            continue
        seen.add(symbol)
        candidates.append({
            "symbol": symbol,
            "asset_class": asset,
            "action": signal["action"],
            "score": score,
            "strength": abs(score),
        })
    candidates.sort(key=lambda item: item["strength"], reverse=True)
    selected = candidates[:max_positions]
    if not selected:
        return {"paper_only": True, "allocations": [], "total_risk_budget": 0.0}
    total_budget = equity * risk_fraction
    strength_sum = sum(item["strength"] for item in selected)
    allocations = []
    for item in selected:
        budget = total_budget * item["strength"] / strength_sum
        allocations.append({
            **item,
            "risk_budget": round(budget, 8),
            "risk_budget_pct_equity": round(budget / equity * 100, 6),
        })
    return {
        "paper_only": True,
        "total_risk_budget": round(total_budget, 8),
        "allocations": allocations,
    }
