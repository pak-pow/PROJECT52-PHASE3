"""Admin SaaS MRR, churn, invoice volume, and user activity analytics service."""

import sqlite3
from typing import Any, Dict, List

from app.services.email_service import EmailService

INVOICE_STATUSES = ("draft", "sent", "paid", "overdue", "void")


class AnalyticsService:
    """Aggregates SaaS subscription KPIs, billed volume, and user activity."""

    @staticmethod
    def get_saas_kpis(conn: sqlite3.Connection) -> Dict[str, Any]:
        """Compute MRR, ARR, active paid subscribers, and churn rate."""
        row = conn.execute("""
            SELECT
                COALESCE(SUM(CASE WHEN s.status = 'active'
                    THEN p.price_monthly ELSE 0 END), 0.0) AS mrr,
                COUNT(CASE WHEN s.status = 'active' AND p.price_monthly > 0
                    THEN 1 END) AS active_paid_subscribers,
                COUNT(CASE WHEN s.status = 'canceled'
                    THEN 1 END) AS canceled_subscribers,
                COUNT(*) AS total_subscriptions
            FROM subscriptions s
            JOIN plans p ON p.id = s.plan_id
            """).fetchone()
        user_row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()

        mrr = round(float(row["mrr"]), 2)
        arr = round(mrr * 12.0, 2)
        total_subs = int(row["total_subscriptions"])
        canceled = int(row["canceled_subscribers"])
        churn = round((canceled / total_subs) * 100.0, 2) if total_subs > 0 else 0.0

        return {
            "mrr": mrr,
            "arr": arr,
            "total_users": int(user_row["cnt"]) if user_row else 0,
            "active_paid_subscribers": int(row["active_paid_subscribers"]),
            "canceled_subscribers": canceled,
            "churn_rate_pct": churn,
        }

    @staticmethod
    def get_plan_distribution(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        """Return active subscriber counts grouped by SaaS plan."""
        rows = conn.execute("""
            SELECT
                p.slug,
                p.name,
                p.price_monthly,
                COUNT(CASE WHEN s.status = 'active' THEN 1 END) AS active_subscribers
            FROM plans p
            LEFT JOIN subscriptions s ON s.plan_id = p.id
            GROUP BY p.id, p.slug, p.name, p.price_monthly
            ORDER BY p.price_monthly ASC
            """).fetchall()
        return [
            {
                "slug": r["slug"],
                "name": r["name"],
                "price_monthly": float(r["price_monthly"]),
                "active_subscribers": int(r["active_subscribers"]),
            }
            for r in rows
        ]

    @staticmethod
    def get_invoice_volume(conn: sqlite3.Connection) -> Dict[str, Any]:
        """Aggregate invoice counts and billed/paid/outstanding dollar volume."""
        by_status: Dict[str, int] = {st: 0 for st in INVOICE_STATUSES}
        rows = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM invoices GROUP BY status"
        ).fetchall()
        total_invoices = 0
        for row in rows:
            by_status[row["status"]] = int(row["cnt"])
            total_invoices += int(row["cnt"])

        vol = conn.execute("""
            SELECT
                COALESCE(SUM(CASE WHEN status = 'paid'
                    THEN total_amount ELSE 0 END), 0.0) AS paid_volume,
                COALESCE(SUM(CASE WHEN status IN ('sent', 'overdue')
                    THEN total_amount ELSE 0 END), 0.0) AS outstanding_volume
            FROM invoices
            """).fetchone()

        return {
            "total_invoices": total_invoices,
            "paid_volume": round(float(vol["paid_volume"]), 2),
            "outstanding_volume": round(float(vol["outstanding_volume"]), 2),
            "by_status": by_status,
        }

    @staticmethod
    def get_user_activity(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        """Return per-user subscription plan, client count, and invoice count."""
        rows = conn.execute("""
            SELECT
                u.id,
                u.username,
                u.email,
                u.role,
                COALESCE(p.slug, 'none') AS plan_slug,
                COALESCE(s.status, 'none') AS subscription_status,
                (SELECT COUNT(*) FROM clients c WHERE c.user_id = u.id)
                    AS client_count,
                (SELECT COUNT(*) FROM invoices i WHERE i.user_id = u.id)
                    AS invoice_count
            FROM users u
            LEFT JOIN subscriptions s ON s.user_id = u.id
            LEFT JOIN plans p ON p.id = s.plan_id
            ORDER BY u.id ASC
            """).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def get_admin_dashboard(conn: sqlite3.Connection) -> Dict[str, Any]:
        """Assemble full admin analytics and recent email outbox payload."""
        return {
            "kpis": AnalyticsService.get_saas_kpis(conn),
            "plans": AnalyticsService.get_plan_distribution(conn),
            "invoice_volume": AnalyticsService.get_invoice_volume(conn),
            "users": AnalyticsService.get_user_activity(conn),
            "recent_emails": EmailService.list_outbox(conn, limit=25),
        }
