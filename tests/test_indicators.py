from app.strategies.indicators import imbalance,trade_pressure,vwap,zscore
def test_imbalance(): assert imbalance(75,25)==.5 and imbalance(None,1) is None
def test_flow(): assert trade_pressure(70,30)==.4 and trade_pressure(0,0) is None
def test_vwap(): assert vwap([10,20],[1,3])==17.5
def test_zscore(): assert zscore(3,[1,2,3,4]) is not None
