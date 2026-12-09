from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MAHLIKA Institutional Trader"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1024, le=65535)

    database_path: str = "data/mahlika.db"
    paper_only: bool = True
    # Deliberately disabled until the user explicitly reviews configuration later.
    auto_trade_enabled: bool = False

    initial_equity: float = Field(default=10000, gt=0)
    max_daily_loss: float = Field(default=0.02, gt=0, le=0.10)
    max_gross_exposure: float = Field(default=1.0, gt=0, le=1.0)
    max_position_notional: float = Field(default=1000, gt=0)

    risk_per_trade: float = Field(default=0.0025, gt=0, le=0.02)
    max_portfolio_risk_fraction: float = Field(default=0.005, gt=0, le=0.02)
    max_positions: int = Field(default=5, ge=1, le=20)
    stop_atr_multiple: float = Field(default=1.5, gt=0, le=20)
    target_atr_multiple: float = Field(default=2.25, gt=0, le=50)
    trailing_atr_multiple: float = Field(default=1.2, gt=0, le=20)

    # Primary completed-candle volume-profile/liquidity-sweep entry model.
    vp_lookback: int = Field(default=100, ge=50, le=500)
    vp_bins: int = Field(default=32, ge=8, le=200)
    vp_value_area_fraction: float = Field(default=0.70, ge=0.5, le=0.9)
    liquidity_swing_window: int = Field(default=3, ge=2, le=10)
    liquidity_cluster_tolerance_pct: float = Field(default=0.0015, ge=0.0001, le=0.02)
    entry_volume_multiple: float = Field(default=1.20, ge=1.0, le=5.0)
    entry_zone_tolerance_pct: float = Field(default=0.003, ge=0.0001, le=0.02)
    strategy_timeframe: str = "15"
    strategy_history_limit: int = Field(default=200, ge=100, le=500)
    candle_refresh_seconds: int = Field(default=60, ge=15, le=3600)

    max_spread_bps: float = Field(default=25, gt=0, le=500)
    taker_fee_bps: float = Field(default=6, ge=0, le=500)
    maker_fee_bps: float = Field(default=2, ge=0, le=500)
    sim_slippage_bps: float = Field(default=2, ge=0, le=500)
    paper_limit_order_ttl_seconds: int = Field(default=300, gt=0, le=86400)
    paper_fill_participation_rate: float = Field(default=0.10, gt=0, le=1)

    crypto_symbols: str = "BTCUSDT,ETHUSDT,SOLUSDT"
    fx_provider: str = "manual"
    fx_account_currency: str = "USD"
    fx_symbols: str = "EURUSD,GBPUSD,USDJPY,AUDUSD"

    @field_validator("host")
    @classmethod
    def require_loopback_host(cls, value):
        normalized = value.strip().lower()
        if normalized == "localhost":
            return "127.0.0.1"
        try:
            address = ip_address(normalized)
        except ValueError as exc:
            raise ValueError("HOST must be localhost or a loopback IP address.") from exc
        if not address.is_loopback:
            raise ValueError("HOST must be localhost or a loopback IP address; public binding is disabled.")
        return normalized

    @field_validator("paper_only")
    @classmethod
    def require_paper_mode(cls, value):
        if value is not True:
            raise ValueError("PAPER_ONLY must remain true; live execution is not supported.")
        return value

    @field_validator("fx_provider")
    @classmethod
    def validate_fx_provider(cls, value):
        normalized = value.strip().lower()
        if normalized not in {"manual", "mt5"}:
            raise ValueError("FX_PROVIDER must be either 'manual' or 'mt5'.")
        return normalized

    @field_validator("strategy_timeframe")
    @classmethod
    def validate_strategy_timeframe(cls, value):
        allowed = {"1", "3", "5", "15", "30", "60", "120", "240", "360", "720", "D", "W", "M"}
        if value not in allowed:
            raise ValueError("Unsupported Bybit strategy timeframe.")
        return value

    @property
    def db_path(self):
        path = Path(self.database_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def strategy_parameters(self):
        return {
            "lookback": self.vp_lookback,
            "bins": self.vp_bins,
            "value_area_fraction": self.vp_value_area_fraction,
            "swing_window": self.liquidity_swing_window,
            "cluster_tolerance_pct": self.liquidity_cluster_tolerance_pct,
            "volume_multiple": self.entry_volume_multiple,
            "zone_tolerance_pct": self.entry_zone_tolerance_pct,
            "max_spread_bps": self.max_spread_bps,
        }

    def symbols(self, asset):
        raw = self.crypto_symbols if asset == "crypto" else self.fx_symbols
        return [symbol.strip().upper() for symbol in raw.split(",") if symbol.strip()]


@lru_cache
def get_settings():
    return Settings()
