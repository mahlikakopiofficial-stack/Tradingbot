import asyncio
from app.config import get_settings
from app.db import save_snapshot
from app.market.bybit import BybitPublic
from app.market.mt5 import MT5ReadOnly

class MarketService:
 def __init__(self):
  self.cfg=get_settings(); self.latest={}; self.errors={}; self.crypto=BybitPublic(); self.fx=MT5ReadOnly()
 async def _one(self,symbol,asset,adapter):
  key=f'{asset}:{symbol}'
  try:
   snap=await adapter.snapshot(symbol); self.latest[key]=snap; self.errors.pop(key,None); save_snapshot(snap)
  except Exception as exc: self.errors[key]=str(exc)
 async def refresh_once(self):
  jobs=[self._one(s,'crypto',self.crypto) for s in self.cfg.symbols('crypto')]
  if self.cfg.fx_provider.lower()=='mt5': jobs += [self._one(s,'forex',self.fx) for s in self.cfg.symbols('forex')]
  else:
   for s in self.cfg.symbols('forex'): self.errors[f'forex:{s}']='Set FX_PROVIDER=mt5; no live FX source configured.'
  await asyncio.gather(*jobs)
 async def run(self):
  while True:
   await self.refresh_once(); await asyncio.sleep(5)
