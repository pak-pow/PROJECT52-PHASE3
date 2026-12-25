"""Admin analytics, email outbox, users, and observability metrics endpoints."""

from contextlib import closing
from typing import Tuple

from flask import Blueprint, Response, current_app, jsonify, request

from app.db.connection import get_db_connection
from app.services.analytics_service import AnalyticsService
from app.services.auth_service import require_auth
from app.services.email_service import EmailService

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/api/admin/analytics", methods=["GET"])
@require_auth(roles=("admin",))
def get_analytics() -> Tuple[Response, int]:
    """Return MRR, ARR, churn, plan breakdown, invoice volume, and outbox."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        dashboard = AnalyticsService.get_admin_dashboard(conn)
    return jsonify(dashboard), 200


@admin_bp.route("/api/admin/outbox", methods=["GET"])
@require_auth(roles=("admin",))
def get_outbox() -> Tuple[Response, int]:
    """List recent transactional emails in the outbox."""
    try:
        limit = int(request.args.get("limit", 25))
    except (TypeError, ValueError):
        return jsonify({"error": "limit must be an integer."}), 400

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        emails = EmailService.list_outbox(conn, limit=limit)
    return jsonify({"emails": emails}), 200


@admin_bp.route("/api/admin/users", methods=["GET"])
@require_auth(roles=("admin",))
def get_users() -> Tuple[Response, int]:
    """List all users with subscription plan and usage activity."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        users = AnalyticsService.get_user_activity(conn)
    return jsonify({"users": users}), 200


@admin_bp.route("/api/metrics", methods=["GET"])
def get_metrics() -> Tuple[Response, int]:
    """Return in-process HTTP request count, status classes, and latency."""
    collector = current_app.extensions.get("pulseflow_metrics")
    if collector is None:
        return jsonify({"total_requests": 0, "avg_latency_ms": 0.0}), 200
    return jsonify(collector.snapshot()), 200
