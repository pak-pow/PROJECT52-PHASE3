"""Shopping cart and promo quote REST endpoints for PulseCart v2."""

from contextlib import closing
from typing import Tuple

from flask import Blueprint, Response, current_app, g, jsonify, request

from app.db.connection import get_db_connection
from app.services.auth_service import require_auth
from app.services.cart_service import CartService

cart_bp = Blueprint("cart", __name__)


@cart_bp.route("/api/cart", methods=["GET"])
@require_auth()
def get_cart() -> Tuple[Response, int]:
    """Return the authenticated user's cart items and pricing quote."""
    user_id = int(g.current_user["user_id"])
    promo_code = request.args.get("promo_code")
    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            quote = CartService.calculate_quote(conn, user_id, promo_code=promo_code)
        return jsonify(quote), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@cart_bp.route("/api/cart", methods=["POST"])
@require_auth()
def upsert_cart_item() -> Tuple[Response, int]:
    """Add or update an item quantity in the authenticated user's cart."""
    user_id = int(g.current_user["user_id"])
    data = request.get_json(silent=True) or {}
    if "product_id" not in data or "quantity" not in data:
        return jsonify({"error": "product_id and quantity are required."}), 400
    try:
        product_id = int(data["product_id"])
        quantity = int(data["quantity"])
    except (TypeError, ValueError):
        return jsonify({"error": "product_id and quantity must be integers."}), 400

    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            quote = CartService.add_or_update_item(conn, user_id, product_id, quantity)
        return jsonify(quote), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@cart_bp.route("/api/cart", methods=["DELETE"])
@require_auth()
def delete_cart_item() -> Tuple[Response, int]:
    """Remove an item from the authenticated user's cart."""
    user_id = int(g.current_user["user_id"])
    data = request.get_json(silent=True) or {}
    raw_pid = request.args.get("product_id") or data.get("product_id")
    if raw_pid is None:
        return jsonify({"error": "product_id is required."}), 400
    try:
        product_id = int(raw_pid)
    except (TypeError, ValueError):
        return jsonify({"error": "product_id must be an integer."}), 400

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        quote = CartService.remove_item(conn, user_id, product_id)
    return jsonify(quote), 200


@cart_bp.route("/api/cart/quote", methods=["POST"])
@require_auth()
def preview_quote() -> Tuple[Response, int]:
    """Preview cart pricing with an optional promo code."""
    user_id = int(g.current_user["user_id"])
    data = request.get_json(silent=True) or {}
    promo_code = data.get("promo_code")
    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            quote = CartService.calculate_quote(conn, user_id, promo_code=promo_code)
        return jsonify(quote), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
