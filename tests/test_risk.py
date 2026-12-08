from app.risk import RiskManager


def test_risk_rejects_stale_and_over_limit():
    risk = RiskManager()
    ok, reason = risk.check(100, 10000, 0, projected_position=100, stale=True)
    assert not ok
    assert "stale" in reason.lower()

    ok, reason = risk.check(1500, 10000, 0, projected_position=1500)
    assert not ok
    assert "notional" in reason.lower()


def test_risk_lockout_blocks_new_exposure():
    risk = RiskManager()
    risk.locked = True
    ok, reason = risk.check(10, 10000, 0, projected_position=10)
    assert not ok
    assert "lockout" in reason.lower()
