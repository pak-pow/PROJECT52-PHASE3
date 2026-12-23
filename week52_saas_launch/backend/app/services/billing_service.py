"""Subscription billing, plan quota enforcement, and webhook engine."""

import hashlib
import hmac
import json
import sqlite3
from typing import Any, Dict, List, Optional

from app.config.settings import Config
from app.models.client import ClientDAO
from app.models.invoice import InvoiceDAO
from app.models.outbox import WebhookEventDAO
from app.models.plan import PlanDAO, SubscriptionDAO
from app.models.user import UserDAO
from app.services.email_service import EmailService


class BillingError(ValueError):
    """Base error for subscription billing and webhook operations."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


class QuotaExceededError(BillingError):
    """Raised when a user reaches their current plan's resource limit."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=403)


class BillingService:
    """Manages SaaS plan subscriptions, quotas, and signed Stripe-style webhooks."""

    @staticmethod
    def list_plans(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        """Return all active SaaS plans."""
        return PlanDAO.list_active(conn)

    @staticmethod
    def get_subscription(conn: sqlite3.Connection, user_id: int) -> Dict[str, Any]:
        """Return the user's current subscription and usage summary."""
        sub = SubscriptionDAO.get_for_user(conn, user_id)
        if not sub:
            free_plan = PlanDAO.get_by_slug(conn, "free")
            if not free_plan:
                raise BillingError("Default free plan is not configured.", 500)
            sub = SubscriptionDAO.upsert_for_user(
                conn, user_id, int(free_plan["id"]), status="active"
            )
        sub["clients_used"] = ClientDAO.count_for_user(conn, user_id)
        sub["invoices_this_month"] = InvoiceDAO.count_this_month(conn, user_id)
        return sub

    @staticmethod
    def subscribe_user(
        conn: sqlite3.Connection, user_id: int, plan_slug: str
    ) -> Dict[str, Any]:
        """Switch or upgrade a user's subscription to the specified plan slug."""
        plan = PlanDAO.get_by_slug(conn, plan_slug)
        if not plan or not plan["is_active"]:
            raise BillingError(f"Unknown or inactive plan '{plan_slug}'.", 404)

        sub = SubscriptionDAO.upsert_for_user(
            conn, user_id, int(plan["id"]), status="active"
        )
        user = UserDAO.get_by_id(conn, user_id)
        if user:
            EmailService.send_templated_email(
                conn=conn,
                recipient_email=str(user["email"]),
                template_name="subscription_updated",
                context={
                    "username": user["username"],
                    "plan_name": plan["name"],
                    "status": "active",
                },
                user_id=user_id,
            )
        sub["clients_used"] = ClientDAO.count_for_user(conn, user_id)
        sub["invoices_this_month"] = InvoiceDAO.count_this_month(conn, user_id)
        return sub

    @staticmethod
    def cancel_subscription(conn: sqlite3.Connection, user_id: int) -> Dict[str, Any]:
        """Cancel a user's active subscription."""
        existing = SubscriptionDAO.get_for_user(conn, user_id)
        if not existing:
            raise BillingError("Subscription not found.", 404)

        updated = SubscriptionDAO.update_status(conn, user_id, "canceled")
        if not updated:
            raise BillingError("Subscription not found.", 404)

        user = UserDAO.get_by_id(conn, user_id)
        if user:
            EmailService.send_templated_email(
                conn=conn,
                recipient_email=str(user["email"]),
                template_name="subscription_updated",
                context={
                    "username": user["username"],
                    "plan_name": updated["plan_name"],
                    "status": "canceled",
                },
                user_id=user_id,
            )
        updated["clients_used"] = ClientDAO.count_for_user(conn, user_id)
        updated["invoices_this_month"] = InvoiceDAO.count_this_month(conn, user_id)
        return updated

    @staticmethod
    def check_client_quota(conn: sqlite3.Connection, user_id: int) -> None:
        """Raise QuotaExceededError if user cannot add another client."""
        sub = BillingService.get_subscription(conn, user_id)
        if sub["status"] != "active":
            raise QuotaExceededError("Active subscription required to create clients.")
        if int(sub["clients_used"]) >= int(sub["max_clients"]):
            raise QuotaExceededError(
                f"Client limit reached ({sub['max_clients']}) on "
                f"{sub['plan_name']} plan. Upgrade to add more clients."
            )

    @staticmethod
    def check_invoice_quota(conn: sqlite3.Connection, user_id: int) -> None:
        """Raise QuotaExceededError if user reached monthly invoice limit."""
        sub = BillingService.get_subscription(conn, user_id)
        if sub["status"] != "active":
            raise QuotaExceededError("Active subscription required to create invoices.")
        if int(sub["invoices_this_month"]) >= int(sub["max_invoices_per_month"]):
            raise QuotaExceededError(
                f"Monthly invoice limit reached ({sub['max_invoices_per_month']}) "
                f"on {sub['plan_name']} plan. Upgrade to continue."
            )

    @staticmethod
    def sign_webhook_payload(payload_bytes: bytes, secret: Optional[str] = None) -> str:
        """Compute HMAC-SHA256 hex signature for a webhook payload."""
        key = (secret or Config.WEBHOOK_SECRET).encode("utf-8")
        digest = hmac.new(key, payload_bytes, hashlib.sha256).hexdigest()
        return f"sha256={digest}"

    @staticmethod
    def verify_webhook_signature(
        payload_bytes: bytes,
        signature_header: str,
        secret: Optional[str] = None,
    ) -> bool:
        """Verify X-Webhook-Signature header using constant-time comparison."""
        if not signature_header or not signature_header.startswith("sha256="):
            return False
        expected = BillingService.sign_webhook_payload(payload_bytes, secret=secret)
        return hmac.compare_digest(signature_header.strip(), expected)

    @staticmethod
    def process_webhook(
        conn: sqlite3.Connection,
        payload_bytes: bytes,
        signature_header: str,
        secret: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Verify signature, deduplicate event_id, and apply subscription updates."""
        if not BillingService.verify_webhook_signature(
            payload_bytes, signature_header, secret=secret
        ):
            raise BillingError("Invalid webhook signature.", 401)

        try:
            event = json.loads(payload_bytes.decode("utf-8"))
        except Exception as exc:
            raise BillingError("Malformed webhook JSON payload.", 400) from exc

        event_id = str(event.get("event_id", "")).strip()
        event_type = str(event.get("event_type", "")).strip()
        data = event.get("data") or {}
        if not event_id or not event_type:
            raise BillingError("event_id and event_type are required.", 400)

        if WebhookEventDAO.is_processed(conn, event_id):
            return {"status": "duplicate", "event_id": event_id}

        if event_type == "invoice.payment_succeeded":
            user_id = int(data["user_id"])
            plan_slug = str(data.get("plan_slug", "pro"))
            BillingService.subscribe_user(conn, user_id, plan_slug)
        elif event_type == "customer.subscription.deleted":
            user_id = int(data["user_id"])
            BillingService.cancel_subscription(conn, user_id)
        else:
            raise BillingError(f"Unsupported webhook event '{event_type}'.", 400)

        WebhookEventDAO.record(
            conn=conn,
            event_id=event_id,
            event_type=event_type,
            payload_json=payload_bytes.decode("utf-8"),
        )
        return {"status": "processed", "event_id": event_id, "event_type": event_type}
