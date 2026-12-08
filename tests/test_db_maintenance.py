from datetime import UTC, datetime, timedelta
import sqlite3

from app.config import get_settings
from app.db import connect, maintain_database, save_equity
from app.models import MarketSnapshot


def test_maintenance_prunes_old_telemetry_and_creates_backup(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "primary.sqlite"))
    old = (datetime.now(UTC) - timedelta(days=240)).isoformat()
    with connect() as connection:
        connection.execute(
            "INSERT INTO snapshots(symbol,asset_class,ts,payload) VALUES(?,?,?,?)",
            ("BTCUSDT", "crypto", old, "{}"),
        )
        connection.execute(
            "INSERT INTO equity(ts,equity,cash,realized) VALUES(?,?,?,?)",
            (old, 10000, 10000, 0),
        )
    save_equity(10000, 10000, 0)
    backup = tmp_path / "backup" / "copy.sqlite"
    result = maintain_database(retain_days=180, backup_path=backup)
    assert result["backup_path"] == str(backup)
    with connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM equity").fetchone()[0] == 1
    with sqlite3.connect(backup) as connection:
        assert connection.execute("SELECT COUNT(*) FROM equity").fetchone()[0] == 1
