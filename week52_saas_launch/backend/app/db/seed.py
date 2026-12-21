"""Idempotent seed data generator for PulseFlow SaaS."""

import sqlite3

from app.models.client import ClientDAO
from app.models.invoice import InvoiceDAO
from app.models.plan import PlanDAO, SubscriptionDAO
from app.models.user import UserDAO


def seed_database(conn: sqlite3.Connection) -> None:
    """Populate default SaaS plans, demo users, sample clients, and starter invoice."""
    free_plan = PlanDAO.upsert(
        conn,
        slug="free",
        name="Starter Free",
        price_monthly=0.0,
        max_clients=3,
        max_invoices_per_month=5,
        features=["Up to 3 clients", "5 invoices/month", "Email outbox receipts"],
    )
    pro_plan = PlanDAO.upsert(
        conn,
        slug="pro",
        name="Freelancer Pro",
        price_monthly=19.0,
        max_clients=25,
        max_invoices_per_month=100,
        features=["25 clients", "100 invoices/month", "Automated payment reminders"],
    )
    PlanDAO.upsert(
        conn,
        slug="team",
        name="Studio Team",
        price_monthly=49.0,
        max_clients=1000,
        max_invoices_per_month=10000,
        features=["Unlimited clients", "Unlimited invoices", "Priority webhook SLA"],
    )

    admin = UserDAO.get_by_username(conn, "admin")
    if not admin:
        admin = UserDAO.create(
            conn,
            username="admin",
            email="admin@pulseflow.io",
            password="AdminPassword123!",  # nosec B106
            role="admin",
        )
    if not SubscriptionDAO.get_for_user(conn, int(admin["id"])):
        SubscriptionDAO.upsert_for_user(conn, int(admin["id"]), int(pro_plan["id"]))

    member = UserDAO.get_by_username(conn, "member")
    if not member:
        member = UserDAO.create(
            conn,
            username="member",
            email="member@pulseflow.io",
            password="MemberPassword123!",  # nosec B106
            role="member",
        )
    if not SubscriptionDAO.get_for_user(conn, int(member["id"])):
        SubscriptionDAO.upsert_for_user(conn, int(member["id"]), int(free_plan["id"]))

    member_id = int(member["id"])
    if not ClientDAO.list_for_user(conn, member_id):
        c1 = ClientDAO.create(
            conn,
            user_id=member_id,
            name="Acme Robotics",
            email="billing@acmerobotics.example",
            company="Acme Robotics Inc.",
            notes="Retainer design and API consulting",
        )
        ClientDAO.create(
            conn,
            user_id=member_id,
            name="Northwind Studio",
            email="ap@northwind.example",
            company="Northwind Digital",
            notes="Frontend architecture sprint",
        )
        if not InvoiceDAO.list_for_user(conn, member_id):
            InvoiceDAO.create(
                conn,
                user_id=member_id,
                client_id=int(c1["id"]),
                invoice_number="INV-1001",
                subtotal=1200.00,
                discount_amount=0.0,
                tax_amount=96.00,
                total_amount=1296.00,
                due_date="2026-12-31",
                status="sent",
                items=[
                    {
                        "description": "API Architecture & Database Audit",
                        "quantity": 8,
                        "unit_price": 150.0,
                    }
                ],
            )
