import json
import sqlite3
from datetime import UTC, datetime

from app.config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots(
 id INTEGER PRIMARY KEY, symbol TEXT, asset_class TEXT, ts TEXT, payload TEXT
);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, ts TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS equity(
 id INTEGER PRIMARY KEY, ts TEXT, equity REAL, cash REAL, realized REAL
);
CREATE TABLE IF NOT EXISTS runtime_state(
 key TEXT PRIMARY KEY, payload TEXT NOT NULL, updated_at TEXT NOT NULL
);
"""


def connect():
    connection = sqlite3.connect(get_settings().db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    connection.executescript(SCHEMA)
    return connection


def save_snapshot(snapshot):
    with connect() as connection:
        connection.execute(
            "INSERT INTO snapshots(symbol,asset_class,ts,payload) VALUES(?,?,?,?)",
            (
                snapshot.symbol,
                snapshot.asset_class,
                snapshot.timestamp.isoformat(),
                snapshot.model_dump_json(),
            ),
        )


def save_order(order):
    with connect() as connection:
        connection.execute(
            "INSERT OR REPLACE INTO orders VALUES(?,?,?)",
            (order["id"], order["created_at"], json.dumps(order)),
        )


def list_orders(limit=100):
    with connect() as connection:
        rows = connection.execute(
            "SELECT payload FROM orders ORDER BY ts DESC LIMIT ?", (limit,)
        ).fetchall()
        return [json.loads(row["payload"]) for row in rows]


def save_equity(equity, cash, realized):
    with connect() as connection:
        connection.execute(
            "INSERT INTO equity(ts,equity,cash,realized) VALUES(?,?,?,?)",
            (datetime.now(UTC).isoformat(), equity, cash, realized),
        )


def equity_history(limit=500):
    with connect() as connection:
        rows = connection.execute(
            "SELECT * FROM equity ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in rows]


def save_runtime_state(key, payload):
    encoded = json.dumps(payload, separators=(",", ":"), allow_nan=False)
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO runtime_state(key,payload,updated_at) VALUES(?,?,?)
            ON CONFLICT(key) DO UPDATE SET
              payload=excluded.payload, updated_at=excluded.updated_at
            """,
            (key, encoded, datetime.now(UTC).isoformat()),
        )


def load_runtime_state(key, default=None):
    with connect() as connection:
        row = connection.execute(
            "SELECT payload FROM runtime_state WHERE key=?", (key,)
        ).fetchone()
    return json.loads(row["payload"]) if row else default


def maintain_database(retain_days=180, backup_path=None):
    """Prune high-volume telemetry and optionally create a consistent SQLite backup."""
    from datetime import timedelta
    from pathlib import Path

    retain_days = int(retain_days)
    if retain_days < 30:
        raise ValueError("retain_days must be at least 30")
    cutoff = (datetime.now(UTC) - timedelta(days=retain_days)).isoformat()
    source_path = get_settings().db_path
    with connect() as connection:
        connection.execute("DELETE FROM snapshots WHERE ts < ?", (cutoff,))
        connection.execute("DELETE FROM equity WHERE ts < ?", (cutoff,))
        connection.commit()
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        if backup_path:
            destination = Path(backup_path)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(destination) as backup:
                connection.backup(backup)
    return {
        "paper_only": True,
        "retain_days": retain_days,
        "cutoff": cutoff,
        "database_path": str(source_path),
        "backup_path": str(backup_path) if backup_path else None,
    }
