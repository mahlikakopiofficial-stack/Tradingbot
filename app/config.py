from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MAHLIKA Institutional Trader"
    host: str = "127.0.0.1"
    port: int = 8000

    database_path: str = "data/mahlika.db"
    paper_only: bool = True
    # Deliberately disabled until the user explicitly reviews configuration later.
    auto_trade_enabled: bool = False

    initial_equity: float = 10000
    max_daily_loss: float = 0.02
    max_gross_exposure: float = 1.0
    max_position_notional: float = 1000

    risk_per_trade: float = 0.0025
    max_portfolio_risk_fraction: float = 0.005
    max_positions: int = 5
    stop_atr_multiple: float = 1.5
    target_atr_multiple: float = 2.25
    trailing_atr_multiple: float = 1.2

    max_spread_bps: float = 25
    taker_fee_bps: float = 6
    maker_fee_bps: float = 2
    sim_slippage_bps: float = 2
    paper_limit_order_ttl_seconds: int = Field(default=300, gt=0, le=86400)
    paper_fill_participation_rate: float = Field(default=0.10, gt=0, le=1)

    crypto_symbols: str = "BTCUSDT,ETHUSDT,SOLUSDT"
    fx_provider: str = "manual"
    fx_account_currency: str = "USD"
    fx_symbols: str = "EURUSD,GBPUSD,USDJPY,AUDUSD"

    @property
    def db_path(self):
        path = Path(self.database_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def symbols(self, asset):
        raw = self.crypto_symbols if asset == "crypto" else self.fx_symbols
        return [symbol.strip().upper() for symbol in raw.split(",") if symbol.strip()]


@lru_cache
def get_settings():
    return Settings()
