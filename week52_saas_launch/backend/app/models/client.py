"""Client Data Access Object for PulseFlow SaaS."""

import sqlite3
from typing import Any, Dict, List, Optional


class ClientDAO:
    """Persistence operations for freelancer clients."""

    @staticmethod
    def create(
        conn: sqlite3.Connection,
        user_id: int,
        name: str,
        email: str,
        company: str = "",
        notes: str = "",
    ) -> Dict[str, Any]:
        """Insert a new client for a workspace user."""
        cursor = conn.execute(
            """
            INSERT INTO clients (user_id, name, email, company, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                user_id,
                name.strip(),
                email.strip().lower(),
                company.strip(),
                notes.strip(),
            ),
        )
        conn.commit()
        client = ClientDAO.get_by_id(conn, cursor.lastrowid)
        if not client:
            raise RuntimeError("Failed to retrieve created client.")
        return client

    @staticmethod
    def get_by_id(conn: sqlite3.Connection, client_id: int) -> Optional[Dict[str, Any]]:
        """Fetch a client record by ID."""
        row = conn.execute(
            "SELECT * FROM clients WHERE id = ?", (client_id,)
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def list_for_user(conn: sqlite3.Connection, user_id: int) -> List[Dict[str, Any]]:
        """List all clients belonging to a workspace user."""
        rows = conn.execute(
            "SELECT * FROM clients WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def count_for_user(conn: sqlite3.Connection, user_id: int) -> int:
        """Count clients belonging to a workspace user."""
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM clients WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return int(row["cnt"]) if row else 0
