"""Unit tests for all PulseTrade Data Access Objects."""

import sqlite3

from app.models import (
    AssetDAO,
    CandleDAO,
    OrderDAO,
    PositionDAO,
    TradeDAO,
    UserDAO,
    WatchlistDAO,
    verify_password,
)


def test_user_dao_crud_and_password_verification(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify UserDAO creation, lookup, balance updates, and password hashing."""
    user = UserDAO.create(
        db_conn,
        username="quant_dev",
        email="Quant@Example.com",
        password="SecretPassword123!",
    )
    assert user["email"] == "quant@example.com"
    assert user["cash_balance"] == 100000.0
    assert "password_hash" not in user

    with_hash = UserDAO.get_by_username(db_conn, "quant_dev", include_hash=True)
    assert with_hash is not None
    assert verify_password("SecretPassword123!", with_hash["password_hash"])
    assert not verify_password("WrongPassword", with_hash["password_hash"])

    by_email = UserDAO.get_by_email(db_conn, "QUANT@example.com")
    assert by_email is not None
    assert by_email["id"] == user["id"]

    updated = UserDAO.update_balances(db_conn, user["id"], 95000.0, 5000.0)
    assert updated is not None
    assert updated["cash_balance"] == 95000.0
    assert updated["reserved_cash"] == 5000.0


def test_asset_and_candle_daos(db_conn: sqlite3.Connection) -> None:
    """Verify AssetDAO quote updates and CandleDAO upsert/listing."""
    asset = AssetDAO.get_by_symbol(db_conn, "aapl")
    assert asset is not None
    assert asset["symbol"] == "AAPL"

    updated = AssetDAO.update_quote(
        db_conn,
        "AAPL",
        last_price=230.5,
        bid_price=230.4,
        ask_price=230.6,
        volume_delta=500,
    )
    assert updated is not None
    assert updated["last_price"] == 230.5
    assert updated["volume"] == asset["volume"] + 500

    CandleDAO.upsert_candle(
        db_conn, "AAPL", "1m", 1700000000, 229.0, 231.0, 228.5, 230.5, 400
    )
    candles = CandleDAO.list_candles(db_conn, "AAPL", "1m", limit=200)
    assert any(c["bucket_ts"] == 1700000000 for c in candles)


def test_order_trade_position_and_watchlist_daos(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify OrderDAO, TradeDAO, PositionDAO, and WatchlistDAO workflows."""
    trader = UserDAO.get_by_username(db_conn, "trader")
    assert trader is not None

    buy_order = OrderDAO.create(
        db_conn,
        user_id=trader["id"],
        symbol="NVDA",
        side="BUY",
        order_type="LIMIT",
        quantity=10.0,
        limit_price=138.0,
    )
    assert buy_order["status"] == "open"
    assert len(OrderDAO.list_open_for_symbol(db_conn, "NVDA")) >= 1

    filled = OrderDAO.update_fill(db_conn, buy_order["id"], 10.0, "filled")
    assert filled is not None
    assert filled["status"] == "filled"

    trade = TradeDAO.record_trade(
        db_conn,
        symbol="NVDA",
        price=138.0,
        quantity=10.0,
        buy_order_id=buy_order["id"],
        buyer_id=trader["id"],
    )
    assert trade["price"] == 138.0
    assert len(TradeDAO.list_for_symbol(db_conn, "NVDA")) >= 1
    assert len(TradeDAO.list_for_user(db_conn, trader["id"])) >= 1

    pos = PositionDAO.upsert_position(
        db_conn,
        trader["id"],
        "NVDA",
        quantity=10.0,
        reserved_quantity=0.0,
        avg_cost=138.0,
    )
    assert pos["quantity"] == 10.0
    assert len(PositionDAO.list_for_user(db_conn, trader["id"])) == 1

    open_order = OrderDAO.create(
        db_conn,
        user_id=trader["id"],
        symbol="AAPL",
        side="BUY",
        order_type="LIMIT",
        quantity=5.0,
        limit_price=220.0,
    )
    canceled = OrderDAO.cancel(db_conn, open_order["id"])
    assert canceled is not None
    assert canceled["status"] == "canceled"

    WatchlistDAO.add(db_conn, trader["id"], "AMD")
    wl = WatchlistDAO.list_for_user(db_conn, trader["id"])
    assert any(item["symbol"] == "AMD" for item in wl)
    assert WatchlistDAO.remove(db_conn, trader["id"], "AMD") is True
