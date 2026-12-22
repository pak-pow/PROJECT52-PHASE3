"""Unit tests for AuthService, RBAC decorator, and EmailService."""

import base64
import json
import sqlite3

import pytest
from flask import g, jsonify

from app import create_app
from app.models import SubscriptionDAO
from app.services import (
    AuthError,
    AuthService,
    EmailService,
    create_access_token,
    decode_access_token,
    require_auth,
)


def test_register_provisions_plan_and_welcome_email(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify registration creates Free plan, welcome email, and signed JWT."""
    res = AuthService.register_user(
        db_conn,
        username="freelancer1",
        email="Freelancer1@Example.com",
        password="StrongPassword123!",
    )
    user = res["user"]
    assert user["username"] == "freelancer1"
    assert user["email"] == "freelancer1@example.com"
    assert user["role"] == "member"

    sub = SubscriptionDAO.get_for_user(db_conn, int(user["id"]))
    assert sub is not None
    assert sub["plan_slug"] == "free"

    outbox = EmailService.list_outbox(db_conn)
    assert len(outbox) == 1
    assert outbox[0]["template_name"] == "welcome"
    assert outbox[0]["recipient_email"] == "freelancer1@example.com"

    claims = decode_access_token(res["token"])
    assert claims["sub"] == str(user["id"])
    assert claims["role"] == "member"

    # Duplicate checks -> 409
    with pytest.raises(AuthError) as dup_u:
        AuthService.register_user(
            db_conn, "freelancer1", "other@example.com", "StrongPassword123!"
        )
    assert dup_u.value.status_code == 409

    with pytest.raises(AuthError) as dup_e:
        AuthService.register_user(
            db_conn, "otheruser", "freelancer1@example.com", "StrongPassword123!"
        )
    assert dup_e.value.status_code == 409

    # Login by username and email
    l1 = AuthService.authenticate_user(db_conn, "freelancer1", "StrongPassword123!")
    l2 = AuthService.authenticate_user(
        db_conn, "freelancer1@example.com", "StrongPassword123!"
    )
    assert l1["user"]["id"] == user["id"]
    assert l2["user"]["id"] == user["id"]

    with pytest.raises(AuthError) as bad_pw:
        AuthService.authenticate_user(db_conn, "freelancer1", "wrongpass")
    assert bad_pw.value.status_code == 401


def test_jwt_errors_and_require_auth_rbac() -> None:
    """Verify JWT validation failures and Flask RBAC decorator enforcement."""
    tok = create_access_token(
        {"id": 2, "username": "alice", "role": "member"},
        secret_key="sec-key",
    )
    with pytest.raises(AuthError):
        decode_access_token("", secret_key="sec-key")
    with pytest.raises(AuthError):
        decode_access_token("bad.token", secret_key="sec-key")
    with pytest.raises(AuthError):
        decode_access_token(tok[:-2] + "zz", secret_key="sec-key")

    expired = create_access_token(
        {"id": 2, "username": "alice", "role": "member"},
        secret_key="sec-key",
        expires_in=-10,
    )
    with pytest.raises(AuthError):
        decode_access_token(expired, secret_key="sec-key")

    none_hdr = (
        base64.urlsafe_b64encode(json.dumps({"alg": "none"}).encode("utf-8"))
        .rstrip(b"=")
        .decode("ascii")
    )
    with pytest.raises(AuthError):
        decode_access_token(f"{none_hdr}.{tok.split('.')[1]}.sig", secret_key="sec-key")

    app = create_app({"DB_PATH": ":memory:", "SECRET_KEY": "sec-key"})

    @app.route("/api/test/me")
    @require_auth()
    def me_route():
        return jsonify(g.current_user), 200

    @app.route("/api/test/admin")
    @require_auth(roles=("admin",))
    def admin_route():
        return jsonify({"ok": True}), 200

    client = app.test_client()
    assert client.get("/api/test/me").status_code == 401
    assert (
        client.get(
            "/api/test/me", headers={"Authorization": "Bearer invalid.tok.en"}
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/test/me", headers={"Authorization": f"Bearer {tok}"}
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/test/admin", headers={"Authorization": f"Bearer {tok}"}
        ).status_code
        == 403
    )

    admin_tok = create_access_token(
        {"id": 1, "username": "admin", "role": "admin"},
        secret_key="sec-key",
    )
    assert (
        client.get(
            "/api/test/admin", headers={"Authorization": f"Bearer {admin_tok}"}
        ).status_code
        == 200
    )


def test_email_service_templates_and_transport(db_conn: sqlite3.Connection) -> None:
    """Verify transactional email rendering, transport hook, and failure handling."""
    delivered: list[tuple[str, str, str]] = []

    def ok_transport(recipient: str, subject: str, body: str) -> None:
        delivered.append((recipient, subject, body))

    row = EmailService.send_templated_email(
        db_conn,
        recipient_email="client@acme.example",
        template_name="invoice_sent",
        context={
            "invoice_number": "INV-2026",
            "client_name": "Acme Robotics",
            "total_amount": 450.5,
            "due_date": "2026-12-31",
        },
        transport=ok_transport,
    )
    assert row["status"] == "sent"
    assert "INV-2026" in row["subject"]
    assert "$450.50" in row["body_text"]
    assert len(delivered) == 1

    def failing_transport(recipient: str, subject: str, body: str) -> None:
        raise RuntimeError("SMTP unavailable")

    failed_row = EmailService.send_templated_email(
        db_conn,
        recipient_email="client@acme.example",
        template_name="payment_receipt",
        context={
            "invoice_number": "INV-2026",
            "client_name": "Acme Robotics",
            "total_amount": 450.5,
        },
        transport=failing_transport,
    )
    assert failed_row["status"] == "failed"

    with pytest.raises(ValueError):
        EmailService.render_template("nonexistent", {})
