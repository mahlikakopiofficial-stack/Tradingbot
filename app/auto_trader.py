from collections import defaultdict, deque
from datetime import UTC, datetime

from app.config import get_settings
from app.db import load_runtime_state, save_runtime_state
from app.models import PaperOrderRequest
from app.strategies.ensemble import EnsembleStrategy


class AutoTrader:
    """Quote-sampled research strategy that can submit simulated orders only."""

    def __init__(self, broker):
        self.cfg = get_settings()
        self.broker = broker
        self.strategy = EnsembleStrategy()
        saved = load_runtime_state("auto_trader", {}) or {}
        self.history = defaultdict(lambda: deque(maxlen=240))
        for key, values in saved.get("history", {}).items():
            self.history[key].extend(values[-240:])
        self.state = saved.get("state", {})
        self.last_seen = saved.get("last_seen", {})
        self.events = saved.get("events", [])[-100:]
        self.enabled = bool(self.cfg.auto_trade_enabled and self.cfg.paper_only)

    def _persist(self):
        save_runtime_state(
            "auto_trader",
            {
                "history": {key: list(values) for key, values in self.history.items()},
                "state": self.state,
                "last_seen": self.last_seen,
                "events": self.events[-100:],
            },
        )

    def event(self, kind, symbol, detail):
        self.events.insert(
            0,
            {
                "time": datetime.now(UTC).isoformat(),
                "type": kind,
                "symbol": symbol,
                "detail": detail,
            },
        )
        self.events = self.events[:100]

    def process(self, snapshot):
        if not self.enabled or not snapshot.mid or snapshot.mid <= 0:
            return None
        age = (datetime.now(UTC) - snapshot.timestamp).total_seconds()
        if age > 20 or age < -5:
            return None

        key = f"{snapshot.asset_class}:{snapshot.symbol}"
        stamp = snapshot.timestamp.isoformat()
        if self.last_seen.get(key) == stamp:
            return None
        self.last_seen[key] = stamp
        prices = self.history[key]
        prices.append(float(snapshot.mid))
        signal = self.strategy.evaluate(list(prices), snapshot.spread_bps)
        position = self.broker.positions.get(\n            self.broker.position_key(snapshot.asset_class, snapshot.symbol)\n        )

        if position:
            direction = 1 if position["quantity"] > 0 else -1
            mid = snapshot.mid
            state = self.state.get(key)
            if not state:
                atr = signal.get("indicators", {}).get("atr14_proxy") or mid * 0.001
                state = {
                    "stop": position["average_price"]
                    - direction * atr * self.cfg.stop_atr_multiple,
                    "target": position["average_price"]
                    + direction * atr * self.cfg.target_atr_multiple,
                }
                self.state[key] = state

            atr = signal.get("indicators", {}).get("atr14_proxy")
            if atr:
                trailing = mid - direction * atr * self.cfg.trailing_atr_multiple
                state["stop"] = (
                    max(state["stop"], trailing)
                    if direction > 0
                    else min(state["stop"], trailing)
                )

            stopped = mid <= state["stop"] if direction > 0 else mid >= state["stop"]
            targeted = mid >= state["target"] if direction > 0 else mid <= state["target"]
            reversed_signal = (
                signal["action"] == "sell"
                if direction > 0
                else signal["action"] == "buy"
            )
            if stopped or targeted or reversed_signal:
                reason = (
                    "stop_loss"
                    if stopped
                    else "take_profit"
                    if targeted
                    else "opposite_signal"
                )
                order = self.broker.close_position(snapshot, reason)
                self.state.pop(key, None)
                self.event("exit", snapshot.symbol, reason)
                self._persist()
                return {"action": "exit", "reason": reason, "order": order}

            self._persist()
            return {"action": "manage", "stop": state["stop"], "target": state["target"]}

        if not signal["ready"] or signal["action"] not in ("buy", "sell"):
            self._persist()
            return {"action": "hold", "signal": signal}

        atr = signal["indicators"]["atr14_proxy"]
        distance = atr * self.cfg.stop_atr_multiple
        if distance <= 0:
            return None
        quantity = min(
            self.broker.equity() * self.cfg.risk_per_trade / distance,
            self.cfg.max_position_notional / snapshot.mid,
        )
        if quantity <= 0:
            return None

        request = PaperOrderRequest(
            symbol=snapshot.symbol,
            asset_class=snapshot.asset_class,
            side=signal["action"],
            quantity=quantity,
            mode="paper",
        )
        try:
            order = self.broker.submit(request, snapshot, reason="automatic_entry")
            fill = order.get("fill_price") or snapshot.mid
            direction = 1 if signal["action"] == "buy" else -1
            self.state[key] = {
                "stop": fill - direction * distance,
                "target": fill
                + direction * atr * self.cfg.target_atr_multiple,
            }
            self.event("entry", snapshot.symbol, signal["reason"])
            self._persist()
            return {
                "action": "entry",
                "order": order,
                "stop": self.state[key]["stop"],
                "target": self.state[key]["target"],
            }
        except ValueError as exc:
            self.event("blocked", snapshot.symbol, str(exc))
            self._persist()
            return {"action": "blocked", "reason": str(exc)}
