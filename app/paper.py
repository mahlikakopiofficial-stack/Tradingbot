from datetime import datetime,timezone
from uuid import uuid4
from app.config import get_settings
from app.db import save_order,save_equity
from app.risk import RiskManager
class PaperBroker:
 def __init__(self):
  self.cfg=get_settings();self.cash=self.cfg.initial_equity;self.positions={};self.realized=0.0;self.risk=RiskManager()
 def gross(self):return sum(abs(p["quantity"]*p["mark_price"]) for p in self.positions.values())
 def equity(self):return self.cash+sum(p["quantity"]*p["mark_price"] for p in self.positions.values())
 def mark(self,snapshot):
  p=self.positions.get(snapshot.symbol)
  if p and snapshot.mid:p["mark_price"]=snapshot.mid
 def submit(self,req,snapshot):
  if not self.cfg.paper_only or req.mode!="paper":raise ValueError("Paper-only mode; live execution is not implemented")
  if snapshot is None or snapshot.mid is None:raise ValueError("No valid snapshot")
  mark=snapshot.ask if req.side=="buy" else snapshot.bid
  if mark is None:mark=snapshot.mid
  old=self.positions.get(req.symbol,{"quantity":0.0,"average_price":0.0,"mark_price":mark})
  signed=req.quantity*(1 if req.side=="buy" else -1)
  current_notional=abs(old["quantity"]*mark);projected_notional=abs((old["quantity"]+signed)*mark)
  # Risk lockouts must never prevent a reducing/closing order.
  if projected_notional>current_notional:
   ok,reason=self.risk.check(req.quantity*mark,self.equity(),max(0,self.gross()-current_notional))
   if not ok:raise ValueError(reason)
  if req.order_type=="limit":
   if req.limit_price is None:raise ValueError("limit_price required")
   cross=req.limit_price>=mark if req.side=="buy" else req.limit_price<=mark
   status,fill=("filled",req.limit_price) if cross else ("open",None)
  else:
   slip=self.cfg.sim_slippage_bps/10000;status="filled";fill=mark*(1+slip if req.side=="buy" else 1-slip)
  fee=req.quantity*fill*(self.cfg.maker_fee_bps if req.post_only else self.cfg.taker_fee_bps)/10000 if fill else 0
  if fill is not None:
   if old["quantity"]*signed<0:self.realized+=min(abs(old["quantity"]),abs(signed))*(fill-old["average_price"])*(1 if old["quantity"]>0 else -1)
   newq=old["quantity"]+signed
   if abs(newq)<1e-12:self.positions.pop(req.symbol,None)
   else:
    avg=(abs(old["quantity"])*old["average_price"]+abs(signed)*fill)/(abs(old["quantity"])+abs(signed)) if old["quantity"]*signed>0 else (old["average_price"] if old["quantity"]*signed<0 and abs(old["quantity"])>abs(signed) else fill)
    self.positions[req.symbol]={"symbol":req.symbol,"asset_class":req.asset_class,"quantity":newq,"average_price":avg,"mark_price":snapshot.mid}
   self.cash-=signed*fill+fee
  order={"id":str(uuid4()),"symbol":req.symbol,"asset_class":req.asset_class,"side":req.side,"quantity":req.quantity,"order_type":req.order_type,"status":status,"fill_price":fill,"fee":fee,"created_at":datetime.now(timezone.utc).isoformat(),"reason":"paper_simulation"}
  save_order(order);save_equity(self.equity(),self.cash,self.realized);return order
 def close_position(self,snapshot,reason):
  p=self.positions.get(snapshot.symbol)
  if not p:raise ValueError("No open position")
  from app.models import PaperOrderRequest
  side="sell" if p["quantity"]>0 else "buy"
  req=PaperOrderRequest(symbol=snapshot.symbol,asset_class=p["asset_class"],side=side,quantity=abs(p["quantity"]),mode="paper")
  order=self.submit(req,snapshot);order["reason"]=reason;return order
