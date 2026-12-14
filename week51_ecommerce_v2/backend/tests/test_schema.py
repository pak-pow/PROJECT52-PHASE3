"""Schema integrity tests for PulseCart v2 SQLite tables."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.db.connection import get_db_connection
from app.db.schema import init_db


def test_all_expected_tables_exist(tmp_path: Path) -> None:
    """Verify all 7 e-commerce tables are created."""
    db_file = tmp_path / "schema.db"
    init_db(db_path=db_file, seed_defaults=False)

    with closing(get_db_connection(db_file)) as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        names = {r["name"] for r in rows}

    expected = {
        "users",
        "products",
        "inventory_movements",
        "cart_items",
        "promo_codes",
        "orders",
        "order_items",
    }
    assert expected.issubset(names)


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
                INSERT INTO products (sku, name, category, price, stock)
                VALUES ('BAD', 'Bad Product', 'Tech', -10.0, 5)
                """)
