"""Customer checkout, order history, and cancellation REST endpoints."""

from contextlib import closing
from typing import Tuple

from flask import Blueprint, Response, current_app, g, jsonify, request

from app.db.connection import get_db_connection
from app.models.order import OrderDAO
from app.services.auth_service import require_auth
from app.services.inventory_service import OutOfStockError
from app.services.order_service import OrderService

order_bp = Blueprint("orders", __name__)


@order_bp.route("/api/orders/checkout", methods=["POST"])
@require_auth()
def checkout() -> Tuple[Response, int]:
    """Place an idempotent order from the authenticated user's cart."""
    user_id = int(g.current_user["user_id"])
    data = request.get_json(silent=True) or {}
    shipping_address = str(data.get("shipping_address", ""))
    promo_code = data.get("promo_code")
    idempotency_key = request.headers.get("Idempotency-Key") or data.get(
        "idempotency_key"
    )

    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            order = OrderService.checkout(
                conn=conn,
                user_id=user_id,
                shipping_address=shipping_address,
                promo_code=promo_code,
                idempotency_key=idempotency_key,
            )
        return jsonify({"order": order}), 201
    except OutOfStockError as exc:
        return jsonify({"error": str(exc)}), 409
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@order_bp.route("/api/orders", methods=["GET"])
@require_auth()
def list_my_orders() -> Tuple[Response, int]:
    """List orders belonging to the authenticated customer."""
    user_id = int(g.current_user["user_id"])
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        orders = OrderDAO.list_for_user(conn, user_id)
    return jsonify({"orders": orders}), 200


@order_bp.route("/api/orders/<int:order_id>/cancel", methods=["POST"])
@require_auth()
def cancel_my_order(order_id: int) -> Tuple[Response, int]:
    """Cancel an eligible order owned by the authenticated user."""
    user_id = int(g.current_user["user_id"])
    role = str(g.current_user["role"])

    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            updated = OrderService.cancel_order(
                conn, order_id, user_id, is_admin=(role == "admin")
            )
        return jsonify({"order": updated}), 200
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        status_code = 404 if "not found" in str(exc).lower() else 400
        return jsonify({"error": str(exc)}), status_code
