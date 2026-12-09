import pytest
from pydantic import ValidationError

from app.config import Settings


def test_defaults_are_loopback_and_paper_only():
    settings = Settings(_env_file=None)
    assert settings.host == "127.0.0.1"
    assert settings.paper_only is True
    assert settings.auto_trade_enabled is False
    assert settings.fx_provider == "manual"


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.20", "example.com"])
def test_public_or_non_loopback_host_is_rejected(host):
    with pytest.raises(ValidationError, match="loopback"):
        Settings(_env_file=None, host=host)


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "::1"])
def test_loopback_hosts_are_accepted(host):
    settings = Settings(_env_file=None, host=host)
    assert settings.host in {"127.0.0.1", "::1"}


def test_live_mode_configuration_is_rejected():
    with pytest.raises(ValidationError, match="PAPER_ONLY"):
        Settings(_env_file=None, paper_only=False)


@pytest.mark.parametrize("kwargs", [
    {"risk_per_trade": 0},
    {"risk_per_trade": 0.03},
    {"max_portfolio_risk_fraction": 0.03},
    {"max_gross_exposure": 1.1},
    {"max_positions": 0},
    {"max_positions": 21},
    {"port": 80},
])
def test_unsafe_or_invalid_risk_and_runtime_settings_are_rejected(kwargs):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **kwargs)


def test_only_supported_fx_provider_is_accepted():
    assert Settings(_env_file=None, fx_provider="MT5").fx_provider == "mt5"
    with pytest.raises(ValidationError, match="FX_PROVIDER"):
        Settings(_env_file=None, fx_provider="unknown")
