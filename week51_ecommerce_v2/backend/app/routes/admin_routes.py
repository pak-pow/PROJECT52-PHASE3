"""Admin analytics, low-stock alerts, and order FSM REST endpoints."""

from contextlib import closing
from typing import Tuple

from flask import Blueprint, Response, current_app, jsonify, request

from app.db.connection import get_db_connection
from app.models.order import OrderDAO
from app.services.analytics_service import AnalyticsService
from app.services.auth_service import require_auth
from app.services.inventory_service import InventoryService
from app.services.order_service import OrderService

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/api/admin/analytics", methods=["GET"])
@require_auth(roles=("admin",))
def get_analytics() -> Tuple[Response, int]:
    """Return store revenue KPIs, top SKUs, and operational alerts."""
    try:
        top_limit = int(request.args.get("top_limit", 5))
    except (TypeError, ValueError):
        return jsonify({"error": "top_limit must be an integer."}), 400

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        summary = AnalyticsService.get_dashboard_summary(conn, top_limit=top_limit)
    return jsonify(summary), 200


@admin_bp.route("/api/admin/low-stock", methods=["GET"])
@require_auth(roles=("admin",))
def get_low_stock() -> Tuple[Response, int]:
    """List active products at or below their low-stock threshold."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        items = InventoryService.list_low_stock(conn)
    return jsonify({"low_stock_items": items, "count": len(items)}), 200


@admin_bp.route("/api/admin/orders", methods=["GET"])
@require_auth(roles=("admin",))
def list_all_orders() -> Tuple[Response, int]:
    """List all orders across customers, optionally filtered by status."""
    status = request.args.get("status")
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        orders = OrderDAO.list_all(conn, status=status)
    return jsonify({"orders": orders}), 200


@admin_bp.route("/api/admin/orders/<int:order_id>/status", methods=["PUT"])
@require_auth(roles=("admin",))
def update_order_status(order_id: int) -> Tuple[Response, int]:
    """Advance an order through the fulfillment FSM (admin only)."""
    data = request.get_json(silent=True) or {}
    next_status = str(data.get("status", "")).strip().lower()
    if not next_status:
        return jsonify({"error": "status is required."}), 400

    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            order = OrderService.transition_status(conn, order_id, next_status)
        return jsonify({"order": order}), 200
    except ValueError as exc:
        status_code = 404 if "not found" in str(exc).lower() else 400
        return jsonify({"error": str(exc)}), status_code
