"""Unit tests for InvoiceService FSM and AnalyticsService KPIs."""

import sqlite3

import pytest

from app.models import UserDAO
from app.services import (
    AnalyticsService,
    AuthService,
    BillingService,
    EmailService,
    InvoiceService,
    QuotaExceededError,
)


def test_client_and_invoice_fsm_lifecycle(db_conn: sqlite3.Connection) -> None:
    """Verify client creation, invoice pricing, FSM transitions, and emails."""
    reg = AuthService.register_user(
        db_conn,
        username="studio1",
        email="studio1@example.com",
        password="StrongPassword123!",
    )
    uid = int(reg["user"]["id"])

    client = InvoiceService.create_client(
        db_conn,
        user_id=uid,
        name="Vertex Labs",
        email="accounts@vertex.example",
        company="Vertex Inc.",
    )
    assert len(InvoiceService.list_clients(db_conn, uid)) == 1

    # Multi-line invoice with $50 discount and 8% tax
    # Subtotal = (2 * 200) + (1 * 150) = 550; taxable = 500; tax = 40; total = 540
    inv = InvoiceService.create_invoice(
        db_conn,
        user_id=uid,
        client_id=int(client["id"]),
        items=[
            {"description": "Backend Architecture", "quantity": 2, "unit_price": 200.0},
            {"description": "Deployment Audit", "quantity": 1, "unit_price": 150.0},
        ],
        discount_amount=50.0,
        due_date="2026-12-31",
    )
    assert inv["status"] == "draft"
    assert inv["subtotal"] == 550.0
    assert inv["discount_amount"] == 50.0
    assert inv["tax_amount"] == 40.0
    assert inv["total_amount"] == 540.0

    # draft -> sent (triggers invoice_sent email)
    sent = InvoiceService.transition_invoice(db_conn, uid, int(inv["id"]), "sent")
    assert sent["status"] == "sent"
    assert sent["sent_at"] is not None

    # Invalid transition sent -> draft raises ValueError
    with pytest.raises(ValueError):
        InvoiceService.transition_invoice(db_conn, uid, int(inv["id"]), "draft")

    # sent -> paid (triggers payment_receipt email)
    paid = InvoiceService.transition_invoice(db_conn, uid, int(inv["id"]), "paid")
    assert paid["status"] == "paid"
    assert paid["paid_at"] is not None

    # Terminal state cannot transition further
    with pytest.raises(ValueError):
        InvoiceService.transition_invoice(db_conn, uid, int(inv["id"]), "void")

    # Other user cannot transition invoice
    other = UserDAO.get_by_username(db_conn, "member")
    assert other is not None
    with pytest.raises(PermissionError):
        InvoiceService.transition_invoice(
            db_conn, int(other["id"]), int(inv["id"]), "void"
        )

    outbox = EmailService.list_outbox(db_conn)
    templates = [e["template_name"] for e in outbox]
    assert "invoice_sent" in templates
    assert "payment_receipt" in templates


def test_invoice_quota_and_validation_errors(db_conn: sqlite3.Connection) -> None:
    """Verify validation guards and Free-plan client quota enforcement."""
    reg = AuthService.register_user(
        db_conn,
        username="solodev",
        email="solodev@example.com",
        password="StrongPassword123!",
    )
    uid = int(reg["user"]["id"])

    with pytest.raises(ValueError):
        InvoiceService.create_client(db_conn, uid, "X", "bad@example.com")
    with pytest.raises(ValueError):
        InvoiceService.create_client(db_conn, uid, "Valid Name", "bad-email")

    c1 = InvoiceService.create_client(db_conn, uid, "Client One", "c1@example.com")
    InvoiceService.create_client(db_conn, uid, "Client Two", "c2@example.com")
    InvoiceService.create_client(db_conn, uid, "Client Three", "c3@example.com")

    with pytest.raises(QuotaExceededError):
        InvoiceService.create_client(db_conn, uid, "Client Four", "c4@example.com")

    with pytest.raises(ValueError):
        InvoiceService.create_invoice(db_conn, uid, int(c1["id"]), items=[])
    with pytest.raises(ValueError):
        InvoiceService.create_invoice(
            db_conn,
            uid,
            int(c1["id"]),
            items=[{"description": "", "quantity": 0, "unit_price": -5}],
        )


def test_analytics_mrr_churn_and_invoice_volume(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify MRR/ARR, churn calculation, plan distribution, and invoice volume."""
    reg = AuthService.register_user(
        db_conn,
        username="agency1",
        email="agency1@example.com",
        password="StrongPassword123!",
    )
    uid = int(reg["user"]["id"])
    BillingService.subscribe_user(db_conn, uid, "team")

    client = InvoiceService.create_client(
        db_conn, uid, "Enterprise Co", "ap@enterprise.example"
    )
    inv = InvoiceService.create_invoice(
        db_conn,
        uid,
        int(client["id"]),
        items=[{"description": "Platform Retainer", "quantity": 1, "unit_price": 1000}],
    )
    InvoiceService.transition_invoice(db_conn, uid, int(inv["id"]), "sent")
    InvoiceService.transition_invoice(db_conn, uid, int(inv["id"]), "paid")

    # Seeded admin is on Pro ($19), agency1 is on Team ($49) -> MRR = $68
    dash = AnalyticsService.get_admin_dashboard(db_conn)
    kpis = dash["kpis"]
    assert kpis["mrr"] == pytest.approx(68.0, abs=0.01)
    assert kpis["arr"] == pytest.approx(816.0, abs=0.01)
    assert kpis["active_paid_subscribers"] == 2
    assert kpis["total_users"] == 3

    vol = dash["invoice_volume"]
    assert vol["paid_volume"] == pytest.approx(1080.0, abs=0.01)
    assert vol["outstanding_volume"] == pytest.approx(1296.0, abs=0.01)
    assert vol["by_status"]["paid"] == 1
    assert vol["by_status"]["sent"] == 1

    # Cancel agency1 -> churn rises and MRR drops to $19
    BillingService.cancel_subscription(db_conn, uid)
    after = AnalyticsService.get_saas_kpis(db_conn)
    assert after["mrr"] == pytest.approx(19.0, abs=0.01)
    assert after["canceled_subscribers"] == 1
    assert after["churn_rate_pct"] > 0
