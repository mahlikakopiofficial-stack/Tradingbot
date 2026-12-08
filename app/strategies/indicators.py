import math
def ema(v,n):
 if n<=0 or len(v)<n:return None
 a=2/(n+1);r=sum(v[:n])/n
 for x in v[n:]:r=a*x+(1-a)*r
 return r
def rsi(v,n=14):
 if len(v)<n+1:return None
 d=[v[i]-v[i-1] for i in range(1,len(v))][-n:]
 g=sum(max(x,0) for x in d)/n;l=sum(max(-x,0) for x in d)/n
 return 100.0 if l==0 and g else 50.0 if l==0 else 100-100/(1+g/l)
def atr_from_prices(v,n=14):
 if len(v)<n+1:return None
 return sum(abs(v[i]-v[i-1]) for i in range(len(v)-n,len(v)))/n
def bollinger(v,n=20,k=2):
 if len(v)<n:return None
 x=v[-n:];m=sum(x)/n;s=math.sqrt(sum((z-m)**2 for z in x)/n)
 return {"middle":m,"upper":m+k*s,"lower":m-k*s}
def macd(v,f=12,sl=26,sig=9):
 if len(v)<sl+sig:return None
 series=[ema(v[:i],f)-ema(v[:i],sl) for i in range(sl,len(v)+1)]
 line=series[-1];signal=ema(series,sig)
 return {"line":line,"signal":signal,"histogram":line-signal}
def imbalance(b,a):
 if b is None or a is None or b+a<=0:return None
 return max(-1,min(1,(b-a)/(b+a)))
def trade_pressure(b,s):
 t=b+s;return (b-s)/t if t>0 else None
def vwap(p,q):
 t=sum(q)
 return sum(x*y for x,y in zip(p,q))/t if p and len(p)==len(q) and t>0 else None
def zscore(x,h):
 if len(h)<3:return None
 m=sum(h)/len(h);s=math.sqrt(sum((z-m)**2 for z in h)/(len(h)-1))
 return (x-m)/s if s else None
def realized_volatility(r):
 if len(r)<2:return None
 m=sum(r)/len(r);return math.sqrt(sum((x-m)**2 for x in r)/(len(r)-1))
