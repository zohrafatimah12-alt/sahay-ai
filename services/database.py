"""Local SQLite storage. No images or video are ever stored here."""
import json
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from config import settings

TABLES = ("communications", "reports", "requests", "alerts")
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS communications(id INTEGER PRIMARY KEY, created TEXT, direction TEXT, message TEXT, confidence REAL);
CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, created TEXT, title TEXT, data TEXT, shared INTEGER DEFAULT 0, ack_at TEXT);
CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY, created TEXT, kind TEXT, note TEXT, ack_at TEXT);
CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, created TEXT, kind TEXT, message TEXT, ack_at TEXT);
"""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _path():
    """On a public deployment every browser session gets its own temporary database,
    so visitors never see each other's records."""
    if settings.PUBLIC:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        ctx = get_script_run_ctx()
        if ctx:
            return Path(tempfile.gettempdir()) / "sahay-sessions" / f"{ctx.session_id}.db"
    return settings.DB_PATH


@contextmanager
def connect():
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
        yield con
        con.commit()
    finally:
        con.close()


def _check(table):
    if table not in TABLES:
        raise ValueError(f"unknown table {table}")


def insert(table, **values):
    _check(table)
    values.setdefault("created", now())
    cols = ",".join(values)
    with connect() as c:
        return c.execute(f"INSERT INTO {table}({cols}) VALUES({','.join('?' * len(values))})",
                         tuple(values.values())).lastrowid


def rows(table, limit=100):
    _check(table)
    with connect() as c:
        return [dict(r) for r in c.execute(f"SELECT * FROM {table} ORDER BY id DESC LIMIT ?", (limit,))]


def acknowledge(table, row_id):
    _check(table)
    with connect() as c:
        c.execute(f"UPDATE {table} SET ack_at=? WHERE id=? AND ack_at IS NULL", (now(), row_id))


def set_shared(row_id, shared):
    with connect() as c:
        # revoking consent also clears the caregiver's acknowledgement
        c.execute("UPDATE reports SET shared=?, ack_at=CASE WHEN ? THEN ack_at END WHERE id=?",
                  (int(shared), int(shared), row_id))


def delete(table, row_id=None):
    _check(table)
    with connect() as c:
        if row_id is None:
            c.execute(f"DELETE FROM {table}")
        else:
            c.execute(f"DELETE FROM {table} WHERE id=?", (row_id,))


def get_setting(key, default=None):
    with connect() as c:
        r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(r["value"]) if r else default


def set_setting(key, value):
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(value)))
