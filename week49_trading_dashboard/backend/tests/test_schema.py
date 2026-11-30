"""Schema integrity tests for PulseTrade SQLite tables and constraints."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.db.connection import get_db_connection
from app.db.schema import init_db


def test_all_expected_tables_exist(tmp_path: Path) -> None:
    """Verify all 7 core trading tables are created."""
    db_file = tmp_path / "schema.db"
    init_db(db_path=db_file, seed_defaults=False)

    with closing(get_db_connection(db_file)) as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        table_names = {r["name"] for r in rows}

    expected = {
        "users",
        "assets",
        "orders",
        "trades",
        "positions",
        "candles",
        "watchlists",
    }
    assert expected.issubset(table_names)


def test_check_constraints_enforced(tmp_path: Path) -> None:
    """Verify CHECK constraints reject invalid roles and negative prices."""
    db_file = tmp_path / "constraints.db"
    init_db(db_path=db_file, seed_defaults=False)

    with closing(get_db_connection(db_file)) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO users (username, email, password_hash, role)
                VALUES ('bad', 'bad@example.com', 'hash', 'superuser')
                """)
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO assets (
                    symbol, name, sector, last_price, prev_close,
                    bid_price, ask_price
                ) VALUES ('BAD', 'Bad Asset', 'Tech', -5.0, 10.0, 9.9, 10.1)
                """)
