from collections import defaultdict, deque
from datetime import UTC, datetime

from app.config import get_settings
from app.db import load_runtime_state, save_runtime_state
from app.models import PaperOrderRequest
from app.portfolio import allocate_signal_budgets
from app.strategies.daily_range_ema200 import DailyRangeEMA200Strategy


class AutoTrader:
    """Quote-sampled research strategy that can submit simulated orders only."""

    def __init__(self, broker):
        self.cfg = get_settings()
        self.broker = broker
        self.strategy = DailyRangeEMA200Strategy(max_spread_bps=self.cfg.max_spread_bps)
        saved = load_runtime_state("auto_trader", {}) or {}
        self.history = defaultdict(lambda: deque(maxlen=240))
        for key, values in saved.get("history", {}).items():
            self.history[key].extend(values[-240:])
        self.state = saved.get("state", {})
        self.last_seen = saved.get("last_seen", {})
        self.last_entry_candle = saved.get("last_entry_candle", {})
        self.events = saved.get("events", [])[-100:]
        self.enabled = bool(self.cfg.auto_trade_enabled and self.cfg.paper_only)

    def _persist(self):
        save_runtime_state("auto_trader", {
            "history": {key: list(values) for key, values in self.history.items()},
            "state": self.state,
            "last_seen": self.last_seen,
            "last_entry_candle": self.last_entry_candle,
            "events": self.events[-100:],
        })

    def event(self, kind, symbol, detail):
        self.events.insert(0, {
            "time": datetime.now(UTC).isoformat(),
            "type": kind,
            "symbol": symbol,
            "detail": detail,
        })
        self.events = self.events[:100]

    def _active_instrument_keys(self):
        keys = {
            self.broker.position_key(position.get("asset_class", "crypto"), position.get("symbol", ""))
            for position in self.broker.positions.values()
            if abs(float(position.get("quantity", 0.0))) > 1e-12
        }
        keys.update(
            self.broker.position_key(order.get("asset_class", "crypto"), order.get("symbol", ""))
            for order in self.broker.pending_orders
            if order.get("status") in ("open", "partially_filled")
            and float(order.get("remaining_quantity", order.get("quantity", 0.0))) > 1e-12
        )
        return keys

    def _portfolio_allocations(self, snapshots, candles_by_key):
        active_keys = self._active_instrument_keys()
        available_slots = self.cfg.max_positions - len(active_keys)
        if available_slots <= 0:
            return {"paper_only": True, "allocations": [], "total_risk_budget": 0.0}
        candidates = []
        for snapshot in snapshots:
            if snapshot.asset_class == "forex" and snapshot.spread_bps is None:
                continue
            key = f"{snapshot.asset_class}:{snapshot.symbol}"
            if self.broker.position_key(snapshot.asset_class, snapshot.symbol) in active_keys:
                continue
            signal = self.strategy.evaluate(
                candles_by_key.get(key, []), spread_bps=snapshot.spread_bps,
                allow_short=snapshot.asset_class == "forex",
            )
            if not signal.get("ready") or not signal.get("entry_allowed", False):
                continue
            candidates.append({
                "symbol": snapshot.symbol,
                "asset_class": snapshot.asset_class,
                "action": signal["action"],
                "score": signal["score"],
            })
        return allocate_signal_budgets(
            candidates,
            self.broker.equity(),
            risk_fraction=self.cfg.max_portfolio_risk_fraction,
            max_positions=available_slots,
            max_per_signal_fraction=self.cfg.risk_per_trade,
        )

    def process_batch(self, snapshots, candles_by_key=None):
        """Process fresh quotes against completed candles with one portfolio risk budget."""
        candles_by_key = candles_by_key or {}
        eligible = []
        for snapshot in snapshots:
            if not snapshot.mid or snapshot.mid <= 0:
                continue
            age = (datetime.now(UTC) - snapshot.timestamp).total_seconds()
            if age > 20 or age < -5:
                continue
            key = f"{snapshot.asset_class}:{snapshot.symbol}"
            stamp = snapshot.timestamp.isoformat()
            if self.last_seen.get(key) == stamp:
                continue
            self.last_seen[key] = stamp
            self.history[key].append(float(snapshot.mid))
            eligible.append(snapshot)

        allocations = self._portfolio_allocations(eligible, candles_by_key)
        by_key = {(item["asset_class"], item["symbol"]): item
                  for item in allocations["allocations"]}
        results = [self._process_snapshot(
            snapshot, by_key.get((snapshot.asset_class, snapshot.symbol)),
            candles_by_key.get(f"{snapshot.asset_class}:{snapshot.symbol}", []),
        ) for snapshot in eligible]
        self._persist()
        return results

    def process(self, snapshot, candles=None):
        key = f"{snapshot.asset_class}:{snapshot.symbol}"
        return (self.process_batch([snapshot], {key: candles or []}) or [None])[0]

    def _process_snapshot(self, snapshot, allocation, candles):
        if not self.enabled:
            return None
        if snapshot.asset_class == "forex" and snapshot.spread_bps is None:
            return {"action": "hold", "reason": "FX paper entry blocked: verified bid/ask is unavailable"}
        key = f"{snapshot.asset_class}:{snapshot.symbol}"
        signal = self.strategy.evaluate(
            candles, spread_bps=snapshot.spread_bps,
            allow_short=snapshot.asset_class == "forex",
        )
        position = self.broker.positions.get(
            self.broker.position_key(snapshot.asset_class, snapshot.symbol)
        )
        if position:
            direction = 1 if position["quantity"] > 0 else -1
            mid = snapshot.mid
            state = self.state.get(key)
            if not state:
                atr = signal.get("indicators", {}).get("atr14") or mid * 0.001
                state = {
                    "stop": position["average_price"] - direction * atr * self.cfg.stop_atr_multiple,
                    "target": position["average_price"] + direction * atr * self.cfg.target_atr_multiple,
                }
                self.state[key] = state
            atr = signal.get("indicators", {}).get("atr14")
            if atr:
                trailing = mid - direction * atr * self.cfg.trailing_atr_multiple
                state["stop"] = max(state["stop"], trailing) if direction > 0 else min(state["stop"], trailing)
            stopped = mid <= state["stop"] if direction > 0 else mid >= state["stop"]
            targeted = mid >= state["target"] if direction > 0 else mid <= state["target"]
            reversed_signal = signal["action"] == ("sell" if direction > 0 else "buy")
            if stopped or targeted or reversed_signal:
                reason = "stop_loss" if stopped else "take_profit" if targeted else "opposite_signal"
                try:
                    order = self.broker.close_position(snapshot, reason)
                except ValueError as exc:
                    self.event("blocked_exit", snapshot.symbol, str(exc))
                    return {"action": "blocked", "reason": str(exc)}
                self.state.pop(key, None)
                self.event("exit", snapshot.symbol, reason)
                return {"action": "exit", "reason": reason, "order": order}
            return {"action": "manage", "stop": state["stop"], "target": state["target"]}

        if self.broker.position_key(snapshot.asset_class, snapshot.symbol) in self._active_instrument_keys():
            return {"action": "hold", "reason": "An open or pending paper order already occupies this instrument slot"}
        if not signal["ready"] or not signal.get("entry_allowed", False) or signal["action"] not in ("buy", "sell"):
            return {"action": "hold", "signal": signal}
        # For crypto Spot, "sell" is exit-only and cannot create a short.
        if snapshot.asset_class == "crypto" and signal["action"] == "sell":
            return {"action": "hold", "reason": "Spot-only crypto mode cannot open short positions"}
        signal_timestamp = signal.get("indicators", {}).get("current_candle_timestamp")
        if signal_timestamp and self.last_entry_candle.get(key) == signal_timestamp:
            return {"action": "hold", "reason": "This completed signal candle was already processed"}
        if not allocation:
            return {"action": "hold", "reason": "No portfolio allocation for this signal"}
        atr = signal["indicators"]["atr14"]
        distance = atr * self.cfg.stop_atr_multiple
        if distance <= 0:
            return None
        try:
            conversion = self.broker._conversion(snapshot)
            quantity = min(
                allocation["risk_budget"] / (distance * conversion),
                self.cfg.max_position_notional / (snapshot.mid * conversion),
            )
            if quantity <= 0:
                return None
            request = PaperOrderRequest(
                symbol=snapshot.symbol, asset_class=snapshot.asset_class,
                side=allocation["action"], quantity=quantity, mode="paper"
            )
            order = self.broker.submit(request, snapshot, reason="automatic_entry")
            fill = order.get("fill_price") or snapshot.mid
            direction = 1 if allocation["action"] == "buy" else -1
            self.state[key] = {
                "stop": fill - direction * distance,
                "target": fill + direction * atr * self.cfg.target_atr_multiple,
            }
            if signal_timestamp:
                self.last_entry_candle[key] = signal_timestamp
            self.event("entry", snapshot.symbol, "5m EMA200 bullish cross with daily fixed-range volume profile recorded")
            return {"action": "entry", "order": order,
                    "stop": self.state[key]["stop"], "target": self.state[key]["target"]}
        except ValueError as exc:
            self.event("blocked", snapshot.symbol, str(exc))
            return {"action": "blocked", "reason": str(exc)}
