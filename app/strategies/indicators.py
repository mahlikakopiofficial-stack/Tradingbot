import math

def imbalance(bid,ask):
 if bid is None or ask is None or bid+ask<=0: return None
 return max(-1,min(1,(bid-ask)/(bid+ask)))
def trade_pressure(buy,sell):
 total=buy+sell; return (buy-sell)/total if total>0 else None
def vwap(prices,volumes):
 total=sum(volumes)
 if not prices or len(prices)!=len(volumes) or total<=0: return None
 return sum(p*v for p,v in zip(prices,volumes))/total
def zscore(value,history):
 if len(history)<3: return None
 mean=sum(history)/len(history); sd=math.sqrt(sum((x-mean)**2 for x in history)/(len(history)-1))
 return (value-mean)/sd if sd else None
def realized_volatility(returns):
 if len(returns)<2: return None
 mean=sum(returns)/len(returns)
 return math.sqrt(sum((x-mean)**2 for x in returns)/(len(returns)-1))
