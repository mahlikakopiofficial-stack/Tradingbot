from app.config import get_settings
from app.strategies.indicators import ema,rsi,atr_from_prices,bollinger,macd
class EnsembleStrategy:
 def __init__(self):self.cfg=get_settings()
 def evaluate(self,prices,spread_bps=None):
  if len(prices)<35:return {"ready":False,"action":"hold","score":0.0,"reason":"Warming up: 35 samples required","indicators":{}}
  f=ema(prices,9);s=ema(prices,21);momentum=rsi(prices,14);atr=atr_from_prices(prices,14);bb=bollinger(prices,20);mc=macd(prices)
  if any(x is None for x in (f,s,momentum,atr,bb,mc)) or atr<=0:return {"ready":False,"action":"hold","score":0.0,"reason":"Indicators unavailable","indicators":{}}
  trend=1 if f>s else -1;mom=1 if mc["histogram"]>0 else -1 if mc["histogram"]<0 else 0
  mean=-1 if prices[-1]>bb["upper"] else 1 if prices[-1]<bb["lower"] else 0
  score=.50*trend+.35*mom+.15*mean
  if spread_bps is not None and spread_bps>self.cfg.max_spread_bps:action="hold";reason="Spread filter"
  elif score>=.65 and 48<momentum<72:action="buy";reason="EMA trend and MACD momentum confirm"
  elif score<=-.65 and 28<momentum<52:action="sell";reason="EMA downtrend and MACD confirm"
  else:action="hold";reason="No aligned entry"
  return {"ready":True,"action":action,"score":round(score,4),"reason":reason,"indicators":{"ema9":f,"ema21":s,"rsi14":momentum,"atr14_proxy":atr,"macd":mc,"bollinger":bb,"samples":len(prices)}}
