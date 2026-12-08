import asyncio
from contextlib import asynccontextmanager
from datetime import datetime,timezone
from fastapi import FastAPI,HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from app.config import get_settings
from app.db import list_orders,equity_history
from app.market.service import MarketService
from app.models import PaperOrderRequest
from app.paper import PaperBroker
from app.strategies.engine import StrategyEngine

cfg=get_settings();market=MarketService();broker=PaperBroker();engine=StrategyEngine()
@asynccontextmanager
async def lifespan(app):
 task=asyncio.create_task(market.run())
 yield
 task.cancel()
 try: await task
 except BaseException: pass
app=FastAPI(title=cfg.app_name,lifespan=lifespan)
app.mount("/static",StaticFiles(directory="app/static"),name="static")
@app.get("/",response_class=HTMLResponse)
async def home(): return open("app/static/index.html",encoding="utf-8").read()
@app.get("/api/health")
async def health(): return {"status":"ok","paper_only":True,"timestamp":datetime.now(timezone.utc)}
@app.get("/api/overview")
async def overview(): return {"equity":broker.equity(),"cash":broker.cash,"realized_pnl":broker.realized,"gross_exposure":broker.gross(),"paper_only":True,"market_count":len(market.latest),"feed_errors":market.errors}
@app.get("/api/markets")
async def markets(): return [s.model_dump(mode="json")|{"spread_bps":s.spread_bps} for s in market.latest.values()]
@app.get("/api/signals")
async def signals(): return [engine.evaluate(s).model_dump(mode="json") for s in market.latest.values()]
@app.get("/api/orders")
async def orders(): return list_orders()
@app.get("/api/positions")
async def positions(): return list(broker.positions.values())
@app.get("/api/equity")
async def equity(): return equity_history()
@app.post("/api/paper/order")
async def paper_order(req:PaperOrderRequest):
 snap=market.latest.get(f"{req.asset_class}:{req.symbol.upper()}")
 if snap is None: raise HTTPException(400,"No market snapshot available")
 try: return broker.submit(req.model_copy(update={"symbol":req.symbol.upper()}),snap)
 except ValueError as exc: raise HTTPException(400,str(exc)) from exc
