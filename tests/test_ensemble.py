from app.strategies.indicators import ema,rsi,bollinger,atr_from_prices,macd
from app.strategies.ensemble import EnsembleStrategy
def test_ema():assert ema([1,2,3,4],3) is not None
def test_rsi():assert rsi(list(range(20)))==100
def test_bollinger():
 b=bollinger([float(x) for x in range(1,25)]);assert b["lower"]<b["middle"]<b["upper"]
def test_atr():assert atr_from_prices([float(x) for x in range(20)])>0
def test_macd():assert macd([float(x) for x in range(60)]) is not None
def test_warmup():assert EnsembleStrategy().evaluate([100.0]*10)["action"]=="hold"
