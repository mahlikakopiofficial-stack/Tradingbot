import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.auto_trader import AutoTrader
from app.backtest import run_backtest
from app.config import get_settings
from app.db import equity_history, list_orders
from app.market.service import MarketService
from app.models import PaperOrderRequest
from app.paper import PaperBroker
from app.portfolio import allocate_signal_budgets
from app.walkforward import walk_forward
from app.strategies.engine import StrategyEngine

cfg = get_settings()
market = MarketService()
broker = PaperBroker()
auto = AutoTrader(broker)
engine = StrategyEngine()


async def automation_loop():
    while True:
        for snapshot in list(market.latest.values()):
            broker.mark(snapshot)
            auto.process(snapshot)
        await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app):
    tasks = [
        asyncio.create_task(market.run()),
        asyncio.create_task(automation_loop()),
    ]
    yield
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title=cfg.app_name, lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.get("/", response_class=HTMLResponse)
def home():
    with open("app/static/index.html", encoding="utf-8") as page:
        return page.read()


@app.get("/api/health")
async def health():
    stale_feeds = market.stale_keys()
    status = "starting" if not market.latest and not market.errors else "ok"
    if market.errors or stale_feeds:
        status = "degraded"
    return {
        "status": status,
        "paper_only": True,
        "auto_trading": auto.enabled,
        "timestamp": datetime.now(UTC),
        "feed_errors": market.errors,
        "stale_feeds": stale_feeds,
    }


@app.get("/api/overview")
async def overview():
    return {
        "equity": broker.equity(),
        "cash": broker.cash,
        "realized_pnl": broker.realized,
        "gross_exposure": broker.gross(),
        "paper_only": True,
        "auto_trading": auto.enabled,
        "market_count": len(market.latest),
        "feed_errors": market.errors,
        "stale_feeds": market.stale_keys(),
    }


@app.get("/api/markets")
async def markets():
    return [
        snapshot.model_dump(mode="json") | {"spread_bps": snapshot.spread_bps}
        for snapshot in market.latest.values()
    ]


@app.get("/api/signals")
async def signals():
    return [
        engine.evaluate(
            snapshot,
            list(auto.history.get(f"{snapshot.asset_class}:{snapshot.symbol}", [])),
        ).model_dump(mode="json")
        for snapshot in market.latest.values()
    ]


@app.get("/api/automation")
async def automation():
    return {
        "enabled": auto.enabled,
        "paper_only": True,
        "events": auto.events,
        "positions": list(broker.positions.values()),
        "strategy": "EMA 9/21 + RSI 14 + MACD + Bollinger; sampled-quote ATR exits",
        "persistence": "SQLite runtime state",
    }


@app.get("/api/portfolio/allocation")
async def portfolio_allocation():
    candidates = []
    for snapshot in market.latest.values():
        key = f"{snapshot.asset_class}:{snapshot.symbol}"
        prices = list(auto.history.get(key, []))
        signal = auto.strategy.evaluate(prices, spread_bps=snapshot.spread_bps)
        candidates.append({
            "symbol": snapshot.symbol,
            "asset_class": snapshot.asset_class,
            "action": signal["action"],
            "score": signal["score"],
        })
    return allocate_signal_budgets(
        candidates, broker.equity(), cfg.risk_per_trade, max_positions=5
    )


@app.get("/api/orders")
async def orders():
    return list_orders()


@app.get("/api/positions")
async def positions():
    return list(broker.positions.values())


@app.get("/api/equity")
async def equity():
    return equity_history()


@app.post("/api/paper/order")
async def paper_order(request: PaperOrderRequest):
    snapshot = market.latest.get(f"{request.asset_class}:{request.symbol.upper()}")
    if snapshot is None:
        raise HTTPException(400, "No market snapshot available")
    try:
        normalized = request.model_copy(update={"symbol": request.symbol.upper()})
        return broker.submit(normalized, snapshot, reason="manual_paper_order")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _run_backtest(candles):
    return run_backtest(
        candles,
        initial_equity=cfg.initial_equity,
        risk_per_trade=cfg.risk_per_trade,
        max_position_notional=cfg.max_position_notional,
        fee_bps=cfg.taker_fee_bps,
        slippage_bps=cfg.sim_slippage_bps,
        stop_atr_multiple=cfg.stop_atr_multiple,
        target_atr_multiple=cfg.target_atr_multiple,
        trailing_atr_multiple=cfg.trailing_atr_multiple,
    )


@app.post("/api/backtest/walk-forward")
async def backtest_walk_forward(payload: dict):
    try:
        return walk_forward(
            payload.get("candles"),
            train_bars=payload.get("train_bars", 300),
            test_bars=payload.get("test_bars", 100),
            step_bars=payload.get("step_bars"),
            min_train_bars=payload.get("min_train_bars", 100),
            initial_equity=cfg.initial_equity,
            risk_per_trade=cfg.risk_per_trade,
            max_position_notional=cfg.max_position_notional,
            fee_bps=cfg.taker_fee_bps,
            slippage_bps=cfg.sim_slippage_bps,
            stop_atr_multiple=cfg.stop_atr_multiple,
            target_atr_multiple=cfg.target_atr_multiple,
            trailing_atr_multiple=cfg.trailing_atr_multiple,
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/backtest")
async def backtest(payload: dict):
    try:
        return _run_backtest(payload.get("candles"))
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/backtest/bybit/{symbol}")
async def backtest_bybit(symbol: str, interval: str = "15", limit: int = 200):
    try:
        candles = await market.crypto.candles(symbol.upper(), interval, limit)
        result = _run_backtest(candles)
        result["source"] = "Bybit public spot OHLCV"
        result["symbol"] = symbol.upper()
        result["interval"] = interval
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (RuntimeError, OSError, httpx.HTTPError) as exc:
        raise HTTPException(502, f"Historical crypto data unavailable: {exc}") from exc


@app.get("/api/backtest/mt5/{symbol}")
async def backtest_mt5(symbol: str, timeframe: str = "M15", limit: int = 200):
    try:
        candles = await market.fx.candles(symbol.upper(), timeframe, limit)
        result = _run_backtest(candles)
        result["source"] = "MetaTrader 5 read-only historical rates"
        result["symbol"] = symbol.upper()
        result["timeframe"] = timeframe.upper()
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(502, f"Historical FX data unavailable: {exc}") from exc
