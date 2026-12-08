from app.models import Signal
from app.strategies.indicators import imbalance,trade_pressure
from app.strategies.ensemble import EnsembleStrategy
class StrategyEngine:
 def __init__(self):self.ensemble=EnsembleStrategy()
 def evaluate(self,s,prices=None):
  d=imbalance(s.bid_depth,s.ask_depth) if s.depth_available else None
  f=trade_pressure(s.trade_buy_volume,s.trade_sell_volume)
  m,sp,v=s.mid,s.spread_bps,s.vwap
  edge=max(-1,min(1,(m-v)/v*100)) if m and v else None
  xs=[x for x in (d,f,edge) if x is not None];score=sum(xs)/len(xs) if xs else 0
  regime="unknown" if sp is None else "wide-spread" if sp>20 else "normal-spread"
  h=max(sp/2,1)/10000 if m and sp is not None else None
  trend=self.ensemble.evaluate(prices or [],sp)
  return Signal(symbol=s.symbol,asset_class=s.asset_class,score=max(-1,min(1,score)),regime=regime,components={"depth_imbalance":d,"trade_pressure":f,"vwap_edge":edge,"spread_bps":sp,"auto_strategy":trend},quote_bid=m*(1-h) if h else None,quote_ask=m*(1+h) if h else None,rationale=["Research signal only","Automatic strategy requires warm-up and risk approval"])
