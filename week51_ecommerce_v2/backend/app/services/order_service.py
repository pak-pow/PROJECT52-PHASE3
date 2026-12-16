"""Idempotent checkout and order fulfillment state machine for PulseCart v2."""

import sqlite3
from typing import Any, Dict, List, Optional, Set

from app.models.cart_item import CartItemDAO
from app.models.order import OrderDAO
from app.models.promo_code import PromoCodeDAO
from app.services.cart_service import CartService
from app.services.inventory_service import InventoryService

VALID_TRANSITIONS: Dict[str, Set[str]] = {
    "pending": {"paid", "canceled"},
    "paid": {"processing", "canceled", "refunded"},
    "processing": {"shipped", "canceled"},
    "shipped": {"delivered"},
    "delivered": {"refunded"},
    "canceled": set(),
    "refunded": set(),
}


class OrderService:
    """Handles idempotent checkout, FSM fulfillment transitions, and refunds."""

    @staticmethod
    def checkout(
        conn: sqlite3.Connection,
        user_id: int,
        shipping_address: str,
        promo_code: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Atomically reserve inventory, apply promo, and create a paid order."""
        clean_key = (
            idempotency_key.strip()
            if idempotency_key and idempotency_key.strip()
            else None
        )
        if clean_key:
            existing = OrderDAO.get_by_idempotency_key(conn, clean_key)
            if existing:
                return existing

        clean_addr = (shipping_address or "").strip()
        if len(clean_addr) < 5:
            raise ValueError("Valid shipping_address is required.")

        quote = CartService.calculate_quote(conn, user_id, promo_code=promo_code)
        if not quote["items"]:
            raise ValueError("Cannot checkout with an empty cart.")

        reserved_pairs: List[tuple[int, int]] = []
        try:
            for item in quote["items"]:
                pid = int(item["product_id"])
                qty = int(item["quantity"])
                InventoryService.reserve_stock(
                    conn, pid, qty, reference_id=clean_key or f"USR-{user_id}"
                )
                reserved_pairs.append((pid, qty))
        except Exception:
            for pid, qty in reserved_pairs:
                InventoryService.release_stock(conn, pid, qty, reference_id="ROLLBACK")
            raise

        order_items = [
            {
                "product_id": i["product_id"],
                "sku": i["sku"],
                "product_name": i["name"],
                "unit_price": i["price"],
                "quantity": i["quantity"],
                "line_total": i["line_total"],
            }
            for i in quote["items"]
        ]

        order = OrderDAO.create(
            conn=conn,
            user_id=user_id,
            subtotal=quote["subtotal"],
            discount_amount=quote["discount_amount"],
            shipping_fee=quote["shipping_fee"],
            tax_amount=quote["tax_amount"],
            total_amount=quote["total_amount"],
            items=order_items,
            idempotency_key=clean_key,
            promo_code=quote["promo_code"],
            shipping_address=clean_addr,
            status="paid",
        )

        if quote["promo_code"]:
            PromoCodeDAO.increment_use(conn, str(quote["promo_code"]))

        CartItemDAO.clear_cart(conn, user_id)
        return order

    @staticmethod
    def transition_status(
        conn: sqlite3.Connection, order_id: int, target_status: str
    ) -> Dict[str, Any]:
        """Advance an order along the fulfillment state machine."""
        order = OrderDAO.get_by_id(conn, order_id)
        if not order:
            raise ValueError("Order not found.")

        current = str(order["status"])
        target = target_status.strip().lower()
        allowed = VALID_TRANSITIONS.get(current, set())
        if target not in allowed:
            raise ValueError(
                f"Invalid order transition from '{current}' to '{target}'."
            )

        ref = f"ORD-{order_id}"
        if target == "shipped":
            for item in order["items"]:
                InventoryService.commit_stock(
                    conn, int(item["product_id"]), int(item["quantity"]), ref
                )
        elif target == "canceled":
            for item in order["items"]:
                InventoryService.release_stock(
                    conn, int(item["product_id"]), int(item["quantity"]), ref
                )
        elif target == "refunded":
            for item in order["items"]:
                pid = int(item["product_id"])
                qty = int(item["quantity"])
                if current == "delivered":
                    InventoryService.return_stock(conn, pid, qty, ref)
                else:
                    InventoryService.release_stock(conn, pid, qty, ref)

        updated = OrderDAO.update_status(conn, order_id, target)
        if not updated:
            raise RuntimeError("Failed to update order status.")
        return updated

    @staticmethod
    def cancel_order(
        conn: sqlite3.Connection,
        order_id: int,
        user_id: int,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        """Cancel an order belonging to user_id (or any order for admin)."""
        order = OrderDAO.get_by_id(conn, order_id)
        if not order:
            raise ValueError("Order not found.")
        if not is_admin and int(order["user_id"]) != int(user_id):
            raise PermissionError("Cannot cancel another customer's order.")
        return OrderService.transition_status(conn, order_id, "canceled")
