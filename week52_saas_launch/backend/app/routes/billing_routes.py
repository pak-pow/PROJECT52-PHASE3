"""Subscription billing, plan quotas, and webhook REST endpoints."""

from contextlib import closing
from typing import Tuple

from flask import Blueprint, Response, current_app, g, jsonify, request

from app.db.connection import get_db_connection
from app.services.auth_service import require_auth
from app.services.billing_service import BillingError, BillingService

billing_bp = Blueprint("billing", __name__)


@billing_bp.route("/api/billing/plans", methods=["GET"])
def list_plans() -> Tuple[Response, int]:
    """Return all active SaaS pricing tiers."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        plans = BillingService.list_plans(conn)
    return jsonify({"plans": plans}), 200


@billing_bp.route("/api/billing/subscription", methods=["GET"])
@require_auth()
def get_subscription() -> Tuple[Response, int]:
    """Return the authenticated user's active subscription and usage."""
    user_id = int(g.current_user["user_id"])
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        sub = BillingService.get_subscription(conn, user_id)
    return jsonify({"subscription": sub}), 200


@billing_bp.route("/api/billing/subscribe", methods=["POST"])
@require_auth()
def subscribe() -> Tuple[Response, int]:
    """Upgrade or switch the authenticated user's subscription tier."""
    user_id = int(g.current_user["user_id"])
    data = request.get_json(silent=True) or {}
    plan_slug = str(data.get("plan_slug", "")).strip().lower()
    if not plan_slug:
        return jsonify({"error": "plan_slug is required."}), 400

    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            sub = BillingService.subscribe_user(conn, user_id, plan_slug)
        return jsonify({"subscription": sub}), 200
    except BillingError as exc:
        return jsonify({"error": str(exc)}), exc.status_code


@billing_bp.route("/api/billing/cancel", methods=["POST"])
@require_auth()
def cancel_subscription() -> Tuple[Response, int]:
    """Cancel the authenticated user's subscription."""
    user_id = int(g.current_user["user_id"])
    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            sub = BillingService.cancel_subscription(conn, user_id)
        return jsonify({"subscription": sub}), 200
    except BillingError as exc:
        return jsonify({"error": str(exc)}), exc.status_code


@billing_bp.route("/api/billing/webhook", methods=["POST"])
def handle_webhook() -> Tuple[Response, int]:
    """Verify HMAC-SHA256 signature and process Stripe-style billing events."""
    sig = request.headers.get("X-Webhook-Signature", "")
    secret = current_app.config.get("WEBHOOK_SECRET")
    raw_body = request.get_data()

    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            result = BillingService.process_webhook(
                conn=conn,
                payload_bytes=raw_body,
                signature_header=sig,
                secret=secret,
            )
        return jsonify(result), 200
    except BillingError as exc:
        return jsonify({"error": str(exc)}), exc.status_code
