import pytest

from app.forex import (
    forex_pip_size,
    forex_pip_value_per_unit,
    forex_units_for_paper_risk,
    fx_quote_to_account,
)
from app.portfolio import allocate_signal_budgets


def test_portfolio_budget_is_capped_and_weighted():
    result = allocate_signal_budgets([
        {"symbol": "BTCUSDT", "asset_class": "crypto", "action": "buy", "score": 0.9},
        {"symbol": "EURUSD", "asset_class": "forex", "action": "sell", "score": -0.7},
    ], equity=10000, risk_fraction=0.0025)
    assert result["total_risk_budget"] == 25
    assert len(result["allocations"]) == 2
    assert sum(item["risk_budget"] for item in result["allocations"]) == pytest.approx(25)


def test_portfolio_identity_includes_asset_class():
    result = allocate_signal_budgets([
        {"symbol": "SAME", "asset_class": "crypto", "action": "buy", "score": 0.9},
        {"symbol": "SAME", "asset_class": "forex", "action": "sell", "score": -0.8},
    ], equity=10000)
    assert {(x["asset_class"], x["symbol"]) for x in result["allocations"]} == {
        ("crypto", "SAME"), ("forex", "SAME")
    }


def test_portfolio_deduplicates_same_asset_symbol_and_limits_positions():
    result = allocate_signal_budgets([
        {"symbol": "PAIR1", "asset_class": "forex", "action": "buy", "score": 0.8},
        {"symbol": "PAIR1", "asset_class": "forex", "action": "sell", "score": 0.9},
        *[
            {"symbol": f"PAIR{i}", "asset_class": "forex", "action": "buy", "score": 0.8}
            for i in range(2, 9)
        ],
    ], equity=10000, max_positions=3)
    assert len(result["allocations"]) == 3


def test_allocator_rejects_bad_budget_inputs():
    with pytest.raises(ValueError):
        allocate_signal_budgets([], 0)
    with pytest.raises(ValueError):
        allocate_signal_budgets([], 1000, risk_fraction=0.03)



def test_allocator_enforces_per_signal_cap_even_with_one_candidate():
    result = allocate_signal_budgets(
        [{"symbol": "BTCUSDT", "asset_class": "crypto", "action": "buy", "score": 0.9}],
        equity=10000,
        risk_fraction=0.005,
        max_positions=5,
        max_per_signal_fraction=0.0025,
    )
    assert result["portfolio_risk_cap"] == 50
    assert result["per_signal_risk_cap"] == 25
    assert result["total_risk_budget"] == 25
    assert result["allocations"][0]["risk_budget"] == 25
    assert result["allocations"][0]["risk_budget_pct_equity"] == 0.25


def test_allocator_per_signal_caps_do_not_exceed_portfolio_budget():
    signals = [
        {"symbol": f"PAIR{i}", "asset_class": "forex", "action": "buy", "score": 0.9}
        for i in range(4)
    ]
    result = allocate_signal_budgets(
        signals, equity=10000, risk_fraction=0.005,
        max_positions=5, max_per_signal_fraction=0.0025,
    )
    assert len(result["allocations"]) == 4
    assert all(item["risk_budget"] <= 25 for item in result["allocations"])
    assert sum(item["risk_budget"] for item in result["allocations"]) == pytest.approx(50)


def test_allocator_rejects_invalid_per_signal_cap():
    with pytest.raises(ValueError):
        allocate_signal_budgets([], 10000, max_per_signal_fraction=0)
    with pytest.raises(ValueError):
        allocate_signal_budgets([], 10000, max_per_signal_fraction=0.03)

def test_fx_pip_size_and_value():
    assert forex_pip_size("EURUSD") == 0.0001
    assert forex_pip_size("USDJPY") == 0.01
    assert forex_pip_value_per_unit("EURUSD", 1.08, 1.0) == 0.0001


def test_fx_units_respect_notional_cap():
    units = forex_units_for_paper_risk(
        "EURUSD", 10000, 0.0025, 20, 1.08, max_notional=1000
    )
    assert units <= 1000 / 1.08


def test_fx_quote_conversion_and_missing_cross_rate():
    assert fx_quote_to_account("EURUSD", 1.08, "USD") == 1.0
    assert fx_quote_to_account("USDJPY", 150.0, "USD") == pytest.approx(1 / 150.0)
    assert fx_quote_to_account("EURGBP", 0.85, "USD") is None
    assert fx_quote_to_account("EURGBP", 0.85, "USD", {"GBPUSD": 1.27}) == 1.27


def test_forex_helpers_accept_broker_symbol_suffixes():
    assert forex_pip_size("EURUSD.a") == 0.0001
    assert fx_quote_to_account("USDJPY.pro", 150.0, "USD") == pytest.approx(1 / 150.0)
