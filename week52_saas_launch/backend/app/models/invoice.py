"""Invoice and InvoiceItem Data Access Object for PulseFlow SaaS."""

import sqlite3
from typing import Any, Dict, List, Optional


class InvoiceDAO:
    """Persistence operations for freelancer invoices and line items."""

    @staticmethod
    def create(
        conn: sqlite3.Connection,
        user_id: int,
        client_id: int,
        invoice_number: str,
        subtotal: float,
        discount_amount: float,
        tax_amount: float,
        total_amount: float,
        items: List[Dict[str, Any]],
        due_date: str = "",
        status: str = "draft",
    ) -> Dict[str, Any]:
        """Insert an invoice and its line items."""
        cursor = conn.execute(
            """
            INSERT INTO invoices (
                user_id, client_id, invoice_number, status,
                subtotal, discount_amount, tax_amount, total_amount, due_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                client_id,
                invoice_number.strip().upper(),
                status,
                round(float(subtotal), 2),
                round(float(discount_amount), 2),
                round(float(tax_amount), 2),
                round(float(total_amount), 2),
                due_date.strip(),
            ),
        )
        invoice_id = cursor.lastrowid
        for item in items:
            qty = int(item["quantity"])
            unit = round(float(item["unit_price"]), 2)
            line_total = round(qty * unit, 2)
            conn.execute(
                """
                INSERT INTO invoice_items (
                    invoice_id, description, quantity, unit_price, line_total
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (invoice_id, str(item["description"]).strip(), qty, unit, line_total),
            )
        conn.commit()
        invoice = InvoiceDAO.get_by_id(conn, invoice_id)
        if not invoice:
            raise RuntimeError("Failed to retrieve created invoice.")
        return invoice

    @staticmethod
    def get_by_id(
        conn: sqlite3.Connection, invoice_id: int
    ) -> Optional[Dict[str, Any]]:
        """Fetch an invoice with client info and line items."""
        row = conn.execute(
            """
            SELECT i.*, c.name AS client_name, c.email AS client_email,
                   c.company AS client_company
            FROM invoices i
            JOIN clients c ON c.id = i.client_id
            WHERE i.id = ?
            """,
            (invoice_id,),
        ).fetchone()
        if not row:
            return None
        invoice = dict(row)
        item_rows = conn.execute(
            "SELECT * FROM invoice_items WHERE invoice_id = ? ORDER BY id ASC",
            (invoice_id,),
        ).fetchall()
        invoice["items"] = [dict(r) for r in item_rows]
        return invoice

    @staticmethod
    def list_for_user(
        conn: sqlite3.Connection, user_id: int, status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List invoices belonging to a workspace user."""
        if status:
            rows = conn.execute(
                "SELECT id FROM invoices WHERE user_id = ? AND status = ? "
                "ORDER BY id DESC",
                (user_id, status),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id FROM invoices WHERE user_id = ? ORDER BY id DESC",
                (user_id,),
            ).fetchall()
        return [
            inv
            for r in rows
            if (inv := InvoiceDAO.get_by_id(conn, int(r["id"]))) is not None
        ]

    @staticmethod
    def count_this_month(conn: sqlite3.Connection, user_id: int) -> int:
        """Count invoices created by user in the current calendar month."""
        row = conn.execute(
            """
            SELECT COUNT(*) AS cnt FROM invoices
            WHERE user_id = ?
              AND strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')
            """,
            (user_id,),
        ).fetchone()
        return int(row["cnt"]) if row else 0

    @staticmethod
    def update_status(
        conn: sqlite3.Connection, invoice_id: int, new_status: str
    ) -> Optional[Dict[str, Any]]:
        """Update invoice status and relevant lifecycle timestamps."""
        conn.execute(
            """
            UPDATE invoices
            SET status = ?,
                sent_at = CASE WHEN ? = 'sent' AND sent_at IS NULL
                    THEN CURRENT_TIMESTAMP ELSE sent_at END,
                paid_at = CASE WHEN ? = 'paid' AND paid_at IS NULL
                    THEN CURRENT_TIMESTAMP ELSE paid_at END,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (new_status, new_status, new_status, invoice_id),
        )
        conn.commit()
        return InvoiceDAO.get_by_id(conn, invoice_id)
