"""Unit tests for BillingService, plan quotas, and signed webhook processing."""

import json
import sqlite3

import pytest

from app.models import ClientDAO, InvoiceDAO, UserDAO
from app.services import (
    BillingError,
    BillingService,
    EmailService,
    QuotaExceededError,
)


def test_subscription_upgrade_cancel_and_quotas(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify plan listing, upgrade, quota enforcement, and cancellation."""
    plans = BillingService.list_plans(db_conn)
    assert [p["slug"] for p in plans] == ["free", "pro", "team"]

    member = UserDAO.get_by_username(db_conn, "member")
    assert member is not None
    uid = int(member["id"])

    # Seeded member starts on free (max 3 clients, already has 2)
    sub = BillingService.get_subscription(db_conn, uid)
    assert sub["plan_slug"] == "free"
    assert sub["clients_used"] == 2
    assert sub["invoices_this_month"] == 1

    # Add 3rd client -> quota check passes; 4th client -> QuotaExceededError
    BillingService.check_client_quota(db_conn, uid)
    c3 = ClientDAO.create(db_conn, uid, "Third Client", "c3@example.com")
    with pytest.raises(QuotaExceededError):
        BillingService.check_client_quota(db_conn, uid)

    # Exhaust monthly invoice quota on free (max 5, already has 1)
    for i in range(2, 6):
        BillingService.check_invoice_quota(db_conn, uid)
        InvoiceDAO.create(
            db_conn,
            user_id=uid,
            client_id=int(c3["id"]),
            invoice_number=f"INV-QUOTA-{i}",
            subtotal=100.0,
            discount_amount=0.0,
            tax_amount=8.0,
            total_amount=108.0,
            items=[{"description": "Sprint", "quantity": 1, "unit_price": 100.0}],
        )
    with pytest.raises(QuotaExceededError):
        BillingService.check_invoice_quota(db_conn, uid)

    # Upgrade to Pro -> quotas expand and email notification queued
    pro_sub = BillingService.subscribe_user(db_conn, uid, "pro")
    assert pro_sub["plan_slug"] == "pro"
    assert pro_sub["status"] == "active"
    BillingService.check_client_quota(db_conn, uid)
    BillingService.check_invoice_quota(db_conn, uid)

    outbox = EmailService.list_outbox(db_conn)
    assert any(e["template_name"] == "subscription_updated" for e in outbox)

    # Cancel subscription -> quota blocked
    canceled = BillingService.cancel_subscription(db_conn, uid)
    assert canceled["status"] == "canceled"
    with pytest.raises(QuotaExceededError):
        BillingService.check_client_quota(db_conn, uid)
    with pytest.raises(QuotaExceededError):
        BillingService.check_invoice_quota(db_conn, uid)

    # Unknown plan -> 404
    with pytest.raises(BillingError) as bad_plan:
        BillingService.subscribe_user(db_conn, uid, "enterprise-x")
    assert bad_plan.value.status_code == 404


def test_webhook_signature_and_idempotency(db_conn: sqlite3.Connection) -> None:
    """Verify HMAC-SHA256 webhook verification, event processing, and dedup."""
    member = UserDAO.get_by_username(db_conn, "member")
    assert member is not None
    uid = int(member["id"])

    payload = json.dumps(
        {
            "event_id": "evt_upgrade_101",
            "event_type": "invoice.payment_succeeded",
            "data": {"user_id": uid, "plan_slug": "team"},
        }
    ).encode("utf-8")
    sig = BillingService.sign_webhook_payload(payload, secret="whsec_test")

    # Invalid signature rejected with 401
    with pytest.raises(BillingError) as bad_sig:
        BillingService.process_webhook(
            db_conn, payload, "sha256=invalid", secret="whsec_test"
        )
    assert bad_sig.value.status_code == 401

    # Valid signature processes and upgrades user to team
    res1 = BillingService.process_webhook(db_conn, payload, sig, secret="whsec_test")
    assert res1["status"] == "processed"
    assert BillingService.get_subscription(db_conn, uid)["plan_slug"] == "team"

    # Duplicate event_id is safely deduplicated
    res2 = BillingService.process_webhook(db_conn, payload, sig, secret="whsec_test")
    assert res2["status"] == "duplicate"

    # Cancellation webhook
    cancel_payload = json.dumps(
        {
            "event_id": "evt_cancel_102",
            "event_type": "customer.subscription.deleted",
            "data": {"user_id": uid},
        }
    ).encode("utf-8")
    cancel_sig = BillingService.sign_webhook_payload(
        cancel_payload, secret="whsec_test"
    )
    res3 = BillingService.process_webhook(
        db_conn, cancel_payload, cancel_sig, secret="whsec_test"
    )
    assert res3["status"] == "processed"
    assert BillingService.get_subscription(db_conn, uid)["status"] == "canceled"

    # Unsupported event -> 400
    bad_evt = json.dumps(
        {"event_id": "evt_unknown_103", "event_type": "unknown.event", "data": {}}
    ).encode("utf-8")
    bad_evt_sig = BillingService.sign_webhook_payload(bad_evt, secret="whsec_test")
    with pytest.raises(BillingError):
        BillingService.process_webhook(
            db_conn, bad_evt, bad_evt_sig, secret="whsec_test"
        )
