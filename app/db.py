import json,sqlite3
from datetime import datetime,timezone
from app.config import get_settings
SCHEMA="""CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY,symbol TEXT,asset_class TEXT,ts TEXT,payload TEXT);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,ts TEXT,payload TEXT);
CREATE TABLE IF NOT EXISTS equity(id INTEGER PRIMARY KEY,ts TEXT,equity REAL,cash REAL,realized REAL);"""
def connect():
    c=sqlite3.connect(get_settings().db_path);c.row_factory=sqlite3.Row;c.executescript(SCHEMA);return c
def save_snapshot(s):
    with connect() as c:c.execute("INSERT INTO snapshots(symbol,asset_class,ts,payload) VALUES(?,?,?,?)",(s.symbol,s.asset_class,s.timestamp.isoformat(),s.model_dump_json()))
def save_order(o):
    with connect() as c:c.execute("INSERT OR REPLACE INTO orders VALUES(?,?,?)",(o["id"],o["created_at"],json.dumps(o)))
def list_orders(limit=100):
    with connect() as c:return [json.loads(r["payload"]) for r in c.execute("SELECT payload FROM orders ORDER BY ts DESC LIMIT ?",(limit,)).fetchall()]
def save_equity(e,cash,realized):
    with connect() as c:c.execute("INSERT INTO equity(ts,equity,cash,realized) VALUES(?,?,?,?)",(datetime.now(timezone.utc).isoformat(),e,cash,realized))
def equity_history(limit=500):
    with connect() as c:return [dict(r) for r in c.execute("SELECT * FROM equity ORDER BY id DESC LIMIT ?",(limit,)).fetchall()]
