"""Unit tests for AuthService, RBAC decorator, and AnalyticsService."""

import base64
import json
import sqlite3

import pytest
from flask import g, jsonify

from app import create_app
from app.models.product import ProductDAO
from app.models.user import UserDAO
from app.services.analytics_service import AnalyticsService
from app.services.auth_service import (
    AuthError,
    AuthService,
    create_access_token,
    decode_access_token,
    require_auth,
)
from app.services.cart_service import CartService
from app.services.order_service import OrderService


def test_register_login_and_jwt_validation(db_conn: sqlite3.Connection) -> None:
    """Verify registration, login by username/email, and JWT verification."""
    reg = AuthService.register_user(
        db_conn,
        username="newbuyer",
        email="NewBuyer@Example.com",
        password="securepass123",
    )
    assert reg["user"]["username"] == "newbuyer"
    assert reg["user"]["email"] == "newbuyer@example.com"
    assert reg["user"]["role"] == "customer"

    claims = decode_access_token(reg["token"])
    assert claims["sub"] == str(reg["user"]["id"])
    assert claims["role"] == "customer"

    # Duplicate username / email rejected with 409
    with pytest.raises(AuthError) as dup_user:
        AuthService.register_user(
            db_conn, "newbuyer", "other@example.com", "securepass123"
        )
    assert dup_user.value.status_code == 409

    with pytest.raises(AuthError) as dup_email:
        AuthService.register_user(
            db_conn, "otheruser", "newbuyer@example.com", "securepass123"
        )
    assert dup_email.value.status_code == 409

    # Validation errors
    with pytest.raises(AuthError):
        AuthService.register_user(db_conn, "ab", "a@b.com", "securepass123")
    with pytest.raises(AuthError):
        AuthService.register_user(db_conn, "validuser", "bad-email", "securepass123")
    with pytest.raises(AuthError):
        AuthService.register_user(db_conn, "validuser", "v@b.com", "123")
    with pytest.raises(AuthError):
        AuthService.register_user(
            db_conn, "validuser", "v@b.com", "123456", role="superadmin"
        )

    # Login by username and email
    login_u = AuthService.authenticate_user(db_conn, "newbuyer", "securepass123")
    login_e = AuthService.authenticate_user(
        db_conn, "newbuyer@example.com", "securepass123"
    )
    assert login_u["user"]["id"] == reg["user"]["id"]
    assert login_e["user"]["id"] == reg["user"]["id"]

    with pytest.raises(AuthError) as bad_pw:
        AuthService.authenticate_user(db_conn, "newbuyer", "wrongpass")
    assert bad_pw.value.status_code == 401

    # Tampered, expired, malformed, and wrong-alg tokens fail
    tampered = reg["token"][:-2] + ("aa" if not reg["token"].endswith("aa") else "bb")
    with pytest.raises(AuthError):
        decode_access_token(tampered)

    with pytest.raises(AuthError):
        decode_access_token("not-a-jwt")

    expired = create_access_token(reg["user"], expires_in=-5)
    with pytest.raises(AuthError):
        decode_access_token(expired)

    none_hdr = (
        base64.urlsafe_b64encode(json.dumps({"alg": "none"}).encode("utf-8"))
        .rstrip(b"=")
        .decode("ascii")
    )
    with pytest.raises(AuthError):
        decode_access_token(f"{none_hdr}.{reg['token'].split('.')[1]}.sig")


def test_require_auth_decorator_rbac() -> None:
    """Verify Flask require_auth decorator enforces JWT and RBAC roles."""
    app = create_app({"DB_PATH": ":memory:", "SECRET_KEY": "test-secret"})

    @app.route("/api/test/me")
    @require_auth()
    def me_route():
        return jsonify(g.current_user), 200

    @app.route("/api/test/admin-only")
    @require_auth(roles=("admin",))
    def admin_route():
        return jsonify({"ok": True, "user": g.current_user}), 200

    customer_token = create_access_token(
        {"id": 2, "username": "alice", "role": "customer"},
        secret_key="test-secret",
    )
    admin_token = create_access_token(
        {"id": 1, "username": "admin", "role": "admin"},
        secret_key="test-secret",
    )

    client = app.test_client()
    assert client.get("/api/test/me").status_code == 401
    assert (
        client.get(
            "/api/test/me", headers={"Authorization": "Bearer invalid.tok.en"}
        ).status_code
        == 401
    )

    res_me = client.get(
        "/api/test/me", headers={"Authorization": f"Bearer {customer_token}"}
    )
    assert res_me.status_code == 200
    assert res_me.get_json()["username"] == "alice"

    res_forbidden = client.get(
        "/api/test/admin-only", headers={"Authorization": f"Bearer {customer_token}"}
    )
    assert res_forbidden.status_code == 403

    res_admin = client.get(
        "/api/test/admin-only", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res_admin.status_code == 200
    assert res_admin.get_json()["ok"] is True


def test_analytics_revenue_top_skus_and_low_stock(db_conn: sqlite3.Connection) -> None:
    """Verify revenue KPIs, order status breakdown, top SKUs, and low-stock alerts."""
    customer = UserDAO.get_by_username(db_conn, "customer")
    assert customer is not None
    p1 = ProductDAO.get_by_sku(db_conn, "MAT-DESK-08")
    p2 = ProductDAO.get_by_sku(db_conn, "MECH-KB-01")
    assert p1 is not None and p2 is not None

    # Order 1: paid with promo PULSE10
    CartService.add_or_update_item(db_conn, customer["id"], p1["id"], 2)
    order1 = OrderService.checkout(
        db_conn,
        customer["id"],
        shipping_address="100 Tech Way",
        idempotency_key="analytics-ord-1",
        promo_code="PULSE10",
    )

    # Order 2: paid then refunded
    CartService.add_or_update_item(db_conn, customer["id"], p2["id"], 1)
    order2 = OrderService.checkout(
        db_conn,
        customer["id"],
        shipping_address="100 Tech Way",
        idempotency_key="analytics-ord-2",
    )
    OrderService.transition_status(db_conn, order2["id"], "refunded")

    summary = AnalyticsService.get_dashboard_summary(db_conn, top_limit=3)
    rev = summary["revenue"]
    assert rev["active_orders"] == 1
    assert rev["net_revenue"] == pytest.approx(order1["total_amount"], abs=0.01)
    assert rev["refunded_amount"] == pytest.approx(order2["total_amount"], abs=0.01)
    assert rev["gross_revenue"] == pytest.approx(
        order1["total_amount"] + order2["total_amount"], abs=0.01
    )
    assert rev["average_order_value"] == pytest.approx(order1["total_amount"], abs=0.01)

    breakdown = summary["orders_by_status"]
    assert breakdown["paid"] == 1
    assert breakdown["refunded"] == 1
    assert breakdown["total_orders"] == 2

    top_skus = summary["top_skus"]
    assert len(top_skus) == 1
    assert top_skus[0]["sku"] == p1["sku"]
    assert top_skus[0]["units_sold"] == 2

    promos = {p["code"]: p for p in summary["promo_usage"]}
    assert promos["PULSE10"]["used_count"] == 1
    assert summary["low_stock_count"] >= 0
