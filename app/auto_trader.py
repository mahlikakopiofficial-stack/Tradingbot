from collections import defaultdict,deque
from datetime import datetime,timezone
from app.config import get_settings
from app.models import PaperOrderRequest
from app.strategies.ensemble import EnsembleStrategy
class AutoTrader:
 def __init__(self,broker):
  self.cfg=get_settings();self.broker=broker;self.strategy=EnsembleStrategy()
  self.history=defaultdict(lambda:deque(maxlen=240));self.state={};self.events=[]
  self.enabled=self.cfg.auto_trade_enabled and self.cfg.paper_only
 def event(self,kind,symbol,detail):
  self.events.insert(0,{"time":datetime.now(timezone.utc).isoformat(),"type":kind,"symbol":symbol,"detail":detail});self.events=self.events[:100]
 def process(self,snapshot):
  if not self.enabled or not snapshot.mid or snapshot.mid<=0:return None
  if (datetime.now(timezone.utc)-snapshot.timestamp).total_seconds()>20:return None
  key=f"{snapshot.asset_class}:{snapshot.symbol}";prices=self.history[key];prices.append(snapshot.mid)
  signal=self.strategy.evaluate(list(prices),snapshot.spread_bps);pos=self.broker.positions.get(snapshot.symbol)
  if pos:
   direction=1 if pos["quantity"]>0 else -1;mid=snapshot.mid;st=self.state.get(key)
   if not st:
    atr=signal.get("indicators",{}).get("atr14_proxy",mid*.001)
    st={"stop":pos["average_price"]-direction*atr*self.cfg.stop_atr_multiple,"target":pos["average_price"]+direction*atr*self.cfg.target_atr_multiple};self.state[key]=st
   atr=signal.get("indicators",{}).get("atr14_proxy")
   if atr:
    trail=mid-direction*atr*self.cfg.trailing_atr_multiple
    st["stop"]=max(st["stop"],trail) if direction>0 else min(st["stop"],trail)
   stop=(mid<=st["stop"]) if direction>0 else (mid>=st["stop"])
   target=(mid>=st["target"]) if direction>0 else (mid<=st["target"])
   reverse=signal["action"]=="sell" if direction>0 else signal["action"]=="buy"
   if stop or target or reverse:
    reason="stop_loss" if stop else "take_profit" if target else "opposite_signal"
    order=self.broker.close_position(snapshot,reason);self.state.pop(key,None);self.event("exit",snapshot.symbol,reason)
    return {"action":"exit","reason":reason,"order":order}
   return {"action":"manage","stop":st["stop"],"target":st["target"]}
  if not signal["ready"] or signal["action"] not in ("buy","sell"):return {"action":"hold","signal":signal}
  atr=signal["indicators"]["atr14_proxy"];distance=atr*self.cfg.stop_atr_multiple
  if distance<=0:return None
  qty=min(self.broker.equity()*self.cfg.risk_per_trade/distance,self.cfg.max_position_notional/snapshot.mid)
  req=PaperOrderRequest(symbol=snapshot.symbol,asset_class=snapshot.asset_class,side=signal["action"],quantity=qty,mode="paper")
  try:
   order=self.broker.submit(req,snapshot);fill=order.get("fill_price") or snapshot.mid;direction=1 if signal["action"]=="buy" else -1
   self.state[key]={"stop":fill-direction*distance,"target":fill+direction*atr*self.cfg.target_atr_multiple}
   self.event("entry",snapshot.symbol,signal["reason"])
   return {"action":"entry","order":order,"stop":self.state[key]["stop"],"target":self.state[key]["target"]}
  except ValueError as exc:self.event("blocked",snapshot.symbol,str(exc));return {"action":"blocked","reason":str(exc)}
