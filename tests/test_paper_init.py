from app.config import Settings
from app.paper import PaperBroker


def test_new_paper_account_seeds_initial_equity_once(monkeypatch):
    settings = Settings(_env_file=None, initial_equity=1000)
    calls = {"state": [], "equity": []}
    monkeypatch.setattr("app.paper.get_settings", lambda: settings)
    monkeypatch.setattr("app.paper.load_runtime_state", lambda key, default: default)
    monkeypatch.setattr(
        "app.paper.save_runtime_state",
        lambda key, payload: calls["state"].append((key, payload)),
    )
    monkeypatch.setattr(
        "app.paper.save_equity",
        lambda equity, cash, realized: calls["equity"].append((equity, cash, realized)),
    )
    PaperBroker()
    assert calls["state"][0][0] == "paper_broker"
    assert calls["state"][0][1]["cash"] == 1000
    assert calls["equity"] == [(1000, 1000, 0.0)]


def test_existing_paper_account_is_not_reseeded(monkeypatch):
    settings = Settings(_env_file=None, initial_equity=1000)
    saved = {"cash": 725.5, "positions": {}, "realized": -4.5, "risk": {}}
    state_writes = []
    equity_writes = []
    monkeypatch.setattr("app.paper.get_settings", lambda: settings)
    monkeypatch.setattr(
        "app.paper.load_runtime_state",
        lambda key, default: saved if key == "paper_broker" else default,
    )
    monkeypatch.setattr(
        "app.paper.save_runtime_state",
        lambda key, payload: state_writes.append((key, payload)),
    )
    monkeypatch.setattr(
        "app.paper.save_equity",
        lambda *args: equity_writes.append(args),
    )
    broker = PaperBroker()
    assert broker.cash == 725.5
    assert broker.realized == -4.5
    assert state_writes == []
    assert equity_writes == []
