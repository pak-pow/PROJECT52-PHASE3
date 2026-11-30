"""Unit tests for SQLite WAL connection factory."""

from contextlib import closing
from pathlib import Path

from app.db.connection import close_db_connection, get_db_connection


def test_wal_mode_enabled_on_disk(tmp_path: Path) -> None:
    """Verify disk-backed connections enable WAL mode and foreign keys."""
    db_file = tmp_path / "wal_check.db"
    with closing(get_db_connection(db_file)) as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert mode.lower() == "wal"
        assert fk == 1


def test_in_memory_connection() -> None:
    """Verify :memory: connections initialize cleanly."""
    with closing(get_db_connection(":memory:")) as conn:
        row = conn.execute("SELECT 1").fetchone()
        assert row[0] == 1


def test_close_db_connection_handles_none() -> None:
    """Verify close_db_connection safely ignores None."""
    close_db_connection(None)
    conn = get_db_connection(":memory:")
    close_db_connection(conn)
