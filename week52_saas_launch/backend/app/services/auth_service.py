"""HS256 JWT authentication and RBAC authorization service for PulseFlow SaaS."""

import base64
import hashlib
import hmac
import json
import sqlite3
import time
from functools import wraps
from typing import Any, Callable, Dict, Iterable, Optional, TypeVar

from flask import current_app, g, jsonify, request

from app.config.settings import Config
from app.models.plan import PlanDAO, SubscriptionDAO
from app.models.user import UserDAO, verify_password
from app.services.email_service import EmailService

F = TypeVar("F", bound=Callable[..., Any])

VALID_ROLES = ("member", "admin")


class AuthError(ValueError):
    """Authentication or authorization error with HTTP status code."""

    def __init__(self, message: str, status_code: int = 401) -> None:
        super().__init__(message)
        self.status_code = status_code


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def create_access_token(
    user: Dict[str, Any],
    secret_key: Optional[str] = None,
    expires_in: int = 86400,
) -> str:
    """Create a signed HS256 JWT for the given user record."""
    secret = (secret_key or Config.SECRET_KEY).encode("utf-8")
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(user["id"]),
        "username": user["username"],
        "role": user["role"],
        "iat": now,
        "exp": now + int(expires_in),
    }
    header_b64 = _b64url_encode(
        json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    payload_b64 = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(secret, signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"


def decode_access_token(token: str, secret_key: Optional[str] = None) -> Dict[str, Any]:
    """Verify and decode an HS256 JWT, raising AuthError if invalid or expired."""
    if not token or not isinstance(token, str):
        raise AuthError("Missing authentication token.", status_code=401)

    parts = token.split(".")
    if len(parts) != 3:
        raise AuthError("Malformed authentication token.", status_code=401)

    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        provided_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise AuthError("Invalid token encoding.", status_code=401) from exc

    if header.get("alg") != "HS256":
        raise AuthError("Unsupported token algorithm.", status_code=401)

    secret = (secret_key or Config.SECRET_KEY).encode("utf-8")
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(secret, signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise AuthError("Invalid token signature.", status_code=401)

    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or int(time.time()) >= int(exp):
        raise AuthError("Authentication token has expired.", status_code=401)

    return payload


class AuthService:
    """User registration, login, workspace provisioning, and token issuance."""

    @staticmethod
    def register_user(
        conn: sqlite3.Connection,
        username: str,
        email: str,
        password: str,
        role: str = "member",
        secret_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Register a user, provision Free plan, enqueue welcome email, return JWT."""
        clean_username = (username or "").strip()
        clean_email = (email or "").strip().lower()
        clean_role = (role or "member").strip().lower()

        if len(clean_username) < 3:
            raise AuthError(
                "Username must be at least 3 characters long.", status_code=400
            )
        if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
            raise AuthError("Valid email address is required.", status_code=400)
        if not password or len(password) < 6:
            raise AuthError(
                "Password must be at least 6 characters long.", status_code=400
            )
        if clean_role not in VALID_ROLES:
            raise AuthError(f"Invalid role '{role}'.", status_code=400)

        if UserDAO.get_by_username(conn, clean_username):
            raise AuthError("Username is already taken.", status_code=409)
        if UserDAO.get_by_email(conn, clean_email):
            raise AuthError("Email is already registered.", status_code=409)

        user = UserDAO.create(
            conn=conn,
            username=clean_username,
            email=clean_email,
            password=password,
            role=clean_role,
        )

        free_plan = PlanDAO.get_by_slug(conn, "free")
        plan_name = "Starter Free"
        if free_plan:
            SubscriptionDAO.upsert_for_user(
                conn, int(user["id"]), int(free_plan["id"]), status="active"
            )
            plan_name = str(free_plan["name"])

        EmailService.send_templated_email(
            conn=conn,
            recipient_email=clean_email,
            template_name="welcome",
            context={"username": clean_username, "plan_name": plan_name},
            user_id=int(user["id"]),
        )

        token = create_access_token(user, secret_key=secret_key)
        return {"user": user, "token": token}

    @staticmethod
    def authenticate_user(
        conn: sqlite3.Connection,
        identifier: str,
        password: str,
        secret_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Authenticate by username or email and return user metadata plus JWT."""
        clean_id = (identifier or "").strip()
        if not clean_id or not password:
            raise AuthError(
                "Username/email and password are required.", status_code=400
            )

        if "@" in clean_id:
            record = UserDAO.get_by_email(conn, clean_id, include_hash=True)
        else:
            record = UserDAO.get_by_username(conn, clean_id, include_hash=True)

        if not record or not verify_password(password, record["password_hash"]):
            raise AuthError("Invalid credentials.", status_code=401)

        public_user = {
            "id": record["id"],
            "username": record["username"],
            "email": record["email"],
            "role": record["role"],
            "created_at": record["created_at"],
        }
        token = create_access_token(public_user, secret_key=secret_key)
        return {"user": public_user, "token": token}


def require_auth(roles: Optional[Iterable[str]] = None) -> Callable[[F], F]:
    """Flask route decorator enforcing JWT authentication and optional RBAC roles."""
    allowed_roles = tuple(roles) if roles is not None else None

    def decorator(func: F) -> F:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            auth_header = request.headers.get("Authorization", "")
            if not auth_header.startswith("Bearer "):
                return (
                    jsonify({"error": "Missing or invalid Authorization header."}),
                    401,
                )

            token = auth_header[7:].strip()
            secret_key = current_app.config.get("SECRET_KEY", Config.SECRET_KEY)
            try:
                payload = decode_access_token(token, secret_key=secret_key)
            except AuthError as exc:
                return jsonify({"error": str(exc)}), exc.status_code

            if allowed_roles and payload.get("role") not in allowed_roles:
                return jsonify({"error": "Insufficient permissions."}), 403

            g.current_user = {
                "user_id": int(payload["sub"]),
                "username": payload["username"],
                "role": payload["role"],
            }
            return func(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator
