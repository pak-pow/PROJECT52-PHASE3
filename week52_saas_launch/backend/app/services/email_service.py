"""Transactional email template rendering and outbox queue for PulseFlow SaaS."""

import sqlite3
from typing import Any, Callable, Dict, List, Optional

from app.models.outbox import EmailOutboxDAO

EmailSender = Callable[[str, str, str], None]


class EmailService:
    """Renders SaaS lifecycle emails and persists them to email_outbox."""

    TEMPLATES: Dict[str, tuple[str, str]] = {
        "welcome": (
            "Welcome to PulseFlow, {username}",
            "Hi {username}, your PulseFlow workspace is active on {plan_name}.",
        ),
        "subscription_updated": (
            "PulseFlow Subscription Updated: {plan_name}",
            "Hi {username}, your subscription is now {status} on the {plan_name} plan.",
        ),
        "invoice_sent": (
            "Invoice {invoice_number} from PulseFlow (${total_amount})",
            "Hello {client_name}, invoice {invoice_number} for ${total_amount} "
            "is due on {due_date}.",
        ),
        "payment_receipt": (
            "Payment Received for Invoice {invoice_number}",
            "Thank you {client_name}. Payment of ${total_amount} for invoice "
            "{invoice_number} has been recorded.",
        ),
    }

    @staticmethod
    def render_template(template_name: str, context: Dict[str, Any]) -> tuple[str, str]:
        """Render subject and plain-text body for a named transactional template."""
        if template_name not in EmailService.TEMPLATES:
            raise ValueError(f"Unknown email template '{template_name}'.")
        subject_tpl, body_tpl = EmailService.TEMPLATES[template_name]
        safe_ctx = {
            "username": context.get("username", "Member"),
            "plan_name": context.get("plan_name", "Starter Free"),
            "status": context.get("status", "active"),
            "invoice_number": context.get("invoice_number", "INV-0000"),
            "client_name": context.get("client_name", "Client"),
            "total_amount": f"{float(context.get('total_amount', 0.0)):.2f}",
            "due_date": context.get("due_date", "upon receipt"),
        }
        return subject_tpl.format(**safe_ctx), body_tpl.format(**safe_ctx)

    @staticmethod
    def send_templated_email(
        conn: sqlite3.Connection,
        recipient_email: str,
        template_name: str,
        context: Dict[str, Any],
        user_id: Optional[int] = None,
        transport: Optional[EmailSender] = None,
    ) -> Dict[str, Any]:
        """Render a transactional email, dispatch via optional transport, and log."""
        subject, body = EmailService.render_template(template_name, context)
        status = "sent"
        if transport is not None:
            try:
                transport(recipient_email, subject, body)
            except Exception:
                status = "failed"

        return EmailOutboxDAO.enqueue(
            conn=conn,
            recipient_email=recipient_email,
            template_name=template_name,
            subject=subject,
            body_text=body,
            user_id=user_id,
            status=status,
        )

    @staticmethod
    def list_outbox(conn: sqlite3.Connection, limit: int = 50) -> List[Dict[str, Any]]:
        """List recent transactional emails from the outbox."""
        return EmailOutboxDAO.list_recent(conn, limit=limit)
