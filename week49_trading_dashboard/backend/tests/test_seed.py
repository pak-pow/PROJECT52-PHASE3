"""Seed data and idempotency tests for PulseTrade."""

import sqlite3

from app.db.seed import seed_database
from app.models import AssetDAO, CandleDAO, UserDAO, WatchlistDAO


def test_seeded_assets_candles_and_users(db_conn: sqlite3.Connection) -> None:
    """Verify 8 equities, historical candles, and default accounts exist."""
    assets = AssetDAO.list_all(db_conn)
    assert len(assets) == 8

    for asset in assets:
        candles = CandleDAO.list_candles(db_conn, asset["symbol"], "1m", limit=150)
        assert len(candles) == 120

    trader = UserDAO.get_by_username(db_conn, "trader")
    admin = UserDAO.get_by_username(db_conn, "admin")
    assert trader is not None and trader["role"] == "trader"
    assert admin is not None and admin["role"] == "admin"
    assert len(WatchlistDAO.list_for_user(db_conn, trader["id"])) == 4


def test_seed_idempotency(db_conn: sqlite3.Connection) -> None:
    """Verify running seed_database multiple times does not duplicate rows."""
    seed_database(db_conn)
    assert len(AssetDAO.list_all(db_conn)) == 8
    assert len(CandleDAO.list_candles(db_conn, "AAPL", "1m", limit=200)) == 120
