"""End-to-end SaaS launch lifecycle tests for PulseFlow."""

import json
from pathlib import Path

from app import create_app
from app.services.billing_service import BillingService


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_full_saas_launch_lifecycle_e2e(tmp_path: Path) -> None:
    """Verify full SaaS journey: Register -> Quota -> Webhook -> Invoice -> Admin."""
    app = create_app(
        {
            "DB_PATH": tmp_path / "e2e_pulseflow.db",
            "SECRET_KEY": "e2e-jwt-secret",
            "WEBHOOK_SECRET": "e2e-wh-secret",
        }
    )
    client = app.test_client()

    # 1. Verify SPA shell & health
    assert client.get("/").status_code == 200
    assert client.get("/api/health").status_code == 200

    # 2. Register new freelancer -> starts on Free plan (3 client quota)
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "launchstudio",
            "email": "studio@pulseflow.example",
            "password": "LaunchPassword123!",
        },
    )
    assert reg.status_code == 201
    token = reg.get_json()["token"]
    uid = reg.get_json()["user"]["id"]

    # 3. Create 3 clients (allowed), 4th fails with 403 QuotaExceededError
    for idx in range(1, 4):
        res = client.post(
            "/api/clients",
            headers=_auth(token),
            json={
                "name": f"Client {idx}",
                "email": f"ap{idx}@client.example",
                "company": f"Co {idx}",
            },
        )
        assert res.status_code == 201

    blocked = client.post(
        "/api/clients",
        headers=_auth(token),
        json={"name": "Client 4", "email": "ap4@client.example"},
    )
    assert blocked.status_code == 403

    # 4. Upgrade to Pro via signed webhook
    wh_payload = json.dumps(
        {
            "event_id": "evt_e2e_pro_001",
            "event_type": "invoice.payment_succeeded",
            "data": {"user_id": uid, "plan_slug": "pro"},
        }
    ).encode("utf-8")
    wh_sig = BillingService.sign_webhook_payload(wh_payload, secret="e2e-wh-secret")
    wh_res = client.post(
        "/api/billing/webhook",
        data=wh_payload,
        headers={"X-Webhook-Signature": wh_sig},
    )
    assert wh_res.status_code == 200
    assert wh_res.get_json()["status"] == "processed"

    # 5. 4th client now succeeds on Pro plan
    c4 = client.post(
        "/api/clients",
        headers=_auth(token),
        json={"name": "Client 4", "email": "ap4@client.example"},
    )
    assert c4.status_code == 201
    c4_id = c4.get_json()["client"]["id"]

    # 6. Create draft invoice, send it, and mark it paid
    inv = client.post(
        "/api/invoices",
        headers=_auth(token),
        json={
            "client_id": c4_id,
            "due_date": "2026-12-31",
            "items": [
                {"description": "Full-Stack Launch", "quantity": 10, "unit_price": 150}
            ],
        },
    )
    assert inv.status_code == 201
    inv_id = inv.get_json()["invoice"]["id"]

    assert (
        client.post(f"/api/invoices/{inv_id}/send", headers=_auth(token)).status_code
        == 200
    )
    paid = client.post(f"/api/invoices/{inv_id}/pay", headers=_auth(token))
    assert paid.status_code == 200
    assert paid.get_json()["invoice"]["status"] == "paid"

    # 7. Admin inspects MRR analytics, email outbox, and runtime metrics
    admin_token = client.post(
        "/api/auth/login",
        json={"identifier": "admin", "password": "AdminPassword123!"},
    ).get_json()["token"]

    analytics = client.get(
        "/api/admin/analytics", headers=_auth(admin_token)
    ).get_json()
    # Seeded admin (Pro $19) + launchstudio (Pro $19) = $38 MRR
    assert analytics["kpis"]["mrr"] == 38.0
    assert analytics["kpis"]["active_paid_subscribers"] == 2
    assert analytics["invoice_volume"]["by_status"]["paid"] == 1

    templates = [e["template_name"] for e in analytics["recent_emails"]]
    assert "welcome" in templates
    assert "subscription_updated" in templates
    assert "invoice_sent" in templates
    assert "payment_receipt" in templates

    metrics = client.get("/api/metrics").get_json()
    assert metrics["total_requests"] >= 14
    assert metrics["status_5xx"] == 0
