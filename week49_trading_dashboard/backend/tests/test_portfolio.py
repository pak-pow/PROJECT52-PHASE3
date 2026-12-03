"""Unit tests for PortfolioService reservations, settlement, and P&L."""

import sqlite3

import pytest

from app.models import UserDAO
from app.services.portfolio_service import PortfolioService


def test_place_settle_buy_and_sell_realized_pnl(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify atomic BUY/SELL settlement, average cost basis, and realized P&L."""
    trader = UserDAO.get_by_username(db_conn, "trader")
    admin = UserDAO.get_by_username(db_conn, "admin")
    assert trader is not None and admin is not None

    # Admin acquires 10 AAPL via MARKET BUY, then places a resting SELL LIMIT
    PortfolioService.place_and_settle_order(
        db_conn, admin["id"], "AAPL", "BUY", "MARKET", 10.0
    )
    # Trader buys 5 AAPL @ 200 via admin's limit sell
    PortfolioService.place_and_settle_order(
        db_conn, admin["id"], "AAPL", "SELL", "LIMIT", 5.0, limit_price=220.0
    )
    res_buy = PortfolioService.place_and_settle_order(
        db_conn, trader["id"], "AAPL", "BUY", "LIMIT", 5.0, limit_price=225.0
    )
    assert res_buy["order"]["status"] == "filled"

    summary = PortfolioService.get_portfolio_summary(db_conn, trader["id"])
    assert summary["cash_balance"] == pytest.approx(100000.0 - 1100.0, abs=0.01)
    assert summary["reserved_cash"] == 0.0
    assert len(summary["positions"]) == 1
    assert summary["positions"][0]["quantity"] == 5.0
    assert summary["positions"][0]["avg_cost"] == 220.0

    # Admin buys 5 AAPL @ 230 from trader -> trader realizes +50.0 profit
    PortfolioService.place_and_settle_order(
        db_conn, trader["id"], "AAPL", "SELL", "LIMIT", 5.0, limit_price=230.0
    )
    PortfolioService.place_and_settle_order(
        db_conn, admin["id"], "AAPL", "BUY", "LIMIT", 5.0, limit_price=230.0
    )

    final_summary = PortfolioService.get_portfolio_summary(db_conn, trader["id"])
    assert final_summary["cash_balance"] == pytest.approx(100050.0, abs=0.01)
    assert final_summary["positions"] == []


def test_reserve_insufficient_buying_power_and_shares(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify reservation rejects orders exceeding cash or held shares."""
    trader = UserDAO.get_by_username(db_conn, "trader")
    assert trader is not None

    with pytest.raises(ValueError, match="Insufficient buying power"):
        PortfolioService.place_and_settle_order(
            db_conn, trader["id"], "NVDA", "BUY", "LIMIT", 10000.0, limit_price=150.0
        )

    with pytest.raises(ValueError, match="Insufficient shares"):
        PortfolioService.place_and_settle_order(
            db_conn, trader["id"], "NVDA", "SELL", "MARKET", 5.0
        )


def test_cancel_and_release_restores_reserved_cash(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify canceling an open LIMIT BUY order releases reserved cash."""
    trader = UserDAO.get_by_username(db_conn, "trader")
    assert trader is not None

    res = PortfolioService.place_and_settle_order(
        db_conn, trader["id"], "MSFT", "BUY", "LIMIT", 10.0, limit_price=300.0
    )
    mid_user = UserDAO.get_by_id(db_conn, trader["id"])
    assert mid_user is not None
    assert mid_user["reserved_cash"] == 3000.0

    PortfolioService.cancel_and_release(db_conn, res["order"]["id"], trader["id"])
    after_user = UserDAO.get_by_id(db_conn, trader["id"])
    assert after_user is not None
    assert after_user["reserved_cash"] == 0.0
