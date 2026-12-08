import asyncio
from app.config import get_settings
from app.db import save_snapshot
from app.market.bybit import BybitPublic
from app.market.mt5 import MT5ReadOnly
class MarketService:
 def __init__(self):
  self.cfg=get_settings();self.latest={};self.errors={};self.crypto=BybitPublic();self.fx=MT5ReadOnly()
 async def _store(self,snap):
  key=f"{snap.asset_class}:{snap.symbol}";self.latest[key]=snap;self.errors.pop(key,None);save_snapshot(snap)
 async def _one(self,symbol,asset,adapter):
  key=f"{asset}:{symbol}"
  try:await self._store(await adapter.snapshot(symbol))
  except Exception as exc:self.errors[key]=str(exc)
 async def _fx_loop(self):
  while True:
   await asyncio.gather(*(self._one(s,"forex",self.fx) for s in self.cfg.symbols("forex")))
   await asyncio.sleep(5)
 async def run(self):
  jobs=[]
  for symbol in self.cfg.symbols("crypto"):
   await self._one(symbol,"crypto",self.crypto)
   jobs.append(asyncio.create_task(self.crypto.run_stream(symbol,self._store)))
  if self.cfg.fx_provider.lower()=="mt5":jobs.append(asyncio.create_task(self._fx_loop()))
  else:
   for symbol in self.cfg.symbols("forex"):self.errors[f"forex:{symbol}"]="Set FX_PROVIDER=mt5; no live FX source configured."
  try:await asyncio.gather(*jobs)
  finally:
   for task in jobs:task.cancel()
   await asyncio.gather(*jobs,return_exceptions=True)
