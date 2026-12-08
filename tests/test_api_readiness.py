import importlib

from fastapi.testclient import TestClient


def test_local_api_readiness_and_dashboard_smoke(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "api.sqlite"))
    monkeypatch.setenv("AUTO_TRADE_ENABLED", "false")
    monkeypatch.setenv("PAPER_ONLY", "true")
    from app.config import get_settings
    get_settings.cache_clear()
    module = importlib.import_module("app.main")

    async def no_market_feed():
        return None

    monkeypatch.setattr(module.market, "run", no_market_feed)
    with TestClient(module.app) as client:
        home = client.get("/")
        health = client.get("/api/health")
        readiness = client.get("/api/readiness")
        risk = client.get("/api/risk")
        automation = client.get("/api/automation")

    assert home.status_code == 200
    assert "MAHLIKA" in home.text
    assert health.status_code == 200
    assert health.json()["paper_only"] is True
    assert readiness.status_code == 200
    assert readiness.json()["runtime_configured"] is False
    assert readiness.json()["paper_only"] is True
    assert risk.status_code == 200
    assert risk.json()["paper_only"] is True
    assert automation.status_code == 200
    assert automation.json()["enabled"] is False
