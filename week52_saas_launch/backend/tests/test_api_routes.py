"""Integration tests for PulseFlow REST API gateway and monitoring."""

import json
from pathlib import Path

from app import create_app
from app.services.billing_service import BillingService


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_auth_billing_webhook_and_monitoring_routes(tmp_path: Path) -> None:
    """Verify auth, subscription billing, signed webhook, and metrics routes."""
    app = create_app(
        {
            "DB_PATH": tmp_path / "saas_billing.db",
            "SECRET_KEY": "api-secret",
            "WEBHOOK_SECRET": "whsec-api",
        }
    )
    client = app.test_client()

    # Register & check profile
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "founder1",
            "email": "founder1@example.com",
            "password": "Password123!",
        },
    )
    assert reg.status_code == 201
    assert "X-Request-Id" in reg.headers
    assert "X-Response-Time-Ms" in reg.headers
    token = reg.get_json()["token"]
    uid = reg.get_json()["user"]["id"]

    me_res = client.get("/api/auth/me", headers=_auth(token))
    assert me_res.status_code == 200
    assert me_res.get_json()["user"]["username"] == "founder1"

    # Plans & initial free subscription
    plans = client.get("/api/billing/plans")
    assert plans.status_code == 200
    assert len(plans.get_json()["plans"]) == 3

    sub = client.get("/api/billing/subscription", headers=_auth(token))
    assert sub.status_code == 200
    assert sub.get_json()["subscription"]["plan_slug"] == "free"

    # Subscribe to pro
    upg = client.post(
        "/api/billing/subscribe",
        headers=_auth(token),
        json={"plan_slug": "pro"},
    )
    assert upg.status_code == 200
    assert upg.get_json()["subscription"]["plan_slug"] == "pro"

    # Signed webhook upgrades user to team
    payload = json.dumps(
        {
            "event_id": "evt_api_team_1",
            "event_type": "invoice.payment_succeeded",
            "data": {"user_id": uid, "plan_slug": "team"},
        }
    ).encode("utf-8")
    sig = BillingService.sign_webhook_payload(payload, secret="whsec-api")

    bad_wh = client.post(
        "/api/billing/webhook",
        data=payload,
        headers={"X-Webhook-Signature": "sha256=bad"},
    )
    assert bad_wh.status_code == 401

    good_wh = client.post(
        "/api/billing/webhook",
        data=payload,
        headers={"X-Webhook-Signature": sig},
    )
    assert good_wh.status_code == 200
    assert good_wh.get_json()["status"] == "processed"

    # Cancel subscription
    can = client.post("/api/billing/cancel", headers=_auth(token))
    assert can.status_code == 200
    assert can.get_json()["subscription"]["status"] == "canceled"

    # Observability metrics
    metrics = client.get("/api/metrics")
    assert metrics.status_code == 200
    assert metrics.get_json()["total_requests"] >= 7


def test_clients_invoices_and_admin_routes(tmp_path: Path) -> None:
    """Verify client/invoice endpoints, FSM transitions, and admin dashboard."""
    app = create_app(
        {
            "DB_PATH": tmp_path / "saas_invoices.db",
            "SECRET_KEY": "api-secret",
        }
    )
    client = app.test_client()

    member_token = client.post(
        "/api/auth/login",
        json={"identifier": "member", "password": "MemberPassword123!"},
    ).get_json()["token"]
    admin_token = client.post(
        "/api/auth/login",
        json={"identifier": "admin", "password": "AdminPassword123!"},
    ).get_json()["token"]

    # Seeded member already has 2 clients on Free (limit 3)
    c3 = client.post(
        "/api/clients",
        headers=_auth(member_token),
        json={
            "name": "Beacon Health",
            "email": "ap@beacon.example",
            "company": "Beacon",
        },
    )
    assert c3.status_code == 201
    cid = c3.get_json()["client"]["id"]

    # 4th client hits Free quota -> 403
    c4 = client.post(
        "/api/clients",
        headers=_auth(member_token),
        json={"name": "Over Quota", "email": "oq@example.com"},
    )
    assert c4.status_code == 403

    # Create draft invoice, send, pay
    inv = client.post(
        "/api/invoices",
        headers=_auth(member_token),
        json={
            "client_id": cid,
            "due_date": "2026-12-31",
            "items": [
                {"description": "SaaS Sprint", "quantity": 5, "unit_price": 100.0}
            ],
        },
    )
    assert inv.status_code == 201
    iid = inv.get_json()["invoice"]["id"]

    sent = client.post(f"/api/invoices/{iid}/send", headers=_auth(member_token))
    assert sent.status_code == 200
    assert sent.get_json()["invoice"]["status"] == "sent"

    paid = client.post(f"/api/invoices/{iid}/pay", headers=_auth(member_token))
    assert paid.status_code == 200
    assert paid.get_json()["invoice"]["status"] == "paid"

    # Voiding a paid invoice fails -> 400
    bad_void = client.post(f"/api/invoices/{iid}/void", headers=_auth(member_token))
    assert bad_void.status_code == 400

    # Admin routes blocked for member -> 403
    assert (
        client.get("/api/admin/analytics", headers=_auth(member_token)).status_code
        == 403
    )

    # Admin routes succeed for admin
    analytics = client.get("/api/admin/analytics", headers=_auth(admin_token))
    assert analytics.status_code == 200
    assert analytics.get_json()["invoice_volume"]["by_status"]["paid"] == 1

    outbox = client.get("/api/admin/outbox?limit=10", headers=_auth(admin_token))
    assert outbox.status_code == 200
    assert len(outbox.get_json()["emails"]) >= 2

    users = client.get("/api/admin/users", headers=_auth(admin_token))
    assert users.status_code == 200
    assert len(users.get_json()["users"]) == 2
