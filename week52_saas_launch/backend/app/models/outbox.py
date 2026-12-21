"""Email Outbox and Webhook Event Data Access Objects for PulseFlow SaaS."""

import sqlite3
from typing import Any, Dict, List, Optional


class EmailOutboxDAO:
    """Persistence operations for rendered transactional emails."""

    @staticmethod
    def enqueue(
        conn: sqlite3.Connection,
        recipient_email: str,
        template_name: str,
        subject: str,
        body_text: str,
        user_id: Optional[int] = None,
        status: str = "sent",
    ) -> Dict[str, Any]:
        """Record a transactional email in the outbox."""
        cursor = conn.execute(
            """
            INSERT INTO email_outbox (
                user_id, recipient_email, template_name, subject, body_text, status
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                recipient_email.strip().lower(),
                template_name.strip(),
                subject.strip(),
                body_text.strip(),
                status,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM email_outbox WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        if not row:
            raise RuntimeError("Failed to retrieve email outbox record.")
        return dict(row)

    @staticmethod
    def list_recent(conn: sqlite3.Connection, limit: int = 50) -> List[Dict[str, Any]]:
        """List recent outbox entries ordered newest first."""
        rows = conn.execute(
            "SELECT * FROM email_outbox ORDER BY id DESC LIMIT ?",
            (max(1, int(limit)),),
        ).fetchall()
        return [dict(r) for r in rows]


class WebhookEventDAO:
    """Persistence operations for deduplicated Stripe-style webhook events."""

    @staticmethod
    def is_processed(conn: sqlite3.Connection, event_id: str) -> bool:
        """Return True if event_id has already been processed."""
        row = conn.execute(
            "SELECT 1 FROM webhook_events WHERE event_id = ?", (event_id,)
        ).fetchone()
        return row is not None

    @staticmethod
    def record(
        conn: sqlite3.Connection,
        event_id: str,
        event_type: str,
        payload_json: str,
    ) -> Dict[str, Any]:
        """Persist a processed webhook event."""
        cursor = conn.execute(
            """
            INSERT INTO webhook_events (event_id, event_type, payload_json)
            VALUES (?, ?, ?)
            """,
            (event_id.strip(), event_type.strip(), payload_json),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM webhook_events WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        if not row:
            raise RuntimeError("Failed to retrieve webhook event.")
        return dict(row)
