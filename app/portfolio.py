from math import isfinite


def allocate_signal_budgets(
    signals,
    equity,
    risk_fraction=0.0025,
    max_positions=5,
    max_per_signal_fraction=None,
):
    """Allocate a portfolio risk budget with an optional per-signal cap."""
    equity = float(equity)
    risk_fraction = float(risk_fraction)
    max_positions = int(max_positions)
    if not isfinite(equity) or equity <= 0:
        raise ValueError("equity must be a positive finite number")
    if not 0 < risk_fraction <= 0.02:
        raise ValueError("risk_fraction must be between 0 and 0.02")
    if max_positions < 1:
        raise ValueError("max_positions must be positive")

    per_signal_cap = None
    if max_per_signal_fraction is not None:
        per_signal_cap = float(max_per_signal_fraction)
        if not isfinite(per_signal_cap) or not 0 < per_signal_cap <= 0.02:
            raise ValueError("max_per_signal_fraction must be between 0 and 0.02")

    candidates = []
    seen = set()
    for signal in signals:
        symbol = str(signal.get("symbol", "")).strip().upper()
        asset = str(signal.get("asset_class", "")).strip().lower()
        try:
            score = float(signal.get("score", 0))
        except (TypeError, ValueError):
            continue
        key = (asset, symbol)
        if (not symbol or asset not in ("crypto", "forex")
                or not isfinite(score) or key in seen):
            continue
        if abs(score) < 0.65 or signal.get("action") not in ("buy", "sell"):
            continue
        seen.add(key)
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
        return {
            "paper_only": True,
            "allocations": [],
            "total_risk_budget": 0.0,
            "portfolio_risk_cap": round(equity * risk_fraction, 8),
        }

    portfolio_budget = equity * risk_fraction
    strength_sum = sum(item["strength"] for item in selected)
    allocations = []
    for item in selected:
        weighted_budget = portfolio_budget * item["strength"] / strength_sum
        budget = (
            min(weighted_budget, equity * per_signal_cap)
            if per_signal_cap is not None else weighted_budget
        )
        allocations.append({
            **item,
            "risk_budget": round(budget, 8),
            "risk_budget_pct_equity": round(budget / equity * 100, 6),
        })

    used_budget = sum(item["risk_budget"] for item in allocations)
    return {
        "paper_only": True,
        "total_risk_budget": round(used_budget, 8),
        "portfolio_risk_cap": round(portfolio_budget, 8),
        "per_signal_risk_cap": (
            round(equity * per_signal_cap, 8)
            if per_signal_cap is not None else None
        ),
        "allocations": allocations,
    }
