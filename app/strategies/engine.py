from app.models import Signal
from app.strategies.ensemble import EnsembleStrategy
from app.strategies.indicators import imbalance, trade_pressure


class StrategyEngine:
    def __init__(self):
        self.ensemble = EnsembleStrategy()

    def evaluate(self, snapshot, prices=None):
        depth_imbalance = (
            imbalance(snapshot.bid_depth, snapshot.ask_depth)
            if snapshot.depth_available
            else None
        )
        flow_pressure = trade_pressure(
            snapshot.trade_buy_volume, snapshot.trade_sell_volume
        )
        mid, spread, volume_weighted_price = (
            snapshot.mid,
            snapshot.spread_bps,
            snapshot.vwap,
        )
        vwap_edge = (
            max(-1, min(1, (mid - volume_weighted_price) / volume_weighted_price * 100))
            if mid and volume_weighted_price
            else None
        )
        components = [
            value
            for value in (depth_imbalance, flow_pressure, vwap_edge)
            if value is not None
        ]
        score = sum(components) / len(components) if components else 0
        regime = (
            "unknown"
            if spread is None
            else "wide-spread"
            if spread > 20
            else "normal-spread"
        )
        half_spread = max(spread / 2, 1) / 10000 if mid and spread is not None else None
        trend_signal = self.ensemble.evaluate(prices or [], spread)

        return Signal(
            symbol=snapshot.symbol,
            asset_class=snapshot.asset_class,
            score=max(-1, min(1, score)),
            regime=regime,
            components={
                "depth_imbalance": depth_imbalance,
                "trade_pressure": flow_pressure,
                "vwap_edge": vwap_edge,
                "spread_bps": spread,
                "auto_strategy": trend_signal,
            },
            quote_bid=mid * (1 - half_spread) if half_spread else None,
            quote_ask=mid * (1 + half_spread) if half_spread else None,
            rationale=[
                "Research signal only",
                "Automatic strategy requires warm-up and risk approval",
            ],
        )
