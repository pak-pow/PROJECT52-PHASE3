"""Unit tests for OrderBook and price-time priority MatchingEngine."""

import sqlite3

import pytest

from app.models import AssetDAO, UserDAO
from app.services.matching_engine import MatchingEngine
from app.services.order_book import OrderBook


def test_order_book_price_time_priority_and_l2_snapshot(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify L2 snapshot aggregates levels and computes spread/mid_price."""
    trader = UserDAO.get_by_username(db_conn, "trader")
    admin = UserDAO.get_by_username(db_conn, "admin")
    assert trader is not None and admin is not None

    MatchingEngine.submit_order(
        db_conn, trader["id"], "AAPL", "BUY", "LIMIT", 10.0, limit_price=220.0
    )
    MatchingEngine.submit_order(
        db_conn, admin["id"], "AAPL", "BUY", "LIMIT", 5.0, limit_price=220.0
    )
    MatchingEngine.submit_order(
        db_conn, trader["id"], "AAPL", "BUY", "LIMIT", 8.0, limit_price=219.0
    )
    MatchingEngine.submit_order(
        db_conn, admin["id"], "AAPL", "SELL", "LIMIT", 12.0, limit_price=225.0
    )

    book = OrderBook.build_from_db(db_conn, "AAPL")
    snap = book.get_l2_snapshot(levels=5)

    assert snap["best_bid"] == 220.0
    assert snap["best_ask"] == 225.0
    assert snap["spread"] == 5.0
    assert snap["mid_price"] == 222.5
    assert snap["bids"][0]["quantity"] == 15.0
    assert snap["bids"][0]["orders"] == 2
    assert snap["bids"][1]["cumulative"] == 23.0


def test_limit_matching_partial_fill_and_time_priority(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify crossing LIMIT orders fill in price-time priority with partial fills."""
    trader = UserDAO.get_by_username(db_conn, "trader")
    admin = UserDAO.get_by_username(db_conn, "admin")
    assert trader is not None and admin is not None

    sell_1 = MatchingEngine.submit_order(
        db_conn, admin["id"], "MSFT", "SELL", "LIMIT", 4.0, limit_price=420.0
    )["order"]
    sell_2 = MatchingEngine.submit_order(
        db_conn, admin["id"], "MSFT", "SELL", "LIMIT", 6.0, limit_price=420.0
    )["order"]

    # Incoming BUY 7 @ 421 should fill sell_1 completely (4) and sell_2 partially (3)
    res = MatchingEngine.submit_order(
        db_conn, trader["id"], "MSFT", "BUY", "LIMIT", 7.0, limit_price=421.0
    )
    assert res["order"]["status"] == "filled"
    assert res["order"]["filled_quantity"] == 7.0
    assert len(res["trades"]) == 2
    assert res["trades"][0]["sell_order_id"] == sell_1["id"]
    assert res["trades"][0]["quantity"] == 4.0
    assert res["trades"][1]["sell_order_id"] == sell_2["id"]
    assert res["trades"][1]["quantity"] == 3.0


def test_market_order_book_and_market_maker_fallback(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify MARKET order fills resting liquidity first, then market-maker fallback."""
    trader = UserDAO.get_by_username(db_conn, "trader")
    admin = UserDAO.get_by_username(db_conn, "admin")
    assert trader is not None and admin is not None

    MatchingEngine.submit_order(
        db_conn, admin["id"], "NVDA", "SELL", "LIMIT", 3.0, limit_price=135.0
    )
    res = MatchingEngine.submit_order(
        db_conn, trader["id"], "NVDA", "BUY", "MARKET", 5.0
    )
    assert res["order"]["status"] == "filled"
    assert res["order"]["filled_quantity"] == 5.0
    assert len(res["trades"]) == 2
    assert res["trades"][0]["quantity"] == 3.0
    assert res["trades"][0]["price"] == 135.0
    assert res["trades"][1]["quantity"] == 2.0


def test_stop_order_trigger_and_cancellation(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify STOP order triggers when price crosses stop_price and cancel rules."""
    trader = UserDAO.get_by_username(db_conn, "trader")
    admin = UserDAO.get_by_username(db_conn, "admin")
    assert trader is not None and admin is not None

    stop_res = MatchingEngine.submit_order(
        db_conn,
        trader["id"],
        "TSLA",
        "BUY",
        "STOP",
        2.0,
        stop_price=320.0,
    )
    assert stop_res["order"]["status"] == "open"
    assert len(stop_res["trades"]) == 0

    # Below stop -> does not trigger
    assert MatchingEngine.evaluate_stop_orders(db_conn, "TSLA", 315.0) == []

    # At/above stop -> triggers and executes as MARKET
    triggered = MatchingEngine.evaluate_stop_orders(db_conn, "TSLA", 321.0)
    assert len(triggered) == 1
    assert triggered[0]["quantity"] == 2.0

    # Cancel open limit order
    open_ord = MatchingEngine.submit_order(
        db_conn, trader["id"], "TSLA", "BUY", "LIMIT", 3.0, limit_price=280.0
    )["order"]
    with pytest.raises(PermissionError):
        MatchingEngine.cancel_order(db_conn, open_ord["id"], admin["id"])

    canceled = MatchingEngine.cancel_order(db_conn, open_ord["id"], trader["id"])
    assert canceled["status"] == "canceled"

    with pytest.raises(ValueError):
        MatchingEngine.cancel_order(db_conn, open_ord["id"], trader["id"])


def test_order_validation_errors(db_conn: sqlite3.Connection) -> None:
    """Verify invalid order parameters raise ValueError."""
    trader = UserDAO.get_by_username(db_conn, "trader")
    assert trader is not None
    assert AssetDAO.get_by_symbol(db_conn, "AAPL") is not None

    with pytest.raises(ValueError):
        MatchingEngine.submit_order(db_conn, trader["id"], "AAPL", "HOLD", "MARKET", 1)
    with pytest.raises(ValueError):
        MatchingEngine.submit_order(db_conn, trader["id"], "AAPL", "BUY", "FOK", 1)
    with pytest.raises(ValueError):
        MatchingEngine.submit_order(db_conn, trader["id"], "AAPL", "BUY", "MARKET", 0)
    with pytest.raises(ValueError):
        MatchingEngine.submit_order(db_conn, trader["id"], "AAPL", "BUY", "LIMIT", 1)
    with pytest.raises(ValueError):
        MatchingEngine.submit_order(db_conn, trader["id"], "AAPL", "BUY", "STOP", 1)
    with pytest.raises(ValueError):
        MatchingEngine.submit_order(db_conn, trader["id"], "FAKE", "BUY", "MARKET", 1)
