from datetime import UTC, datetime, timedelta
from math import isfinite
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
        # Namespace positions by asset class so identical tickers in crypto
        # and FX cannot overwrite or net against one another. Migrate older
        # symbol-only state using the asset_class stored in each position.
        self.positions = {}
        for old_key, position in (state.get("positions", {}) or {}).items():
            asset_class = position.get("asset_class", "crypto")
            symbol = position.get("symbol", old_key).upper()
            self.positions[self.position_key(asset_class, symbol)] = position
        self.realized = float(state.get("realized", 0.0))
        self.risk = RiskManager(state.get("risk", {}))
        for position in self.positions.values():
            if position.get("asset_class") == "forex" and not position.get("quote_to_account"):
                symbol = position.get("symbol", "").upper()
                mark = float(position.get("mark_price", 0))
                if symbol.endswith("USD"):
                    position["quote_to_account"] = 1.0
                elif symbol.startswith("USD") and mark > 0:
                    position["quote_to_account"] = 1.0 / mark
            position.setdefault("entry_conversion", position.get("quote_to_account", 1.0))
        self.pending_orders = load_runtime_state("paper_pending_orders", []) or []

    @staticmethod
    def _conversion(snapshot):
        if snapshot.asset_class == "crypto" and snapshot.symbol.upper().endswith("USDT"):
            return 1.0
        rate = snapshot.quote_to_account
        if rate is None or not isfinite(float(rate)) or float(rate) <= 0:
            raise ValueError("Missing quote-to-account conversion; FX paper order blocked.")
        return float(rate)

    def _persist_pending(self):
        save_runtime_state("paper_pending_orders", self.pending_orders)

    @staticmethod
    def position_key(asset_class, symbol):
        return f"{asset_class}:{symbol.upper()}"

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
        positions = sum(abs(p["quantity"] * p["mark_price"] * float(p.get("quote_to_account") or 1.0)) for p in self.positions.values())
        reserved = sum(float(o.get("remaining_quantity", o.get("quantity", 0))) * float(o.get("limit_price", 0)) * float(o.get("quote_to_account", 1.0)) for o in self.pending_orders)
        return positions + reserved

    def equity(self):
        return self.cash + sum(p["quantity"] * p["mark_price"] * float(p.get("quote_to_account") or 1.0) for p in self.positions.values())

    def mark(self, snapshot):
        age = (datetime.now(UTC) - snapshot.timestamp).total_seconds()
        if age > 20 or age < -5 or not snapshot.mid or snapshot.mid <= 0:
            return False
        position = self.positions.get(
            self.position_key(snapshot.asset_class, snapshot.symbol)
        )
        if position:
            try:
                position["quote_to_account"] = self._conversion(snapshot)
            except ValueError:
                return False
            position["mark_price"] = snapshot.mid
            self._persist(record_equity=True)
            return True
        return False

    def submit(self, request, snapshot, reason="paper_simulation", fill_price_override=None):
        if not self.cfg.paper_only or request.mode != "paper":
            raise ValueError("Paper-only mode; live execution is not implemented")
        if snapshot is None or snapshot.mid is None or snapshot.mid <= 0:
            raise ValueError("No valid market snapshot")
        age = (datetime.now(UTC) - snapshot.timestamp).total_seconds()
        if age > 20 or age < -5:
            raise ValueError("Market data is stale or timestamp is invalid")

        if request.asset_class != snapshot.asset_class or request.symbol.upper() != snapshot.symbol.upper():
            raise ValueError("Order and market snapshot instrument do not match")
        conversion = self._conversion(snapshot)
        mark = snapshot.ask if request.side == "buy" else snapshot.bid
        if mark is None or mark <= 0:
            mark = snapshot.mid
        position_key = self.position_key(request.asset_class, request.symbol)
        old = self.positions.get(
            position_key,
            {"quantity": 0.0, "average_price": 0.0, "mark_price": mark,
             "entry_fee_remaining": 0.0},
        )
        signed = request.quantity * (1 if request.side == "buy" else -1)
        old_quantity = float(old["quantity"])
        new_quantity = old_quantity + signed
        if request.asset_class == "crypto" and new_quantity < -1e-12:
            raise ValueError("Crypto Spot paper mode does not support borrowing or short positions.")
        old_conversion = float(old.get("quote_to_account") or conversion)
        entry_conversion = float(old.get("entry_conversion") or old_conversion)
        old_notional = abs(old_quantity * float(old.get("mark_price", mark)) * old_conversion)
        projected_notional = abs(new_quantity * mark * conversion)

        # Any increase in exposure, including crossing through zero into a
        # new opposite-side position, is checked as a fresh position.
        increases_exposure = (
            new_quantity != 0
            and (
                old_quantity == 0
                or old_quantity * new_quantity < 0
                or abs(new_quantity) > abs(old_quantity)
            )
        )
        if increases_exposure:
            # Count each instrument once across open positions and unfilled
            # resting limits. Adding to an existing instrument uses its slot;
            # reducing or closing exposure never consumes a new slot.
            active_keys = {
                self.position_key(position.get("asset_class", "crypto"), position.get("symbol", ""))
                for position in self.positions.values()
                if abs(float(position.get("quantity", 0.0))) > 1e-12
            }
            active_keys.update(
                self.position_key(order.get("asset_class", "crypto"), order.get("symbol", ""))
                for order in self.pending_orders
                if order.get("status") in ("open", "partially_filled")
                and float(order.get("remaining_quantity", order.get("quantity", 0.0))) > 1e-12
            )
            if position_key not in active_keys and len(active_keys) >= self.cfg.max_positions:
                raise ValueError("Maximum open paper positions reached.")
            portfolio_without_symbol = max(0.0, self.gross() - old_notional)
            approved, message = self.risk.check(
                projected_notional,
                self.equity(),
                portfolio_without_symbol,
                projected_position=projected_notional,
                stale=False,
            )
            if not approved:
                raise ValueError(message)

        if fill_price_override is not None:
            fill = float(fill_price_override)
            if fill <= 0:
                raise ValueError("Fill price must be positive")
        elif request.order_type == "limit":
            if request.limit_price is None:
                raise ValueError("limit_price required")
            crosses = request.limit_price >= mark if request.side == "buy" else request.limit_price <= mark
            if not crosses:
                now = datetime.now(UTC)
                order = {
                    "id": str(uuid4()), "symbol": request.symbol,
                    "asset_class": request.asset_class, "side": request.side,
                    "quantity": request.quantity, "remaining_quantity": request.quantity,
                    "filled_quantity": 0.0, "order_type": "limit",
                    "limit_price": request.limit_price, "post_only": request.post_only,
                    "status": "open", "created_at": now.isoformat(),
                    "expires_at": (now + timedelta(seconds=self.cfg.paper_limit_order_ttl_seconds)).isoformat(),
                    "reason": reason, "fills": [], "quote_to_account": conversion,
                }
                self.pending_orders.append(order)
                save_order(order)
                self._persist_pending()
                return order
            if request.post_only:
                raise ValueError("A crossing post-only limit order would take liquidity.")
            fill = request.limit_price
        else:
            slippage = self.cfg.sim_slippage_bps / 10000
            fill = mark * (1 + slippage if request.side == "buy" else 1 - slippage)

        fee_rate = (
            self.cfg.maker_fee_bps if request.post_only else self.cfg.taker_fee_bps
        ) / 10000
        fee = request.quantity * fill * conversion * fee_rate

        realized_delta = 0.0
        remaining_entry_fee = float(old.get("entry_fee_remaining", 0.0))
        if old_quantity * signed < 0:
            closed_quantity = min(abs(old_quantity), abs(signed))
            close_fraction = closed_quantity / abs(old_quantity)
            allocated_entry_fee = remaining_entry_fee * close_fraction
            exit_fee = fee * (closed_quantity / abs(signed))
            gross_pnl = closed_quantity * (fill * conversion - old["average_price"] * entry_conversion) * (1 if old_quantity > 0 else -1)
            realized_delta = gross_pnl - allocated_entry_fee - exit_fee
            remaining_entry_fee -= allocated_entry_fee

        self.realized += realized_delta
        if abs(new_quantity) < 1e-12:
            self.positions.pop(position_key, None)
        elif old_quantity * signed > 0:
            total_quantity = abs(old_quantity) + abs(signed)
            average = (
                abs(old_quantity) * old["average_price"] + abs(signed) * fill
            ) / total_quantity
            self.positions[position_key] = {
                "symbol": request.symbol,
                "asset_class": request.asset_class,
                "quantity": new_quantity,
                "average_price": average,
                "mark_price": snapshot.mid,
                "entry_fee_remaining": remaining_entry_fee + fee,
                "quote_to_account": conversion,
                "entry_conversion": (abs(old_quantity) * entry_conversion + abs(signed) * conversion) / total_quantity,
            }
        elif old_quantity * signed < 0 and abs(old_quantity) > abs(signed):
            self.positions[position_key] = {
                **old,
                "quantity": new_quantity,
                "mark_price": snapshot.mid,
                "entry_fee_remaining": remaining_entry_fee,
                "quote_to_account": conversion,
            }
        else:
            # Flat-to-open or reversal: only the unallocated fee belongs to
            # the newly opened residual position.
            residual_fee = fee * (abs(new_quantity) / abs(signed))
            self.positions[position_key] = {
                "symbol": request.symbol,
                "asset_class": request.asset_class,
                "quantity": new_quantity,
                "average_price": fill,
                "mark_price": snapshot.mid,
                "entry_fee_remaining": residual_fee,
                "quote_to_account": conversion,
                "entry_conversion": conversion,
            }

        self.cash -= signed * fill * conversion + fee
        order = {
            "id": str(uuid4()),
            "symbol": request.symbol,
            "asset_class": request.asset_class,
            "side": request.side,
            "quantity": request.quantity,
            "order_type": request.order_type,
            "status": "filled",
            "fill_price": fill,
            "fee": fee,
            "quote_to_account": conversion,
            "created_at": datetime.now(UTC).isoformat(),
            "reason": reason,
        }
        save_order(order)
        self._persist(record_equity=True)
        return order

    def close_position(self, snapshot, reason):
        position = self.positions.get(
            self.position_key(snapshot.asset_class, snapshot.symbol)
        )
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

    
    def cancel_order(self, order_id):
        for index, order in enumerate(self.pending_orders):
            if order["id"] == order_id:
                cancelled = self.pending_orders.pop(index)
                cancelled["status"] = "cancelled"
                cancelled["cancelled_at"] = datetime.now(UTC).isoformat()
                save_order(cancelled)
                self._persist_pending()
                return cancelled
        raise ValueError("No open paper order with that id")

    def process_pending(self, snapshot):
        """Process resting paper limits using conservative displayed-depth participation."""
        age = (datetime.now(UTC) - snapshot.timestamp).total_seconds()
        if age > 20 or age < -5 or not snapshot.mid or snapshot.mid <= 0:
            return []
        results = []
        for order in list(self.pending_orders):
            if (order["asset_class"], order["symbol"]) != (snapshot.asset_class, snapshot.symbol):
                continue
            if datetime.fromisoformat(order["expires_at"]) <= datetime.now(UTC):
                self.pending_orders.remove(order)
                order["status"] = "expired"
                order["expired_at"] = datetime.now(UTC).isoformat()
                save_order(order)
                self._persist_pending()
                results.append(order)
                continue
            quote = snapshot.ask if order["side"] == "buy" else snapshot.bid
            crossed = quote is not None and (quote <= order["limit_price"] if order["side"] == "buy" else quote >= order["limit_price"])
            if not crossed or not snapshot.depth_available:
                continue
            quote_depth = snapshot.ask_depth if order["side"] == "buy" else snapshot.bid_depth
            if quote_depth is None or quote_depth <= 0:
                continue
            capacity = quote_depth / snapshot.mid * self.cfg.paper_fill_participation_rate
            quantity = min(float(order["remaining_quantity"]), capacity)
            if quantity <= 1e-12:
                continue
            self.pending_orders.remove(order)
            self._persist_pending()
            from app.models import PaperOrderRequest
            request = PaperOrderRequest(
                symbol=order["symbol"], asset_class=order["asset_class"],
                side=order["side"], quantity=quantity, post_only=True, mode="paper"
            )
            try:
                fill = self.submit(request, snapshot, reason="resting_limit_fill",
                                   fill_price_override=float(quote))
            except ValueError:
                self.pending_orders.append(order)
                self._persist_pending()
                continue
            order["filled_quantity"] = float(order["filled_quantity"]) + quantity
            order["remaining_quantity"] = max(0.0, float(order["quantity"]) - order["filled_quantity"])
            order["fills"].append({
                "order_id": fill["id"], "quantity": quantity,
                "price": fill["fill_price"], "fee": fill["fee"],
                "timestamp": fill["created_at"],
            })
            order["status"] = "filled" if order["remaining_quantity"] <= 1e-12 else "partially_filled"
            if order["status"] == "partially_filled":
                self.pending_orders.append(order)
            else:
                order["completed_at"] = datetime.now(UTC).isoformat()
            save_order(order)
            self._persist_pending()
            results.append(order)
        return results
