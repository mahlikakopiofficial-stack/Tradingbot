import asyncio, json
from datetime import datetime, timezone
import httpx, websockets
from app.models import MarketSnapshot

class BybitPublic:
 REST='https://api.bybit.com/v5/market/orderbook'
 WS='wss://stream.bybit.com/v5/public/spot'
 async def snapshot(self,symbol):
  async with httpx.AsyncClient(timeout=12) as c:
   r=await c.get(self.REST,params={'category':'spot','symbol':symbol,'limit':50}); r.raise_for_status()
  body=r.json()
  if body.get('retCode') != 0: raise RuntimeError(body.get('retMsg','Bybit error'))
  book=body['result']; return self.parse_book(symbol,book.get('b',[]),book.get('a',[]))
 def parse_book(self,symbol,bids,asks):
  if not bids or not asks: raise RuntimeError('Empty order book')
  return MarketSnapshot(symbol=symbol,asset_class='crypto',bid=float(bids[0][0]),ask=float(asks[0][0]),timestamp=datetime.now(timezone.utc),source='bybit-public',depth_available=True,bid_depth=sum(float(p)*float(q) for p,q in bids),ask_depth=sum(float(p)*float(q) for p,q in asks))
 async def stream(self,symbol,callback):
  async with websockets.connect(self.WS,ping_interval=20,ping_timeout=20) as ws:
   await ws.send(json.dumps({'op':'subscribe','args':[f'orderbook.50.{symbol}']}))
   async for raw in ws:
    d=json.loads(raw).get('data')
    if d and d.get('b') and d.get('a'): await callback(self.parse_book(symbol,d['b'],d['a']))
 async def run_stream(self,symbol,callback):
  while True:
   try: await self.stream(symbol,callback)
   except asyncio.CancelledError: raise
   except Exception: await asyncio.sleep(5)
