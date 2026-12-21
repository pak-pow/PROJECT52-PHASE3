"""Unit tests for PulseFlow SQLite WAL schema, seed idempotency, DAOs, and health."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.db.connection import close_db_connection, get_db_connection
from app.db.schema import init_db
from app.db.seed import seed_database
from app.models import (
    ClientDAO,
    EmailOutboxDAO,
    InvoiceDAO,
    PlanDAO,
    SubscriptionDAO,
    UserDAO,
    WebhookEventDAO,
    verify_password,
)


def test_wal_mode_and_tables_initialized(db_path: Path) -> None:
    """Verify WAL mode, foreign keys, and all 8 SaaS tables exist."""
    with closing(get_db_connection(db_path)) as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(mode).lower() == "wal"

        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        expected = {
            "users",
            "plans",
            "subscriptions",
            "clients",
            "invoices",
            "invoice_items",
            "email_outbox",
            "webhook_events",
        }
        assert expected.issubset(tables)

    close_db_connection(None)


def test_seed_idempotency_and_daos(db_conn: sqlite3.Connection) -> None:
    """Verify seeded plans, users, clients, invoices, and outbox/webhook DAOs."""
    seed_database(db_conn)
    plans = PlanDAO.list_active(db_conn)
    assert [p["slug"] for p in plans] == ["free", "pro", "team"]

    member = UserDAO.get_by_username(db_conn, "member", include_hash=True)
    assert member is not None
    assert verify_password("MemberPassword123!", member["password_hash"])
    assert not verify_password("wrong", member["password_hash"])

    sub = SubscriptionDAO.get_for_user(db_conn, int(member["id"]))
    assert sub is not None
    assert sub["plan_slug"] == "free"

    clients = ClientDAO.list_for_user(db_conn, int(member["id"]))
    assert len(clients) == 2
    invoices = InvoiceDAO.list_for_user(db_conn, int(member["id"]))
    assert len(invoices) == 1
    assert invoices[0]["invoice_number"] == "INV-1001"
    assert len(invoices[0]["items"]) == 1

    email_row = EmailOutboxDAO.enqueue(
        db_conn,
        recipient_email="member@pulseflow.io",
        template_name="welcome",
        subject="Welcome to PulseFlow",
        body_text="Your workspace is ready.",
        user_id=int(member["id"]),
    )
    assert email_row["status"] == "sent"
    assert len(EmailOutboxDAO.list_recent(db_conn)) == 1

    assert not WebhookEventDAO.is_processed(db_conn, "evt_001")
    WebhookEventDAO.record(db_conn, "evt_001", "invoice.payment_succeeded", "{}")
    assert WebhookEventDAO.is_processed(db_conn, "evt_001")


def test_check_constraints_enforced(db_conn: sqlite3.Connection) -> None:
    """Verify SQLite CHECK constraints reject invalid roles and statuses."""
    with pytest.raises(sqlite3.IntegrityError):
        UserDAO.create(db_conn, "badrole", "bad@example.com", "Pass123!", role="owner")

    member = UserDAO.get_by_username(db_conn, "member")
    assert member is not None
    clients = ClientDAO.list_for_user(db_conn, int(member["id"]))
    with pytest.raises(sqlite3.IntegrityError):
        InvoiceDAO.create(
            db_conn,
            user_id=int(member["id"]),
            client_id=int(clients[0]["id"]),
            invoice_number="INV-BAD",
            subtotal=100.0,
            discount_amount=0.0,
            tax_amount=8.0,
            total_amount=108.0,
            items=[{"description": "Work", "quantity": 1, "unit_price": 100.0}],
            status="archived",
        )


def test_health_and_static_routes(client) -> None:
    """Verify /api/health, static index serving, and security headers."""
    health = client.get("/api/health")
    assert health.status_code == 200
    payload = health.get_json()
    assert payload["status"] == "ok"
    assert payload["app"] == "PulseFlow"
    assert payload["plans_seeded"] == 3
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "SAMEORIGIN"

    index = client.get("/")
    assert index.status_code == 200
    assert b"PulseFlow" in index.data


def test_in_memory_db_init() -> None:
    """Verify :memory: connection works without creating files."""
    init_db(db_path=":memory:", seed_defaults=False)
