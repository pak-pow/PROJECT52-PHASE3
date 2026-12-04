"""HS256 JWT authentication service and RBAC decorator for PulseTrade."""

import base64
import hashlib
import hmac
import json
import sqlite3
import time
from contextlib import closing
from functools import wraps
from typing import Any, Callable, Dict, Optional, Tuple

from flask import current_app, g, jsonify, request

from app.db.connection import get_db_connection
from app.models.user import UserDAO, verify_password


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


class AuthService:
    """Stateless HS256 JWT authentication and user session management."""

    @staticmethod
    def encode_token(
        user: Dict[str, Any],
        secret_key: str,
        expires_in_seconds: int = 86400,
    ) -> str:
        """Create a signed HS256 JWT for the given user record."""
        now = int(time.time())
        header = {"alg": "HS256", "typ": "JWT"}
        payload = {
            "sub": str(user["id"]),
            "username": user["username"],
            "role": user["role"],
            "iat": now,
            "exp": now + expires_in_seconds,
        }
        h_seg = _b64url_encode(
            json.dumps(header, separators=(",", ":")).encode("utf-8")
        )
        p_seg = _b64url_encode(
            json.dumps(payload, separators=(",", ":")).encode("utf-8")
        )
        signing_input = f"{h_seg}.{p_seg}".encode("ascii")
        sig = hmac.new(
            secret_key.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        return f"{h_seg}.{p_seg}.{_b64url_encode(sig)}"

    @staticmethod
    def decode_token(token: str, secret_key: str) -> Dict[str, Any]:
        """Verify HS256 signature and expiration, returning JWT claims."""
        parts = token.strip().split(".")
        if len(parts) != 3:
            raise ValueError("Malformed JWT token.")

        h_seg, p_seg, sig_seg = parts
        signing_input = f"{h_seg}.{p_seg}".encode("ascii")
        expected_sig = hmac.new(
            secret_key.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        actual_sig = _b64url_decode(sig_seg)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid JWT signature.")

        payload = json.loads(_b64url_decode(p_seg).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("JWT token has expired.")
        return payload

    @staticmethod
    def register(
        conn: sqlite3.Connection,
        username: str,
        email: str,
        password: str,
        secret_key: str,
        initial_cash: float = 100000.0,
    ) -> Tuple[Dict[str, Any], str]:
        """Register a new trader account and issue a JWT token."""
        clean_user = (username or "").strip()
        clean_email = (email or "").strip().lower()
        if len(clean_user) < 3:
            raise ValueError("Username must be at least 3 characters.")
        if "@" not in clean_email:
            raise ValueError("Valid email address is required.")
        if len(password or "") < 6:
            raise ValueError("Password must be at least 6 characters.")

        if UserDAO.get_by_username(conn, clean_user):
            raise LookupError("Username is already taken.")
        if UserDAO.get_by_email(conn, clean_email):
            raise LookupError("Email is already registered.")

        user = UserDAO.create(
            conn=conn,
            username=clean_user,
            email=clean_email,
            password=password,
            role="trader",
            cash_balance=initial_cash,
        )
        token = AuthService.encode_token(user, secret_key=secret_key)
        return user, token

    @staticmethod
    def login(
        conn: sqlite3.Connection,
        identifier: str,
        password: str,
        secret_key: str,
    ) -> Tuple[Dict[str, Any], str]:
        """Authenticate by username or email and return user + JWT token."""
        ident = (identifier or "").strip()
        if not ident or not password:
            raise ValueError("Username/email and password are required.")

        user = UserDAO.get_by_username(conn, ident, include_hash=True)
        if not user:
            user = UserDAO.get_by_email(conn, ident, include_hash=True)
        if not user or not verify_password(password, user["password_hash"]):
            raise PermissionError("Invalid credentials.")

        public_user = {k: v for k, v in user.items() if k != "password_hash"}
        token = AuthService.encode_token(public_user, secret_key=secret_key)
        return public_user, token


def require_auth(roles: Optional[Tuple[str, ...]] = None) -> Callable:
    """Flask route decorator enforcing Bearer JWT authentication and optional roles."""

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            auth_header = request.headers.get("Authorization", "")
            if not auth_header.startswith("Bearer "):
                return (
                    jsonify(
                        {
                            "status": "error",
                            "message": "Authorization Bearer token required.",
                        }
                    ),
                    401,
                )

            token = auth_header[7:].strip()
            secret = str(current_app.config["SECRET_KEY"])
            try:
                claims = AuthService.decode_token(token, secret_key=secret)
                user_id = int(claims["sub"])
            except Exception as exc:
                return (
                    jsonify({"status": "error", "message": str(exc)}),
                    401,
                )

            with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
                user = UserDAO.get_by_id(conn, user_id)

            if not user:
                return (
                    jsonify({"status": "error", "message": "User not found."}),
                    401,
                )

            if roles and user["role"] not in roles:
                return (
                    jsonify(
                        {
                            "status": "error",
                            "message": "Insufficient permissions.",
                        }
                    ),
                    403,
                )

            g.current_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator
