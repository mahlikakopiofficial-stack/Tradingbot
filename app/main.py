import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone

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
async def home():
    with open("app/static/index.html", encoding="utf-8") as page:
        return page.read()


@app.get("/api/health")
async def health():
    return {
        "status": "degraded" if market.errors else "ok",
        "paper_only": True,
        "auto_trading": auto.enabled,
        "timestamp": datetime.now(timezone.utc),
        "feed_errors": market.errors,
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
    snapshot = market.latest.get(
        f"{request.asset_class}:{request.symbol.upper()}"
    )
    if snapshot is None:
        raise HTTPException(400, "No market snapshot available")
    try:
        normalized = request.model_copy(update={"symbol": request.symbol.upper()})
        return broker.submit(normalized, snapshot, reason="manual_paper_order")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/backtest")
async def backtest(payload: dict):
    candles = payload.get("candles")
    try:
        return run_backtest(
            candles,
            initial_equity=float(payload.get("initial_equity", cfg.initial_equity)),
            risk_per_trade=float(payload.get("risk_per_trade", cfg.risk_per_trade)),
            max_position_notional=float(
                payload.get("max_position_notional", cfg.max_position_notional)
            ),
            fee_bps=float(payload.get("fee_bps", cfg.taker_fee_bps)),
            slippage_bps=float(payload.get("slippage_bps", cfg.sim_slippage_bps)),
            stop_atr_multiple=float(
                payload.get("stop_atr_multiple", cfg.stop_atr_multiple)
            ),
            target_atr_multiple=float(
                payload.get("target_atr_multiple", cfg.target_atr_multiple)
            ),
            trailing_atr_multiple=float(
                payload.get("trailing_atr_multiple", cfg.trailing_atr_multiple)
            ),
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
