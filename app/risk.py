from datetime import datetime, timezone

from app.config import get_settings


class RiskManager:
    """Pre-trade guardrails for the paper account; never authorizes live execution."""

    def __init__(self, state=None):
        self.cfg = get_settings()
        today = datetime.now(timezone.utc).date().isoformat()
        state = state or {}
        self.day = state.get("day", today)
        self.day_start = float(state.get("day_start", self.cfg.initial_equity))
        self.locked = bool(state.get("locked", False))

    def snapshot(self):
        return {"day": self.day, "day_start": self.day_start, "locked": self.locked}

    def roll_day(self, equity):
        today = datetime.now(timezone.utc).date().isoformat()
        if today != self.day:
            self.day = today
            self.day_start = float(equity)
            self.locked = False

    def check(
        self,
        additional_notional,
        equity,
        current_gross,
        projected_position=0.0,
        stale=False,
    ):
        self.roll_day(equity)
        if not self.cfg.paper_only:
            return False, "PAPER_ONLY safety lock must remain enabled"
        if stale:
            return False, "Market data is stale"
        if self.locked:
            return False, "Daily risk lockout active"
        if additional_notional <= 0:
            return False, "Order has no incremental exposure"
        if projected_position > self.cfg.max_position_notional:
            return False, "Maximum per-symbol paper notional exceeded"
        if current_gross + additional_notional > equity * self.cfg.max_gross_exposure:
            return False, "Gross exposure cap reached"
        if equity <= self.day_start * (1 - self.cfg.max_daily_loss):
            self.locked = True
            return False, "Daily loss limit reached"
        return True, "approved for paper simulation"
