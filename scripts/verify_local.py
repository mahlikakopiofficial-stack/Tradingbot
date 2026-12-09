import argparse
import json
import sqlite3
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from app.config import get_settings
from app.db import connect


def verify_database():
    settings = get_settings()
    source_path = settings.db_path
    with connect() as source:
        result = source.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError(f"Source SQLite integrity check failed: {result}")
        tables = [
            row[0] for row in source.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        counts = {
            table: source.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            for table in tables
        }
        with tempfile.TemporaryDirectory(prefix="mahlika-db-restore-") as temp_dir:
            backup_path = Path(temp_dir) / "restore-drill.sqlite"
            with sqlite3.connect(backup_path) as backup:
                source.backup(backup)
            with sqlite3.connect(backup_path) as restored:
                restored_result = restored.execute("PRAGMA integrity_check").fetchone()[0]
                if restored_result != "ok":
                    raise RuntimeError(f"Restored SQLite integrity check failed: {restored_result}")
                restored_counts = {
                    table: restored.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                    for table in tables
                }
                if restored_counts != counts:
                    raise RuntimeError("SQLite restore row counts do not match the source database.")
    print(json.dumps({
        "database_integrity": "passed",
        "backup_restore_drill": "passed",
        "database_path": str(source_path),
        "table_row_counts": counts,
        "restore_destination": "temporary file; removed after verification",
    }, indent=2))


def verify_http(base_url, timeout_seconds=45):
    deadline = time.monotonic() + timeout_seconds
    last_error = None
    while time.monotonic() < deadline:
        try:
            with urlopen(f"{base_url}/api/health", timeout=3) as response:
                health = json.load(response)
            break
        except (OSError, URLError, TimeoutError) as exc:
            last_error = str(exc)
            time.sleep(1)
    else:
        raise RuntimeError(f"Local app did not become available: {last_error}")

    endpoints = [
        "/api/overview", "/api/markets", "/api/signals", "/api/automation",
        "/api/risk", "/api/readiness", "/api/positions", "/api/orders", "/api/equity",
    ]
    checked = {}
    for endpoint in endpoints:
        with urlopen(f"{base_url}{endpoint}", timeout=10) as response:
            checked[endpoint] = response.status
            if response.status != 200:
                raise RuntimeError(f"{endpoint} returned HTTP {response.status}")

    with urlopen(base_url, timeout=10) as response:
        page = response.read().decode("utf-8")
    if "MAHLIKA Institutional Trader" not in page:
        raise RuntimeError("Dashboard HTML did not contain the expected application title.")
    with urlopen(f"{base_url}/static/app.js", timeout=10) as response:
        script = response.read().decode("utf-8")
    if "refresh()" not in script or "/api/overview" not in script:
        raise RuntimeError("Dashboard JavaScript did not load expected refresh logic.")

    if health.get("paper_only") is not True or health.get("auto_trading") is not False:
        raise RuntimeError("Runtime safety check failed: expected paper-only and automation disabled.")

    print(json.dumps({
        "http_smoke_test": "passed",
        "base_url": base_url,
        "health_status": health.get("status"),
        "paper_only": health.get("paper_only"),
        "automatic_paper_entries": health.get("auto_trading"),
        "api_endpoints": checked,
        "dashboard_html": "passed",
        "dashboard_javascript": "passed",
        "note": "A browser visual check and live-feed quality review still require a human on the target PC.",
    }, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--database-only", action="store_true")
    parser.add_argument("--http", action="store_true")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    if not args.database_only and not args.http:
        args.database_only = True
    if args.database_only:
        verify_database()
    if args.http:
        verify_http(args.base_url)
