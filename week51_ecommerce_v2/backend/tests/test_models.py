"""Unit tests for all PulseCart v2 Data Access Objects and seed data."""

import sqlite3

from app.db.seed import seed_database
from app.models import (
    CartItemDAO,
    InventoryMovementDAO,
    OrderDAO,
    ProductDAO,
    PromoCodeDAO,
    UserDAO,
    verify_password,
)


def test_user_and_product_daos(db_conn: sqlite3.Connection) -> None:
    """Verify UserDAO, ProductDAO, optimistic reserve, and InventoryMovementDAO."""
    user = UserDAO.create(db_conn, "shopper", "Shopper@PulseCart.io", "ShopPass123!")
    assert user["email"] == "shopper@pulsecart.io"
    with_hash = UserDAO.get_by_username(db_conn, "shopper", include_hash=True)
    assert with_hash is not None
    assert verify_password("ShopPass123!", with_hash["password_hash"])
    assert UserDAO.get_by_email(db_conn, "shopper@pulsecart.io") is not None

    prod = ProductDAO.get_by_sku(db_conn, "MECH-KB-01")
    assert prod is not None
    assert prod["available_stock"] == 24

    # Optimistic reservation succeeds with matching version, fails on stale version
    assert ProductDAO.reserve_with_version(db_conn, prod["id"], 2, prod["version"])
    assert not ProductDAO.reserve_with_version(db_conn, prod["id"], 2, prod["version"])
    updated_prod = ProductDAO.update(db_conn, prod["id"], price=189.0)
    assert updated_prod is not None and updated_prod["price"] == 189.0

    assert len(InventoryMovementDAO.list_for_product(db_conn, prod["id"])) >= 1


def test_cart_promo_order_daos_and_seed_idempotency(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify CartItemDAO, PromoCodeDAO, OrderDAO, and idempotent seeding."""
    customer = UserDAO.get_by_username(db_conn, "customer")
    prod = ProductDAO.get_by_sku(db_conn, "MSE-PRO-03")
    assert customer is not None and prod is not None

    CartItemDAO.upsert_item(db_conn, customer["id"], prod["id"], 2)
    cart = CartItemDAO.list_for_user(db_conn, customer["id"])
    assert len(cart) == 1 and cart[0]["quantity"] == 2

    promo = PromoCodeDAO.get_by_code(db_conn, "PULSE10")
    assert promo is not None
    PromoCodeDAO.increment_use(db_conn, "PULSE10")

    order = OrderDAO.create(
        db_conn,
        user_id=customer["id"],
        subtotal=198.0,
        discount_amount=19.8,
        shipping_fee=0.0,
        tax_amount=14.26,
        total_amount=192.46,
        items=[
            {
                "product_id": prod["id"],
                "sku": prod["sku"],
                "product_name": prod["name"],
                "unit_price": prod["price"],
                "quantity": 2,
                "line_total": 198.0,
            }
        ],
        idempotency_key="idem-day1-001",
        promo_code="PULSE10",
    )
    assert order["status"] == "paid"
    assert len(order["items"]) == 1
    assert OrderDAO.get_by_idempotency_key(db_conn, "idem-day1-001") is not None
    assert len(OrderDAO.list_for_user(db_conn, customer["id"])) == 1
    assert len(OrderDAO.list_all(db_conn)) >= 1
    OrderDAO.update_status(db_conn, order["id"], "shipped")

    CartItemDAO.remove_item(db_conn, customer["id"], prod["id"])
    CartItemDAO.clear_cart(db_conn, customer["id"])

    before = len(ProductDAO.list_products(db_conn))
    seed_database(db_conn)
    assert len(ProductDAO.list_products(db_conn)) == before == 8
