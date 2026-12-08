from datetime import datetime, timezone
from uuid import uuid4

from app.config import get_settings
from app.db import load_runtime_state, save_equity, save_order, save_runtime_state
from app.risk import RiskManager


class PaperBroker:
    """Persistent, fee-aware simulator. It deliberately has no live-order adapter."""

    def __init__(self):
        self.cfg = get_settings()
        state = load_runtime_state("paper_broker", {}) or {}
        self.cash = float(state.get("cash", self.cfg.initial_equity))
        self.positions = state.get("positions", {})
        self.realized = float(state.get("realized", 0.0))
        self.risk = RiskManager(state.get("risk", {}))

    def _persist(self, record_equity=False):
        save_runtime_state(
            "paper_broker",
            {
                "cash": self.cash,
                "positions": self.positions,
                "realized": self.realized,
                "risk": self.risk.snapshot(),
            },
        )
        if record_equity:
            save_equity(self.equity(), self.cash, self.realized)

    def gross(self):
        return sum(abs(p["quantity"] * p["mark_price"]) for p in self.positions.values())

    def equity(self):
        return self.cash + sum(
            p["quantity"] * p["mark_price"] for p in self.positions.values()
        )

    def mark(self, snapshot):
        position = self.positions.get(snapshot.symbol)
        if position and snapshot.mid and snapshot.mid > 0:
            position["mark_price"] = snapshot.mid
            self._persist(record_equity=True)

    def submit(self, request, snapshot, reason="paper_simulation"):
        if not self.cfg.paper_only or request.mode != "paper":
            raise ValueError("Paper-only mode; live execution is not implemented")
        if snapshot is None or snapshot.mid is None or snapshot.mid <= 0:
            raise ValueError("No valid market snapshot")
        age = (datetime.now(timezone.utc) - snapshot.timestamp).total_seconds()
        if age > 20 or age < -5:
            raise ValueError("Market data is stale or timestamp is invalid")

        mark = snapshot.ask if request.side == "buy" else snapshot.bid
        if mark is None or mark <= 0:
            mark = snapshot.mid
        old = self.positions.get(
            request.symbol,
            {"quantity": 0.0, "average_price": 0.0, "mark_price": mark},
        )
        signed = request.quantity * (1 if request.side == "buy" else -1)
        old_notional = abs(old["quantity"] * mark)
        new_quantity = old["quantity"] + signed
        projected_notional = abs(new_quantity * mark)

        # A close or reduction is always permitted, including during risk lockout.
        if projected_notional > old_notional + 1e-12:
            incremental = projected_notional - old_notional
            approved, message = self.risk.check(
                incremental,
                self.equity(),
                self.gross(),
                projected_position=projected_notional,
                stale=False,
            )
            if not approved:
                raise ValueError(message)

        if request.order_type == "limit":
            if request.limit_price is None:
                raise ValueError("limit_price required")
            crosses = (
                request.limit_price >= mark
                if request.side == "buy"
                else request.limit_price <= mark
            )
            status = "filled" if crosses else "open"
            fill = request.limit_price if crosses else None
        else:
            slippage = self.cfg.sim_slippage_bps / 10000
            status = "filled"
            fill = mark * (1 + slippage if request.side == "buy" else 1 - slippage)

        fee = (
            request.quantity
            * fill
            * (
                self.cfg.maker_fee_bps
                if request.post_only
                else self.cfg.taker_fee_bps
            )
            / 10000
            if fill is not None
            else 0.0
        )

        if fill is not None:
            if old["quantity"] * signed < 0:
                closed_quantity = min(abs(old["quantity"]), abs(signed))
                self.realized += (
                    closed_quantity
                    * (fill - old["average_price"])
                    * (1 if old["quantity"] > 0 else -1)
                )
            if abs(new_quantity) < 1e-12:
                self.positions.pop(request.symbol, None)
            else:
                if old["quantity"] * signed > 0:
                    average = (
                        abs(old["quantity"]) * old["average_price"]
                        + abs(signed) * fill
                    ) / (abs(old["quantity"]) + abs(signed))
                elif old["quantity"] * signed < 0 and abs(old["quantity"]) > abs(signed):
                    average = old["average_price"]
                else:
                    average = fill
                self.positions[request.symbol] = {
                    "symbol": request.symbol,
                    "asset_class": request.asset_class,
                    "quantity": new_quantity,
                    "average_price": average,
                    "mark_price": snapshot.mid,
                }
            self.cash -= signed * fill + fee

        order = {
            "id": str(uuid4()),
            "symbol": request.symbol,
            "asset_class": request.asset_class,
            "side": request.side,
            "quantity": request.quantity,
            "order_type": request.order_type,
            "status": status,
            "fill_price": fill,
            "fee": fee,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "reason": reason,
        }
        save_order(order)
        self._persist(record_equity=True)
        return order

    def close_position(self, snapshot, reason):
        position = self.positions.get(snapshot.symbol)
        if not position:
            raise ValueError("No open position")
        from app.models import PaperOrderRequest

        side = "sell" if position["quantity"] > 0 else "buy"
        request = PaperOrderRequest(
            symbol=snapshot.symbol,
            asset_class=position["asset_class"],
            side=side,
            quantity=abs(position["quantity"]),
            mode="paper",
        )
        return self.submit(request, snapshot, reason=reason)
