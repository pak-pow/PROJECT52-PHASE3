"""Authentication and user profile REST endpoints for PulseCart v2."""

from contextlib import closing
from typing import Tuple

from flask import Blueprint, Response, current_app, g, jsonify, request

from app.db.connection import get_db_connection
from app.models.user import UserDAO
from app.services.auth_service import AuthError, AuthService, require_auth

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/api/auth/register", methods=["POST"])
def register() -> Tuple[Response, int]:
    """Register a new customer account and return an access token."""
    data = request.get_json(silent=True) or {}
    username = data.get("username", "")
    email = data.get("email", "")
    password = data.get("password", "")
    secret = current_app.config.get("SECRET_KEY")

    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            result = AuthService.register_user(
                conn=conn,
                username=username,
                email=email,
                password=password,
                role="customer",
                secret_key=secret,
            )
        return jsonify(result), 201
    except AuthError as exc:
        return jsonify({"error": str(exc)}), exc.status_code


@auth_bp.route("/api/auth/login", methods=["POST"])
def login() -> Tuple[Response, int]:
    """Authenticate by username or email and return an access token."""
    data = request.get_json(silent=True) or {}
    identifier = (
        data.get("identifier") or data.get("username") or data.get("email") or ""
    )
    password = data.get("password", "")
    secret = current_app.config.get("SECRET_KEY")

    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            result = AuthService.authenticate_user(
                conn=conn,
                identifier=identifier,
                password=password,
                secret_key=secret,
            )
        return jsonify(result), 200
    except AuthError as exc:
        return jsonify({"error": str(exc)}), exc.status_code


@auth_bp.route("/api/auth/me", methods=["GET"])
@require_auth()
def me() -> Tuple[Response, int]:
    """Return the authenticated user's profile."""
    user_id = int(g.current_user["user_id"])
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        user = UserDAO.get_by_id(conn, user_id)
    if not user:
        return jsonify({"error": "User not found."}), 404
    return jsonify({"user": user}), 200
