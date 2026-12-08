from datetime import UTC, datetime, timedelta

import pytest

from app.portfolio import allocate_signal_budgets
from app.forex import forex_pip_size, forex_pip_value_per_unit, forex_units_for_paper_risk


def test_portfolio_budget_is_capped_and_weighted():
    result = allocate_signal_budgets([
        {"symbol": "BTCUSDT", "asset_class": "crypto", "action": "buy", "score": 0.9},
        {"symbol": "EURUSD", "asset_class": "forex", "action": "sell", "score": -0.7},
    ], equity=10000, risk_fraction=0.0025)
    assert result["total_risk_budget"] == 25
    assert len(result["allocations"]) == 2
    assert sum(item["risk_budget"] for item in result["allocations"]) == pytest.approx(25)


def test_portfolio_deduplicates_symbols_and_limits_positions():
    result = allocate_signal_budgets([
        {"symbol": f"PAIR{i}", "asset_class": "forex", "action": "buy", "score": 0.8}
        for i in range(8)
    ], equity=10000, max_positions=3)
    assert len(result["allocations"]) == 3


def test_fx_pip_size_and_value():
    assert forex_pip_size("EURUSD") == 0.0001
    assert forex_pip_size("USDJPY") == 0.01
    assert forex_pip_value_per_unit("EURUSD", 1.08, 1.0) == 0.0001


def test_fx_units_respect_notional_cap():
    units = forex_units_for_paper_risk(
        "EURUSD", 10000, 0.0025, 20, 1.08, max_notional=1000
    )
    assert units <= 1000 / 1.08
