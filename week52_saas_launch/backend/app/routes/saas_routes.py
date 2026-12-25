"""Client directory and invoice FSM REST endpoints for PulseFlow SaaS."""

from contextlib import closing
from typing import Tuple

from flask import Blueprint, Response, current_app, g, jsonify, request

from app.db.connection import get_db_connection
from app.services.auth_service import require_auth
from app.services.billing_service import QuotaExceededError
from app.services.invoice_service import InvoiceService

saas_bp = Blueprint("saas", __name__)


@saas_bp.route("/api/clients", methods=["GET"])
@require_auth()
def list_clients() -> Tuple[Response, int]:
    """List clients belonging to the authenticated user."""
    user_id = int(g.current_user["user_id"])
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        clients = InvoiceService.list_clients(conn, user_id)
    return jsonify({"clients": clients}), 200


@saas_bp.route("/api/clients", methods=["POST"])
@require_auth()
def create_client() -> Tuple[Response, int]:
    """Create a new client within the user's plan quota."""
    user_id = int(g.current_user["user_id"])
    data = request.get_json(silent=True) or {}
    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            client = InvoiceService.create_client(
                conn=conn,
                user_id=user_id,
                name=str(data.get("name", "")),
                email=str(data.get("email", "")),
                company=str(data.get("company", "")),
                notes=str(data.get("notes", "")),
            )
        return jsonify({"client": client}), 201
    except QuotaExceededError as exc:
        return jsonify({"error": str(exc)}), exc.status_code
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@saas_bp.route("/api/invoices", methods=["GET"])
@require_auth()
def list_invoices() -> Tuple[Response, int]:
    """List invoices belonging to the authenticated user."""
    user_id = int(g.current_user["user_id"])
    status = request.args.get("status")
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        invoices = InvoiceService.list_invoices(conn, user_id, status=status)
    return jsonify({"invoices": invoices}), 200


@saas_bp.route("/api/invoices", methods=["POST"])
@require_auth()
def create_invoice() -> Tuple[Response, int]:
    """Create a draft multi-line invoice within monthly plan quota."""
    user_id = int(g.current_user["user_id"])
    data = request.get_json(silent=True) or {}
    if "client_id" not in data:
        return jsonify({"error": "client_id is required."}), 400
    try:
        client_id = int(data["client_id"])
        discount_amount = float(data.get("discount_amount", 0.0))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid client_id or discount_amount."}), 400

    items = data.get("items") or []
    due_date = str(data.get("due_date", ""))

    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            invoice = InvoiceService.create_invoice(
                conn=conn,
                user_id=user_id,
                client_id=client_id,
                items=items,
                discount_amount=discount_amount,
                due_date=due_date,
            )
        return jsonify({"invoice": invoice}), 201
    except QuotaExceededError as exc:
        return jsonify({"error": str(exc)}), exc.status_code
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


def _transition_invoice_route(
    invoice_id: int, next_status: str
) -> Tuple[Response, int]:
    user_id = int(g.current_user["user_id"])
    is_admin = str(g.current_user["role"]) == "admin"
    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            invoice = InvoiceService.transition_invoice(
                conn=conn,
                user_id=user_id,
                invoice_id=invoice_id,
                next_status=next_status,
                is_admin=is_admin,
            )
        return jsonify({"invoice": invoice}), 200
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        status_code = 404 if "not found" in str(exc).lower() else 400
        return jsonify({"error": str(exc)}), status_code


@saas_bp.route("/api/invoices/<int:invoice_id>/send", methods=["POST"])
@require_auth()
def send_invoice(invoice_id: int) -> Tuple[Response, int]:
    """Transition a draft invoice to sent and queue email notification."""
    return _transition_invoice_route(invoice_id, "sent")


@saas_bp.route("/api/invoices/<int:invoice_id>/pay", methods=["POST"])
@require_auth()
def pay_invoice(invoice_id: int) -> Tuple[Response, int]:
    """Mark a sent/overdue invoice as paid and queue payment receipt."""
    return _transition_invoice_route(invoice_id, "paid")


@saas_bp.route("/api/invoices/<int:invoice_id>/void", methods=["POST"])
@require_auth()
def void_invoice(invoice_id: int) -> Tuple[Response, int]:
    """Void an unpaid invoice."""
    return _transition_invoice_route(invoice_id, "void")
