from datetime import datetime, timezone
from app.models import MarketSnapshot

class MT5ReadOnly:
 async def snapshot(self,symbol):
  try: import MetaTrader5 as mt5
  except ImportError as exc: raise RuntimeError("Install optional package: pip install -e '.[mt5]'") from exc
  if not mt5.initialize(): raise RuntimeError(f'MT5 initialize failed: {mt5.last_error()}')
  try:
   tick=mt5.symbol_info_tick(symbol)
   if tick is None: raise RuntimeError(f'No MT5 tick for {symbol}')
   return MarketSnapshot(symbol=symbol,asset_class='forex',bid=float(tick.bid),ask=float(tick.ask),last=float(tick.last) if tick.last else None,timestamp=datetime.fromtimestamp(tick.time,tz=timezone.utc),source='mt5-broker-quote',depth_available=False)
  finally: mt5.shutdown()
