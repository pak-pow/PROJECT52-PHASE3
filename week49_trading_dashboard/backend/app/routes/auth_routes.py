"""Authentication REST endpoints for PulseTrade."""

from contextlib import closing

from flask import Blueprint, Response, current_app, g, jsonify, request

from app.config.settings import Config
from app.db.connection import get_db_connection
from app.services.auth_service import AuthService, require_auth

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.route("/register", methods=["POST"])
def register() -> tuple[Response, int]:
    """Register a new trader account."""
    payload = request.get_json(silent=True) or {}
    username = str(payload.get("username") or "")
    email = str(payload.get("email") or "")
    password = str(payload.get("password") or "")
    secret = str(current_app.config["SECRET_KEY"])

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        try:
            user, token = AuthService.register(
                conn=conn,
                username=username,
                email=email,
                password=password,
                secret_key=secret,
                initial_cash=Config.DEFAULT_CASH_BALANCE,
            )
        except LookupError as exc:
            return jsonify({"status": "error", "message": str(exc)}), 409
        except ValueError as exc:
            return jsonify({"status": "error", "message": str(exc)}), 400

    return (
        jsonify({"status": "success", "data": {"user": user, "token": token}}),
        201,
    )


@auth_bp.route("/login", methods=["POST"])
def login() -> tuple[Response, int]:
    """Authenticate trader and return JWT Bearer token."""
    payload = request.get_json(silent=True) or {}
    identifier = str(payload.get("username") or payload.get("email") or "")
    password = str(payload.get("password") or "")
    secret = str(current_app.config["SECRET_KEY"])

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        try:
            user, token = AuthService.login(
                conn=conn,
                identifier=identifier,
                password=password,
                secret_key=secret,
            )
        except PermissionError as exc:
            return jsonify({"status": "error", "message": str(exc)}), 401
        except ValueError as exc:
            return jsonify({"status": "error", "message": str(exc)}), 400

    return (
        jsonify({"status": "success", "data": {"user": user, "token": token}}),
        200,
    )


@auth_bp.route("/me", methods=["GET"])
@require_auth()
def current_profile() -> tuple[Response, int]:
    """Return authenticated trader profile."""
    return jsonify({"status": "success", "data": {"user": g.current_user}}), 200
