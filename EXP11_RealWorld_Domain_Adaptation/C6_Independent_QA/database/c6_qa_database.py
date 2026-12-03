"""
CIVICFIX AI — EXP11 PHASE 9.2.1-C6
INDEPENDENT QUALITY ASSURANCE DATABASE MANAGER
"""

import sqlite3
import json
from pathlib import Path
from typing import Any, Dict, Optional
from contextlib import contextmanager
import sys

# Add parent directory to path so configs can be imported
sys.path.append(str(Path(__file__).resolve().parent.parent))
from configs.c6_config import get_c6_database_path, C6_SCHEMA_PATH, C6_REVIEWER_ID_START


@contextmanager
def get_db_context(db_path: Optional[Path] = None):
    """Context manager that guarantees connection commit/rollback and closure."""
    target_path = db_path or get_c6_database_path()
    conn = sqlite3.connect(str(target_path), timeout=15.0)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_db_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Returns a standalone connection with timeout."""
    target_path = db_path or get_c6_database_path()
    conn = sqlite3.connect(str(target_path), timeout=15.0)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn


def init_database(db_path: Optional[Path] = None) -> None:
    """Initializes the C6 QA database using the SQL schema definition."""
    target_path = db_path or get_c6_database_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with open(C6_SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    with get_db_context(target_path) as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(schema_sql)
        # Ensure reviewer autoincrement sequence starts at C6_REVIEWER_ID_START (1000)
        # so C6 reviewer IDs are strictly 1001+, preventing collision with C5 user IDs (1, 2, 3)
        conn.execute(
            """
            INSERT INTO sqlite_sequence (name, seq)
            SELECT 'c6_reviewers', ?
            WHERE NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name = 'c6_reviewers')
            """,
            (C6_REVIEWER_ID_START,)
        )


def log_audit(
    entity_type: str,
    entity_id: str,
    action: str,
    actor_id: Optional[int] = None,
    details: Optional[Dict[str, Any]] = None,
    conn: Optional[sqlite3.Connection] = None,
    db_path: Optional[Path] = None
) -> int:
    """Writes an immutable record into the C6 audit trail."""
    details_str = json.dumps(details, default=str) if details else None
    query = """
        INSERT INTO c6_audit_log (entity_type, entity_id, action, actor_id, details_json)
        VALUES (?, ?, ?, ?, ?)
    """
    
    if conn is not None:
        cur = conn.execute(query, (entity_type, entity_id, action, actor_id, details_str))
        return cur.lastrowid

    with get_db_context(db_path) as c:
        cur = c.execute(query, (entity_type, entity_id, action, actor_id, details_str))
        return cur.lastrowid


if __name__ == "__main__":
    init_database()
    print(f"C6 database initialized successfully at: {get_c6_database_path()}")
