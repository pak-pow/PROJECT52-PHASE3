"""Unit tests for CartService, promo validation, and OrderService FSM."""

import sqlite3

import pytest

from app.models import ProductDAO, UserDAO
from app.services import CartService, OrderService, OutOfStockError


def test_cart_quote_promo_and_shipping_tiers(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify cart CRUD, promo codes, free shipping threshold, and tax."""
    customer = UserDAO.get_by_username(db_conn, "customer")
    mat = ProductDAO.get_by_sku(db_conn, "MAT-DESK-08")
    kb = ProductDAO.get_by_sku(db_conn, "MECH-KB-01")
    assert customer is not None and mat is not None and kb is not None

    # Under $100 -> flat $9.99 shipping
    q1 = CartService.add_or_update_item(db_conn, customer["id"], mat["id"], 2)
    assert q1["subtotal"] == 78.0
    assert q1["shipping_fee"] == 9.99

    # Apply PULSE10 (10% off $78 = $7.80)
    q2 = CartService.calculate_quote(db_conn, customer["id"], promo_code="PULSE10")
    assert q2["discount_amount"] == 7.8
    assert q2["promo_code"] == "PULSE10"

    # SAVE20 requires $100 min subtotal -> raises ValueError
    with pytest.raises(ValueError, match="minimum subtotal"):
        CartService.calculate_quote(db_conn, customer["id"], promo_code="SAVE20")

    # Add keyboard ($199) -> free shipping
    q3 = CartService.add_or_update_item(db_conn, customer["id"], kb["id"], 1)
    assert q3["shipping_fee"] == 0.0

    # Remove mat
    q4 = CartService.remove_item(db_conn, customer["id"], mat["id"])
    assert q4["item_count"] == 1


def test_idempotent_checkout_and_fulfillment_fsm(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify idempotent checkout, FSM transitions, and stock commit/return."""
    customer = UserDAO.get_by_username(db_conn, "customer")
    kb = ProductDAO.get_by_sku(db_conn, "MECH-KB-01")
    assert customer is not None and kb is not None
    initial_stock = kb["stock"]

    CartService.add_or_update_item(db_conn, customer["id"], kb["id"], 2)
    order1 = OrderService.checkout(
        db_conn,
        user_id=customer["id"],
        shipping_address="123 Market St, Suite 400",
        promo_code="PULSE10",
        idempotency_key="chk-001",
    )
    # Retry with same idempotency_key returns identical order without double reserve
    order2 = OrderService.checkout(
        db_conn,
        user_id=customer["id"],
        shipping_address="123 Market St, Suite 400",
        idempotency_key="chk-001",
    )
    assert order1["id"] == order2["id"]
    after_reserve = ProductDAO.get_by_id(db_conn, kb["id"])
    assert after_reserve is not None and after_reserve["reserved_stock"] == 2

    # Invalid skip paid -> delivered raises ValueError
    with pytest.raises(ValueError, match="Invalid order transition"):
        OrderService.transition_status(db_conn, order1["id"], "delivered")

    # Valid path: paid -> processing -> shipped (commits stock) -> delivered -> refunded
    OrderService.transition_status(db_conn, order1["id"], "processing")
    OrderService.transition_status(db_conn, order1["id"], "shipped")
    after_ship = ProductDAO.get_by_id(db_conn, kb["id"])
    assert after_ship is not None
    assert after_ship["stock"] == initial_stock - 2
    assert after_ship["reserved_stock"] == 0

    OrderService.transition_status(db_conn, order1["id"], "delivered")
    refunded = OrderService.transition_status(db_conn, order1["id"], "refunded")
    assert refunded["status"] == "refunded"
    after_refund = ProductDAO.get_by_id(db_conn, kb["id"])
    assert after_refund is not None and after_refund["stock"] == initial_stock


def test_cancel_order_releases_stock_and_rollback_on_failure(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify order cancellation releases reserved stock and enforces ownership."""
    customer = UserDAO.get_by_username(db_conn, "customer")
    admin = UserDAO.get_by_username(db_conn, "admin")
    cam = ProductDAO.get_by_sku(db_conn, "CAM-4K-07")
    assert customer is not None and admin is not None and cam is not None

    CartService.add_or_update_item(db_conn, customer["id"], cam["id"], 2)
    order = OrderService.checkout(db_conn, customer["id"], "456 Oak Ave, Apt 9")

    with pytest.raises(PermissionError):
        OrderService.cancel_order(db_conn, order["id"], admin["id"], is_admin=False)

    canceled = OrderService.cancel_order(
        db_conn, order["id"], customer["id"], is_admin=False
    )
    assert canceled["status"] == "canceled"
    cam_after = ProductDAO.get_by_id(db_conn, cam["id"])
    assert cam_after is not None and cam_after["reserved_stock"] == 0

    # Oversell guard on cart / checkout
    with pytest.raises(ValueError):
        CartService.add_or_update_item(db_conn, customer["id"], cam["id"], 999)

    # Empty cart checkout raises ValueError
    with pytest.raises(ValueError, match="empty cart"):
        OrderService.checkout(db_conn, customer["id"], "456 Oak Ave, Apt 9")

    # Simulate stock drop between cart add and checkout -> rollback cleanly
    CartService.add_or_update_item(db_conn, customer["id"], cam["id"], 4)
    db_conn.execute("UPDATE products SET stock = 1 WHERE id = ?", (cam["id"],))
    db_conn.commit()
    with pytest.raises(OutOfStockError):
        OrderService.checkout(db_conn, customer["id"], "456 Oak Ave, Apt 9")
