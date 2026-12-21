"""SQLite WAL connection factory for PulseFlow SaaS."""

import sqlite3
from pathlib import Path
from typing import Optional, Union

from app.config.settings import Config


def get_db_connection(
    db_path: Union[str, Path, None] = None,
) -> sqlite3.Connection:
    """Open a SQLite connection configured with WAL mode and foreign keys."""
    resolved = db_path if db_path is not None else Config.DB_PATH
    path_str = str(resolved)

    if path_str != ":memory:":
        Path(path_str).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(
        path_str,
        timeout=30.0,
        detect_types=sqlite3.PARSE_DECLTYPES,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 30000;")

    if path_str != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")

    return conn


def close_db_connection(conn: Optional[sqlite3.Connection]) -> None:
    """Safely close a SQLite connection if open."""
    if conn is None:
        return
    try:
        conn.close()
    except sqlite3.Error:
        pass
