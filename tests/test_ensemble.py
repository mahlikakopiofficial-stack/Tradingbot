from app.strategies.ensemble import EnsembleStrategy
from app.strategies.indicators import atr_from_prices, bollinger, ema, macd, rsi


def test_ema():
    assert ema([1, 2, 3, 4], 3) is not None


def test_rsi():
    assert rsi(list(range(20))) == 100


def test_bollinger():
    bands = bollinger([float(value) for value in range(1, 25)])
    assert bands["lower"] < bands["middle"] < bands["upper"]


def test_atr():
    assert atr_from_prices([float(value) for value in range(20)]) > 0


def test_macd():
    assert macd([float(value) for value in range(60)]) is not None


def test_warmup():
    assert EnsembleStrategy().evaluate([100.0] * 10)["action"] == "hold"
