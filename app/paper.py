from datetime import datetime,timezone
from uuid import uuid4
from app.config import get_settings
from app.db import save_order,save_equity
from app.risk import RiskManager

class PaperBroker:
 def __init__(self):
  self.cfg=get_settings(); self.cash=self.cfg.initial_equity; self.positions={}; self.realized=0.0; self.risk=RiskManager()
 def gross(self): return sum(abs(p['quantity']*p['average_price']) for p in self.positions.values())
 def equity(self): return self.cash+sum(p['quantity']*p['average_price'] for p in self.positions.values())
 def submit(self,req,snapshot):
  if not self.cfg.paper_only or req.mode!='paper': raise ValueError('Paper-only mode; live execution is not implemented')
  if snapshot is None or snapshot.mid is None: raise ValueError('No valid market snapshot')
  mark=snapshot.ask if req.side=='buy' else snapshot.bid
  if mark is None: mark=snapshot.mid
  ok,reason=self.risk.check(req.quantity*mark,self.equity(),self.gross())
  if not ok: raise ValueError(reason)
  if req.order_type=='limit':
   if req.limit_price is None: raise ValueError('limit_price required')
   cross=req.limit_price>=mark if req.side=='buy' else req.limit_price<=mark
   status,fill=('filled',req.limit_price) if cross else ('open',None)
  else:
   slip=self.cfg.sim_slippage_bps/10000; status='filled'; fill=mark*(1+slip if req.side=='buy' else 1-slip)
  fee=req.quantity*fill*(self.cfg.maker_fee_bps if req.post_only else self.cfg.taker_fee_bps)/10000 if fill else 0
  if fill is not None:
   signed=req.quantity*(1 if req.side=='buy' else -1)
   old=self.positions.get(req.symbol,{'quantity':0.0,'average_price':0.0}); oldq,oldavg=old['quantity'],old['average_price']
   if oldq*signed<0: self.realized+=min(abs(oldq),abs(signed))*(fill-oldavg)*(1 if oldq>0 else -1)
   newq=oldq+signed
   if abs(newq)<1e-12: self.positions.pop(req.symbol,None)
   else:
    avg=(abs(oldq)*oldavg+abs(signed)*fill)/(abs(oldq)+abs(signed)) if oldq*signed>0 else (oldavg if oldq*signed<0 and abs(oldq)>abs(signed) else fill)
    self.positions[req.symbol]={'symbol':req.symbol,'asset_class':req.asset_class,'quantity':newq,'average_price':avg}
   self.cash-=signed*fill+fee
  order={'id':str(uuid4()),'symbol':req.symbol,'asset_class':req.asset_class,'side':req.side,'quantity':req.quantity,'order_type':req.order_type,'status':status,'fill_price':fill,'fee':fee,'created_at':datetime.now(timezone.utc).isoformat()}
  save_order(order); save_equity(self.equity(),self.cash,self.realized); return order
