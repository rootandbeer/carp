"""SQLite shared state for CARP gateway processes."""
import json
import logging
import os
import sqlite3
import time
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger("carp")

CONFIG_DIR = os.environ.get("CONFIG_DIR", "/config")
DB_PATH = os.path.join(CONFIG_DIR, "carp.db")
_LAST_SEEN_JSON = os.path.join(CONFIG_DIR, "last_seen.json")

_conn: Optional[sqlite3.Connection] = None


def init_db() -> None:
    global _conn
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    _conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=10)
    _conn.execute("PRAGMA busy_timeout=5000")
    for attempt in range(5):
        try:
            _conn.execute("PRAGMA journal_mode=WAL")
            break
        except sqlite3.OperationalError:
            if attempt == 4:
                raise
            time.sleep(0.5)
    _conn.executescript("""
        CREATE TABLE IF NOT EXISTS pending_sessions (
            prov_token TEXT PRIMARY KEY,
            session_id TEXT,
            status TEXT NOT NULL DEFAULT 'creating',
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS last_seen (
            session_id TEXT PRIMARY KEY,
            seen_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            action TEXT NOT NULL
        );
    """)
    _conn.commit()


def _db() -> sqlite3.Connection:
    if _conn is None:
        raise RuntimeError("Database not initialized")
    return _conn


# --- Pending sessions ---

def get_pending(prov_token: str) -> tuple[Optional[str], str]:
    """Return (session_id_or_None, status) or (None, '') if not found."""
    row = _db().execute(
        "SELECT session_id, status FROM pending_sessions WHERE prov_token = ?",
        (prov_token,),
    ).fetchone()
    return (row[0], row[1]) if row else (None, "")


def insert_pending_creating(prov_token: str) -> bool:
    """Insert a 'creating' entry. Returns False if the token already exists."""
    try:
        _db().execute(
            "INSERT INTO pending_sessions (prov_token, status, created_at) VALUES (?, 'creating', ?)",
            (prov_token, time.time()),
        )
        _db().commit()
        return True
    except sqlite3.IntegrityError:
        return False


def set_pending_ready(prov_token: str, session_id: str) -> None:
    _db().execute(
        "UPDATE pending_sessions SET session_id = ?, status = 'ready' WHERE prov_token = ?",
        (session_id, prov_token),
    )
    _db().commit()


def delete_pending(prov_token: str) -> None:
    _db().execute("DELETE FROM pending_sessions WHERE prov_token = ?", (prov_token,))
    _db().commit()


def prune_expired_pending(ttl: float) -> None:
    cutoff = time.time() - ttl
    _db().execute("DELETE FROM pending_sessions WHERE created_at < ?", (cutoff,))
    _db().commit()


# --- Last seen ---

def get_all_last_seen() -> dict[str, float]:
    rows = _db().execute("SELECT session_id, seen_at FROM last_seen").fetchall()
    return {r[0]: r[1] for r in rows}


def set_last_seen(session_id: str, ts: float) -> None:
    _db().execute(
        "INSERT OR REPLACE INTO last_seen (session_id, seen_at) VALUES (?, ?)",
        (session_id, ts),
    )
    _db().commit()


def delete_last_seen(session_id: str) -> None:
    _db().execute("DELETE FROM last_seen WHERE session_id = ?", (session_id,))
    _db().commit()


def delete_last_seen_batch(session_ids: list[str]) -> None:
    if not session_ids:
        return
    _db().executemany(
        "DELETE FROM last_seen WHERE session_id = ?", [(s,) for s in session_ids]
    )
    _db().commit()


def prune_last_seen_not_in(live_ids: set[str]) -> int:
    all_rows = _db().execute("SELECT session_id FROM last_seen").fetchall()
    stale = [r[0] for r in all_rows if r[0] not in live_ids]
    if stale:
        _db().executemany(
            "DELETE FROM last_seen WHERE session_id = ?", [(s,) for s in stale]
        )
        _db().commit()
    return len(stale)


def last_seen_count() -> int:
    row = _db().execute("SELECT COUNT(*) FROM last_seen").fetchone()
    return row[0] if row else 0


# --- Audit log ---

def append_audit(action: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        _db().execute("INSERT INTO audit_log (ts, action) VALUES (?, ?)", (ts, action))
        _db().commit()
    except Exception:
        logger.exception("Failed to write audit log entry")


# --- Migration ---

def migrate_last_seen_json() -> None:
    """One-time: import last_seen.json into SQLite, then rename the file."""
    if not os.path.isfile(_LAST_SEEN_JSON):
        return
    try:
        with open(_LAST_SEEN_JSON, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not raw:
            os.rename(_LAST_SEEN_JSON, _LAST_SEEN_JSON + ".migrated")
            return
        for session_id, iso_str in raw.items():
            try:
                ts = datetime.fromisoformat(iso_str).timestamp()
                _db().execute(
                    "INSERT OR IGNORE INTO last_seen (session_id, seen_at) VALUES (?, ?)",
                    (session_id, ts),
                )
            except (ValueError, TypeError):
                pass
        _db().commit()
        os.rename(_LAST_SEEN_JSON, _LAST_SEEN_JSON + ".migrated")
        logger.info("Migrated last_seen.json to SQLite (%d entries)", len(raw))
    except Exception:
        logger.exception("Failed to migrate last_seen.json")
