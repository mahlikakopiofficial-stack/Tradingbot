from math import isfinite


def forex_pip_size(symbol):
    """Return conventional FX pip size; JPY quote pairs use 0.01."""
    pair = str(symbol).upper()
    if len(pair) != 6 or not pair.isalpha():
        raise ValueError("FX symbol must be a six-letter currency pair")
    return 0.01 if pair.endswith("JPY") else 0.0001


def forex_pip_value_per_unit(symbol, price, quote_to_account=1.0):
    """Pip value expressed in account currency per base-currency unit.

    quote_to_account converts one unit of the quote currency into the
    account currency. Supply the conversion explicitly for non-USD accounts.
    """
    price = float(price)
    conversion = float(quote_to_account)
    if not isfinite(price) or price <= 0 or not isfinite(conversion) or conversion <= 0:
        raise ValueError("Price and quote conversion must be positive and finite")
    return forex_pip_size(symbol) * conversion


def forex_units_for_paper_risk(symbol, equity, risk_fraction, stop_pips,
                               price, quote_to_account=1.0, max_notional=None):
    equity = float(equity)
    risk_fraction = float(risk_fraction)
    stop_pips = float(stop_pips)
    if not 0 < risk_fraction <= 0.02 or equity <= 0 or stop_pips <= 0:
        raise ValueError("Invalid paper risk, equity or stop distance")
    pip_value = forex_pip_value_per_unit(symbol, price, quote_to_account)
    units = equity * risk_fraction / (stop_pips * pip_value)
    if max_notional is not None:
        cap = float(max_notional)
        if not isfinite(cap) or cap <= 0:
            raise ValueError("max_notional must be positive and finite")
        units = min(units, cap / float(price))
    return units
