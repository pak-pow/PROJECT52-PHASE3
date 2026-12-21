"""Plan and Subscription Data Access Objects for PulseFlow SaaS."""

import json
import sqlite3
from typing import Any, Dict, List, Optional


class PlanDAO:
    """Persistence operations for SaaS pricing plans."""

    @staticmethod
    def _format(row: sqlite3.Row) -> Dict[str, Any]:
        item = dict(row)
        try:
            item["features"] = json.loads(item.get("features_json") or "[]")
        except Exception:
            item["features"] = []
        return item

    @staticmethod
    def upsert(
        conn: sqlite3.Connection,
        slug: str,
        name: str,
        price_monthly: float,
        max_clients: int,
        max_invoices_per_month: int,
        features: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Create or update a subscription plan."""
        clean_slug = slug.strip().lower()
        features_json = json.dumps(features or [])
        conn.execute(
            """
            INSERT INTO plans (
                slug, name, price_monthly, max_clients,
                max_invoices_per_month, features_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                name = excluded.name,
                price_monthly = excluded.price_monthly,
                max_clients = excluded.max_clients,
                max_invoices_per_month = excluded.max_invoices_per_month,
                features_json = excluded.features_json
            """,
            (
                clean_slug,
                name.strip(),
                round(float(price_monthly), 2),
                int(max_clients),
                int(max_invoices_per_month),
                features_json,
            ),
        )
        conn.commit()
        plan = PlanDAO.get_by_slug(conn, clean_slug)
        if not plan:
            raise RuntimeError("Failed to retrieve plan.")
        return plan

    @staticmethod
    def get_by_slug(conn: sqlite3.Connection, slug: str) -> Optional[Dict[str, Any]]:
        """Fetch a plan by slug."""
        row = conn.execute(
            "SELECT * FROM plans WHERE slug = ?", (slug.strip().lower(),)
        ).fetchone()
        return PlanDAO._format(row) if row else None

    @staticmethod
    def get_by_id(conn: sqlite3.Connection, plan_id: int) -> Optional[Dict[str, Any]]:
        """Fetch a plan by ID."""
        row = conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
        return PlanDAO._format(row) if row else None

    @staticmethod
    def list_active(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        """List all active SaaS plans ordered by monthly price."""
        rows = conn.execute(
            "SELECT * FROM plans WHERE is_active = 1 ORDER BY price_monthly ASC"
        ).fetchall()
        return [PlanDAO._format(r) for r in rows]


class SubscriptionDAO:
    """Persistence operations for user subscriptions."""

    @staticmethod
    def upsert_for_user(
        conn: sqlite3.Connection,
        user_id: int,
        plan_id: int,
        status: str = "active",
    ) -> Dict[str, Any]:
        """Assign or update a user's active subscription plan."""
        conn.execute(
            """
            INSERT INTO subscriptions (user_id, plan_id, status, canceled_at)
            VALUES (?, ?, ?, NULL)
            ON CONFLICT(user_id) DO UPDATE SET
                plan_id = excluded.plan_id,
                status = excluded.status,
                canceled_at = CASE WHEN excluded.status = 'canceled'
                    THEN CURRENT_TIMESTAMP ELSE NULL END,
                current_period_start = CURRENT_TIMESTAMP,
                current_period_end = datetime('now', '+30 days'),
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, plan_id, status),
        )
        conn.commit()
        sub = SubscriptionDAO.get_for_user(conn, user_id)
        if not sub:
            raise RuntimeError("Failed to retrieve subscription.")
        return sub

    @staticmethod
    def get_for_user(
        conn: sqlite3.Connection, user_id: int
    ) -> Optional[Dict[str, Any]]:
        """Fetch a user's subscription joined with plan metadata."""
        row = conn.execute(
            """
            SELECT s.*, p.slug AS plan_slug, p.name AS plan_name,
                   p.price_monthly, p.max_clients, p.max_invoices_per_month
            FROM subscriptions s
            JOIN plans p ON p.id = s.plan_id
            WHERE s.user_id = ?
            """,
            (user_id,),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def update_status(
        conn: sqlite3.Connection, user_id: int, status: str
    ) -> Optional[Dict[str, Any]]:
        """Update subscription status (active, canceled, past_due)."""
        conn.execute(
            """
            UPDATE subscriptions
            SET status = ?,
                canceled_at = CASE WHEN ? = 'canceled'
                    THEN CURRENT_TIMESTAMP ELSE canceled_at END,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (status, status, user_id),
        )
        conn.commit()
        return SubscriptionDAO.get_for_user(conn, user_id)
