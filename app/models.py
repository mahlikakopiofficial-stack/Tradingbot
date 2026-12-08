from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

AssetClass = Literal["crypto", "forex"]
Side = Literal["buy", "sell"]


class MarketSnapshot(BaseModel):
    symbol: str
    asset_class: AssetClass
    bid: float | None = None
    ask: float | None = None
    last: float | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    source: str = "unknown"
    depth_available: bool = False
    bid_depth: float | None = None
    ask_depth: float | None = None
    trade_buy_volume: float = 0
    trade_sell_volume: float = 0
    vwap: float | None = None
    quote_to_account: float | None = Field(default=None, gt=0)

    @property
    def mid(self):
        if self.bid and self.ask and self.bid > 0 and self.ask > 0:
            return (self.bid + self.ask) / 2
        return self.last

    @property
    def spread_bps(self):
        mid = self.mid
        if mid and self.bid is not None and self.ask is not None:
            return (self.ask - self.bid) / mid * 10000
        return None


class PaperOrderRequest(BaseModel):
    symbol: str
    asset_class: AssetClass
    side: Side
    quantity: float = Field(gt=0)
    order_type: Literal["market", "limit"] = "market"
    limit_price: float | None = Field(default=None, gt=0)
    post_only: bool = False
    mode: Literal["paper"] = "paper"


class Signal(BaseModel):
    symbol: str
    asset_class: AssetClass
    score: float
    regime: str
    components: dict
    quote_bid: float | None = None
    quote_ask: float | None = None
    rationale: list[str] = Field(default_factory=list)
