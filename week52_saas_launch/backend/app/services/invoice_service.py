"""Client directory and multi-line invoice FSM service for PulseFlow SaaS."""

import secrets
import sqlite3
from typing import Any, Dict, List, Optional, Set

from app.config.settings import Config
from app.models.client import ClientDAO
from app.models.invoice import InvoiceDAO
from app.services.billing_service import BillingService
from app.services.email_service import EmailService

INVOICE_TRANSITIONS: Dict[str, Set[str]] = {
    "draft": {"sent", "void"},
    "sent": {"paid", "overdue", "void"},
    "overdue": {"paid", "void"},
    "paid": set(),
    "void": set(),
}


class InvoiceService:
    """Manages client records, quota-checked invoices, pricing, and FSM."""

    @staticmethod
    def create_client(
        conn: sqlite3.Connection,
        user_id: int,
        name: str,
        email: str,
        company: str = "",
        notes: str = "",
    ) -> Dict[str, Any]:
        """Validate input, enforce plan client quota, and create a client."""
        clean_name = (name or "").strip()
        clean_email = (email or "").strip().lower()
        if len(clean_name) < 2:
            raise ValueError("Client name must be at least 2 characters.")
        if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
            raise ValueError("Valid client email is required.")

        BillingService.check_client_quota(conn, user_id)
        return ClientDAO.create(
            conn=conn,
            user_id=user_id,
            name=clean_name,
            email=clean_email,
            company=company,
            notes=notes,
        )

    @staticmethod
    def list_clients(conn: sqlite3.Connection, user_id: int) -> List[Dict[str, Any]]:
        """List clients owned by the workspace user."""
        return ClientDAO.list_for_user(conn, user_id)

    @staticmethod
    def create_invoice(
        conn: sqlite3.Connection,
        user_id: int,
        client_id: int,
        items: List[Dict[str, Any]],
        discount_amount: float = 0.0,
        tax_rate: Optional[float] = None,
        due_date: str = "",
    ) -> Dict[str, Any]:
        """Enforce monthly invoice quota, price line items, and create draft."""
        BillingService.check_invoice_quota(conn, user_id)

        client = ClientDAO.get_by_id(conn, client_id)
        if not client or int(client["user_id"]) != int(user_id):
            raise ValueError("Client not found in workspace.")

        if not items:
            raise ValueError("Invoice requires at least one line item.")

        subtotal = 0.0
        clean_items: List[Dict[str, Any]] = []
        for raw in items:
            desc = str(raw.get("description", "")).strip()
            qty = int(raw.get("quantity", 0))
            unit = round(float(raw.get("unit_price", -1)), 2)
            if not desc or qty <= 0 or unit < 0:
                raise ValueError(
                    "Each line item needs description, positive quantity, and "
                    "non-negative unit_price."
                )
            subtotal = round(subtotal + qty * unit, 2)
            clean_items.append(
                {"description": desc, "quantity": qty, "unit_price": unit}
            )

        discount = round(max(0.0, min(subtotal, float(discount_amount))), 2)
        taxable = round(max(0.0, subtotal - discount), 2)
        rate = Config.DEFAULT_TAX_RATE if tax_rate is None else float(tax_rate)
        tax = round(taxable * max(0.0, rate), 2)
        total = round(taxable + tax, 2)

        inv_number = f"INV-{secrets.token_hex(3).upper()}"
        return InvoiceDAO.create(
            conn=conn,
            user_id=user_id,
            client_id=client_id,
            invoice_number=inv_number,
            subtotal=subtotal,
            discount_amount=discount,
            tax_amount=tax,
            total_amount=total,
            items=clean_items,
            due_date=due_date,
            status="draft",
        )

    @staticmethod
    def list_invoices(
        conn: sqlite3.Connection, user_id: int, status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List invoices owned by the workspace user."""
        return InvoiceDAO.list_for_user(conn, user_id, status=status)

    @staticmethod
    def transition_invoice(
        conn: sqlite3.Connection,
        user_id: int,
        invoice_id: int,
        next_status: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        """Validate invoice FSM transition and dispatch transactional email."""
        invoice = InvoiceDAO.get_by_id(conn, invoice_id)
        if not invoice:
            raise ValueError("Invoice not found.")
        if not is_admin and int(invoice["user_id"]) != int(user_id):
            raise PermissionError("Cannot modify another user's invoice.")

        current_status = str(invoice["status"])
        allowed = INVOICE_TRANSITIONS.get(current_status, set())
        if next_status not in allowed:
            raise ValueError(
                f"Invalid invoice transition from '{current_status}' "
                f"to '{next_status}'."
            )

        updated = InvoiceDAO.update_status(conn, invoice_id, next_status)
        if not updated:
            raise RuntimeError("Failed to retrieve updated invoice.")

        if next_status == "sent":
            EmailService.send_templated_email(
                conn=conn,
                recipient_email=str(updated["client_email"]),
                template_name="invoice_sent",
                context={
                    "invoice_number": updated["invoice_number"],
                    "client_name": updated["client_name"],
                    "total_amount": updated["total_amount"],
                    "due_date": updated["due_date"] or "upon receipt",
                },
                user_id=int(updated["user_id"]),
            )
        elif next_status == "paid":
            EmailService.send_templated_email(
                conn=conn,
                recipient_email=str(updated["client_email"]),
                template_name="payment_receipt",
                context={
                    "invoice_number": updated["invoice_number"],
                    "client_name": updated["client_name"],
                    "total_amount": updated["total_amount"],
                },
                user_id=int(updated["user_id"]),
            )

        return updated
