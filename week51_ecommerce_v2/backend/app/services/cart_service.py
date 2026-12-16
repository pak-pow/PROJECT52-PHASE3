"""Shopping cart management, promo validation, and pricing engine."""

import sqlite3
from typing import Any, Dict, List, Optional

from app.config.settings import Config
from app.models.cart_item import CartItemDAO
from app.models.product import ProductDAO
from app.models.promo_code import PromoCodeDAO


class CartService:
    """Manages persistent carts, promo discounts, shipping, and tax."""

    @staticmethod
    def add_or_update_item(
        conn: sqlite3.Connection,
        user_id: int,
        product_id: int,
        quantity: int,
    ) -> Dict[str, Any]:
        """Add or update a product quantity in the user's cart."""
        qty = int(quantity)
        if qty <= 0:
            raise ValueError("Cart quantity must be positive.")

        prod = ProductDAO.get_by_id(conn, product_id)
        if not prod or not prod["is_active"]:
            raise ValueError("Product not found or inactive.")

        if qty > int(prod["available_stock"]):
            raise ValueError(
                f"Only {prod['available_stock']} units of {prod['sku']} available."
            )

        CartItemDAO.upsert_item(conn, user_id, product_id, qty)
        return CartService.calculate_quote(conn, user_id)

    @staticmethod
    def remove_item(
        conn: sqlite3.Connection, user_id: int, product_id: int
    ) -> Dict[str, Any]:
        """Remove a product from the user's cart and return updated quote."""
        CartItemDAO.remove_item(conn, user_id, product_id)
        return CartService.calculate_quote(conn, user_id)

    @staticmethod
    def validate_promo(
        conn: sqlite3.Connection, promo_code: str, subtotal: float
    ) -> Dict[str, Any]:
        """Validate a promo code against active status, usage, and min subtotal."""
        promo = PromoCodeDAO.get_by_code(conn, promo_code)
        if not promo or not promo["is_active"]:
            raise ValueError(f"Invalid or inactive promo code: {promo_code}")
        if int(promo["used_count"]) >= int(promo["max_uses"]):
            raise ValueError("Promo code usage limit reached.")
        if subtotal < float(promo["min_subtotal"]):
            raise ValueError(
                f"Promo {promo['code']} requires minimum subtotal of "
                f"${float(promo['min_subtotal']):.2f}."
            )
        return promo

    @staticmethod
    def calculate_quote(
        conn: sqlite3.Connection,
        user_id: int,
        promo_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Compute itemized cart subtotal, promo discount, shipping, tax, and total."""
        raw_items = CartItemDAO.list_for_user(conn, user_id)
        items: List[Dict[str, Any]] = []
        subtotal = 0.0

        for row in raw_items:
            line_total = round(float(row["price"]) * int(row["quantity"]), 2)
            subtotal = round(subtotal + line_total, 2)
            item = dict(row)
            item["line_total"] = line_total
            items.append(item)

        discount_amount = 0.0
        applied_promo: Optional[str] = None
        if promo_code and promo_code.strip() and subtotal > 0.0:
            promo = CartService.validate_promo(conn, promo_code, subtotal)
            applied_promo = promo["code"]
            if promo["discount_type"] == "percent":
                discount_amount = round(
                    subtotal * (float(promo["discount_value"]) / 100.0), 2
                )
            else:
                discount_amount = round(
                    min(subtotal, float(promo["discount_value"])), 2
                )

        discounted = round(max(0.0, subtotal - discount_amount), 2)
        if subtotal == 0.0 or discounted >= Config.FREE_SHIPPING_THRESHOLD:
            shipping_fee = 0.0
        else:
            shipping_fee = Config.FLAT_SHIPPING_FEE

        tax_amount = round(discounted * Config.TAX_RATE, 2)
        total_amount = round(discounted + shipping_fee + tax_amount, 2)

        return {
            "items": items,
            "item_count": sum(int(i["quantity"]) for i in items),
            "subtotal": subtotal,
            "discount_amount": discount_amount,
            "shipping_fee": shipping_fee,
            "tax_amount": tax_amount,
            "total_amount": total_amount,
            "promo_code": applied_promo,
        }
