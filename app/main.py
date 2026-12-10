import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.auto_trader import AutoTrader
from app.backtest import run_daily_ema_backtest
from app.config import get_settings
from app.db import equity_history, list_orders
from app.market.service import MarketService
from app.models import PaperOrderRequest
from app.paper import PaperBroker
from app.portfolio import allocate_signal_budgets
from app.strategies.engine import StrategyEngine
from app.walkforward import walk_forward

cfg = get_settings()
market = MarketService()
broker = PaperBroker()
auto = AutoTrader(broker)
engine = StrategyEngine()


async def automation_loop():
    while True:
        try:
            snapshots = list(market.latest.values())
            for snapshot in snapshots:
                broker.mark(snapshot)
                broker.process_pending(snapshot)
            auto.process_batch(snapshots, market.candle_history)
        except Exception as exc:  # noqa: BLE001 - keep monitoring loop alive after transient faults
            auto.event("loop_error", "system", str(exc))
            try:
                auto._persist()
            except Exception as persist_exc:  # noqa: BLE001 - keep the monitoring loop alive
                auto.event("persistence_error", "system", str(persist_exc))
        await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app):
    tasks = [asyncio.create_task(market.run()), asyncio.create_task(automation_loop())]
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
    stale = market.stale_keys()
    status = "starting" if not market.latest and not market.errors else "ok"
    if market.errors or stale:
        status = "degraded"
    return {
        "status": status, "paper_only": True, "auto_trading": auto.enabled,
        "timestamp": datetime.now(UTC), "feed_errors": market.errors,
        "stale_feeds": stale,
    }


@app.get("/api/overview")
async def overview():
    return {
        "equity": broker.equity(), "cash": broker.cash,
        "realized_pnl": broker.realized, "gross_exposure": broker.gross(),
        "risk_locked": broker.risk.locked, "paper_only": True,
        "auto_trading": auto.enabled, "market_count": len(market.latest),
        "feed_errors": market.errors, "stale_feeds": market.stale_keys(),
    }


@app.get("/api/markets")
async def markets():
    return [snapshot.model_dump(mode="json") | {"spread_bps": snapshot.spread_bps}
            for snapshot in market.latest.values()]


@app.get("/api/signals")
async def signals():
    return [engine.evaluate(
        snapshot, market.candle_history.get(f"{snapshot.asset_class}:{snapshot.symbol}", [])
    ).model_dump(mode="json") for snapshot in market.latest.values()]


@app.get("/api/chart/{asset_class}/{symbol}")
async def instrument_chart(asset_class: str, symbol: str):
    asset = asset_class.strip().lower()
    if asset not in {"crypto", "forex"}:
        raise HTTPException(400, "asset_class must be crypto or forex")
    key = f"{asset}:{symbol.strip().upper()}"
    candles = market.multi_timeframe_history.get(f"{key}:5", [])
    if not candles:
        raise HTTPException(404, "No 5-minute candle history is available for this instrument.")
    snapshot = market.latest.get(key)
    if snapshot is None:
        raise HTTPException(404, "No current market snapshot is available.")
    signal = engine.evaluate(snapshot, candles)
    return {
        "paper_only": True, "symbol": symbol.strip().upper(),
        "asset_class": asset, "timeframe": "5m",
        "candles": candles[-180:],
        "strategy": signal.components.get("daily_range_ema200", {}),
    }


@app.get("/api/automation")
async def automation():
    return {
        "enabled": auto.enabled, "paper_only": True, "events": auto.events,
        "positions": list(broker.positions.values()),
        "pending_orders": broker.pending_orders,
        "strategy": "Daily fixed-range Volume Profile POC/VAH/VAL + 5m EMA200 long-only cross; bearish EMA200 state exits longs",
        "strategy_parameters": {"ema_period": 200, "timeframe": "5m", "profile_bins": 32, "value_area_fraction": 0.70, "direction": "long_only"},
        "strategy_timeframe": cfg.strategy_timeframe,
        "market_timeframes": cfg.timeframe_list,
        "multi_timeframe_history": {key: len(value) for key, value in market.multi_timeframe_history.items()},
        "completed_candle_history": {
            key: len(value) for key, value in market.candle_history.items()
        },
        "persistence": "SQLite runtime state",
        "startup_default": "disabled until configuration review",
    }


@app.get("/api/portfolio/allocation")
async def portfolio_allocation():
    active_keys = auto._active_instrument_keys()
    available_slots = cfg.max_positions - len(active_keys)
    if available_slots <= 0:
        return {
            "paper_only": True,
            "allocations": [],
            "total_risk_budget": 0.0,
            "portfolio_risk_cap": round(broker.equity() * cfg.max_portfolio_risk_fraction, 8),
        }
    candidates = []
    for snapshot in market.latest.values():
        if snapshot.asset_class == "forex" and snapshot.spread_bps is None:
            continue
        key = f"{snapshot.asset_class}:{snapshot.symbol}"
        if broker.position_key(snapshot.asset_class, snapshot.symbol) in active_keys:
            continue
        signal = auto.strategy.evaluate(
            market.candle_history.get(key, []),
            spread_bps=snapshot.spread_bps,
            allow_short=snapshot.asset_class == "forex",
        )
        if not signal.get("ready") or not signal.get("entry_allowed", False):
            continue
        candidates.append({
            "symbol": snapshot.symbol, "asset_class": snapshot.asset_class,
            "action": signal["action"], "score": signal["score"],
        })
    return allocate_signal_budgets(
        candidates,
        broker.equity(),
        risk_fraction=cfg.max_portfolio_risk_fraction,
        max_positions=available_slots,
        max_per_signal_fraction=cfg.risk_per_trade,
    )



@app.get("/api/risk")
async def risk_status():
    equity_value = broker.equity()
    risk_state = broker.risk.snapshot()
    daily_drawdown = 0.0
    if risk_state["day_start"] > 0:
        daily_drawdown = max(0.0, (risk_state["day_start"] - equity_value) / risk_state["day_start"])
    return {
        "paper_only": True,
        "locked": broker.risk.locked,
        "day": risk_state["day"],
        "day_start_equity": risk_state["day_start"],
        "equity": equity_value,
        "daily_drawdown_fraction": daily_drawdown,
        "daily_loss_limit_fraction": cfg.max_daily_loss,
        "max_gross_exposure_multiple": cfg.max_gross_exposure,
        "max_position_notional": cfg.max_position_notional,
        "max_portfolio_risk_fraction": cfg.max_portfolio_risk_fraction,
        "max_positions": cfg.max_positions,
        "auto_trade_enabled": auto.enabled,
    }


@app.get("/api/readiness")
async def readiness():
    expected_market_keys = [
        f"crypto:{symbol}" for symbol in cfg.symbols("crypto")
    ]
    expected_candle_keys = list(expected_market_keys)
    if cfg.fx_provider in {"mt5", "public"}:
        fx_keys = [f"forex:{symbol}" for symbol in cfg.symbols("forex")]
        expected_market_keys.extend(fx_keys)
        expected_candle_keys.extend(fx_keys)

    missing_markets = [key for key in expected_market_keys if key not in market.latest]
    missing_candles = [
        key for key in expected_candle_keys
        if len(market.candle_history.get(key, [])) < 50
    ]
    stale = [key for key in market.stale_keys() if key in expected_market_keys]
    relevant_error_keys = set(expected_market_keys) | {
        f"candles:{key}" for key in expected_candle_keys
    }
    relevant_errors = {
        key: value for key, value in market.errors.items()
        if key in relevant_error_keys
    }
    ready = not missing_markets and not missing_candles and not stale and not relevant_errors
    return {
        "ready_to_configure": ready,
        "runtime_configured": bool(market.latest) and not missing_markets,
        "paper_only": True,
        "automatic_entries_enabled": auto.enabled,
        "automation_default": "disabled",
        "fx_provider": cfg.fx_provider,
        "expected_market_feeds": expected_market_keys,
        "missing_market_feeds": missing_markets,
        "feeds_seen": len(market.latest),
        "candle_histories_seen": len(market.candle_history),
        "configured_timeframes": cfg.timeframe_list,
        "multi_timeframe_histories_seen": len(market.multi_timeframe_history),
        "missing_candle_history": missing_candles,
        "stale_feeds": stale,
        "feed_errors": relevant_errors,
        "external_checks_required": [
            "Windows MT5 read-only smoke test" if cfg.fx_provider == "mt5"
            else "Public FX feed freshness and quote-conversion review" if cfg.fx_provider == "public"
            else "MT5 setup and symbol mapping before adding forex data",
            "SQLite backup and restore drill on the target machine",
            "Multi-hour reconnect and browser visual check on the target machine",
            "Review daily fixed-range profile and 5m EMA200 signals on completed target-market candles",
        ],
    }


@app.get("/api/timeframes")
async def timeframe_status():
    expected = [
        f"{asset}:{symbol}:{interval}"
        for asset in ("crypto", "forex")
        for symbol in cfg.symbols(asset)
        for interval in cfg.timeframe_list
        if asset == "crypto" or cfg.fx_provider in {"public", "mt5"}
    ]
    return {
        "configured": cfg.timeframe_list,
        "strategy_timeframe": cfg.strategy_timeframe,
        "history_counts": {key: len(market.multi_timeframe_history.get(key, [])) for key in expected},
        "missing": [key for key in expected if key not in market.multi_timeframe_history],
        "paper_only": True,
    }


@app.get("/api/orders")
async def orders():
    return list_orders()


@app.delete("/api/paper/order/{order_id}")
async def cancel_paper_order(order_id: str):
    try:
        return broker.cancel_order(order_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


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


def _run_backtest(candles, allow_short=False):
    # Compatibility argument is intentionally ignored: this strategy is long-only.
    del allow_short
    return run_daily_ema_backtest(
        candles, initial_equity=cfg.initial_equity,
        max_position_notional=cfg.max_position_notional,
        fee_bps=cfg.taker_fee_bps, slippage_bps=cfg.sim_slippage_bps,
        spread_bps=10.0,
    )


@app.post("/api/backtest/walk-forward")
async def backtest_walk_forward(payload: dict):
    try:
        allow_short = payload.get("allow_short", False)
        if not isinstance(allow_short, bool):
            raise TypeError("allow_short must be a boolean.")
        return walk_forward(
            payload.get("candles"), train_bars=payload.get("train_bars", 300),
            test_bars=payload.get("test_bars", 100), step_bars=payload.get("step_bars"),
            min_train_bars=payload.get("min_train_bars", 200),
            initial_equity=cfg.initial_equity,
            max_position_notional=cfg.max_position_notional, fee_bps=cfg.taker_fee_bps,
            slippage_bps=cfg.sim_slippage_bps, spread_bps=10.0,
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/backtest")
async def backtest(payload: dict):
    try:
        allow_short = payload.get("allow_short", False)
        if not isinstance(allow_short, bool):
            raise TypeError("allow_short must be a boolean.")
        return _run_backtest(payload.get("candles"), allow_short=allow_short)
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/backtest/bybit/{symbol}")
async def backtest_bybit(symbol: str, interval: str = "5", limit: int = 500):
    if interval != "5":
        raise HTTPException(400, "The active EMA200 strategy backtest only supports 5-minute candles.")
    try:
        candles = await market.crypto.candles(symbol.upper(), interval, limit)
        result = _run_backtest(candles)
        result.update({"source": "Bybit public spot OHLCV", "symbol": symbol.upper(),
                       "interval": interval})
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (RuntimeError, OSError, httpx.HTTPError) as exc:
        raise HTTPException(502, f"Historical crypto data unavailable: {exc}") from exc


@app.get("/api/backtest/fx/{symbol}")
async def backtest_public_fx(symbol: str, interval: str = "5", limit: int = 500):
    if interval != "5":
        raise HTTPException(400, "The active EMA200 strategy backtest only supports 5-minute candles.")
    try:
        candles = await market.public_fx.candles(symbol.upper(), interval, limit)
        result = _run_backtest(candles, allow_short=True)
        result.update({
            "source": "Yahoo Finance public indicative FX OHLC",
            "symbol": symbol.upper(), "interval": interval,
            "volume_note": "FX volume may be absent or tick volume; it is not centralized traded volume.",
        })
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (RuntimeError, OSError, httpx.HTTPError) as exc:
        raise HTTPException(502, f"Public FX historical data unavailable: {exc}") from exc


@app.get("/api/backtest/mt5/{symbol}")
async def backtest_mt5(symbol: str, timeframe: str = "M5", limit: int = 500):
    if timeframe.upper() != "M5":
        raise HTTPException(400, "The active EMA200 strategy backtest only supports M5 candles.")
    try:
        candles = await market.fx.candles(symbol.upper(), timeframe, limit)
        result = _run_backtest(candles, allow_short=True)
        result.update({"source": "MetaTrader 5 read-only historical rates",
                       "symbol": symbol.upper(), "timeframe": timeframe.upper()})
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(502, f"Historical FX data unavailable: {exc}") from exc
