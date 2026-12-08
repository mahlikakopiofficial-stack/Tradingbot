from app.models import Signal
from app.strategies.indicators import imbalance,trade_pressure

class StrategyEngine:
 def evaluate(self,s):
  depth=imbalance(s.bid_depth,s.ask_depth) if s.depth_available else None
  flow=trade_pressure(s.trade_buy_volume,s.trade_sell_volume)
  mid,spread,vwap_value=s.mid,s.spread_bps,s.vwap
  edge=max(-1,min(1,(mid-vwap_value)/vwap_value*100)) if mid and vwap_value else None
  available=[x for x in (depth,flow,edge) if x is not None]
  score=sum(available)/len(available) if available else 0.0
  regime='unknown' if spread is None else ('wide-spread' if spread>20 else 'normal-spread')
  half=max(spread/2,1)/10000 if mid and spread is not None else None
  return Signal(symbol=s.symbol,asset_class=s.asset_class,score=max(-1,min(1,score)),regime=regime,components={'depth_imbalance':depth,'trade_pressure':flow,'vwap_edge':edge,'spread_bps':spread},quote_bid=mid*(1-half) if half else None,quote_ask=mid*(1+half) if half else None,rationale=['Indicative research score only','Unavailable inputs remain null'])
