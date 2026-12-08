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
from app.auto_trader import AutoTrader
from app.strategies.engine import StrategyEngine
cfg=get_settings();market=MarketService();broker=PaperBroker();auto=AutoTrader(broker);engine=StrategyEngine()
async def automation_loop():
 while True:
  for snap in list(market.latest.values()):
   broker.mark(snap);auto.process(snap)
  await asyncio.sleep(5)
@asynccontextmanager
async def lifespan(app):
 tasks=[asyncio.create_task(market.run()),asyncio.create_task(automation_loop())]
 yield
 for task in tasks:task.cancel()
 await asyncio.gather(*tasks,return_exceptions=True)
app=FastAPI(title=cfg.app_name,lifespan=lifespan)
app.mount("/static",StaticFiles(directory="app/static"),name="static")
@app.get("/",response_class=HTMLResponse)
async def home():return open("app/static/index.html",encoding="utf-8").read()
@app.get("/api/health")
async def health():return {"status":"ok","paper_only":True,"auto_trading":auto.enabled,"timestamp":datetime.now(timezone.utc)}
@app.get("/api/overview")
async def overview():return {"equity":broker.equity(),"cash":broker.cash,"realized_pnl":broker.realized,"gross_exposure":broker.gross(),"paper_only":True,"auto_trading":auto.enabled,"market_count":len(market.latest),"feed_errors":market.errors}
@app.get("/api/markets")
async def markets():return [s.model_dump(mode="json")|{"spread_bps":s.spread_bps} for s in market.latest.values()]
@app.get("/api/signals")
async def signals():return [engine.evaluate(s,list(auto.history.get(f"{s.asset_class}:{s.symbol}",[]))).model_dump(mode="json") for s in market.latest.values()]
@app.get("/api/automation")
async def automation():return {"enabled":auto.enabled,"paper_only":True,"events":auto.events,"positions":list(broker.positions.values()),"strategy":"EMA9/21 + RSI14 + MACD + Bollinger + sampled ATR exits"}
@app.get("/api/orders")
async def orders():return list_orders()
@app.get("/api/positions")
async def positions():return list(broker.positions.values())
@app.get("/api/equity")
async def equity():return equity_history()
@app.post("/api/paper/order")
async def paper_order(req:PaperOrderRequest):
 snap=market.latest.get(f"{req.asset_class}:{req.symbol.upper()}")
 if snap is None:raise HTTPException(400,"No market snapshot available")
 try:return broker.submit(req.model_copy(update={"symbol":req.symbol.upper()}),snap)
 except ValueError as exc:raise HTTPException(400,str(exc)) from exc
