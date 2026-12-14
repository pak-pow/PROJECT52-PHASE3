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


def test_in_memory_and_close() -> None:
    """Verify :memory: connections and close_db_connection helper."""
    close_db_connection(None)
    conn = get_db_connection(":memory:")
    assert conn.execute("SELECT 1").fetchone()[0] == 1
    close_db_connection(conn)
