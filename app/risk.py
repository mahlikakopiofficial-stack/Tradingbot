from app.config import get_settings

class RiskManager:
 def __init__(self): self.cfg=get_settings(); self.day_start=self.cfg.initial_equity; self.locked=False
 def check(self,notional,equity,gross,stale=False):
  if not self.cfg.paper_only: return False,'PAPER_ONLY safety lock must remain enabled'
  if stale: return False,'Market data is stale'
  if self.locked: return False,'Daily risk lockout active'
  if notional<=0 or notional>self.cfg.max_position_notional: return False,'Maximum paper notional exceeded'
  if gross+notional>equity*self.cfg.max_gross_exposure: return False,'Gross exposure cap reached'
  if equity<=self.day_start*(1-self.cfg.max_daily_loss): self.locked=True; return False,'Daily loss limit reached'
  return True,'approved for simulation'
