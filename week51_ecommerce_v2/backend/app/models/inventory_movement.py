"""InventoryMovement audit ledger Data Access Object."""

import sqlite3
from typing import Any, Dict, List, Optional


class InventoryMovementDAO:
    """Persistence operations for immutable stock movement audit logs."""

    @staticmethod
    def record(
        conn: sqlite3.Connection,
        product_id: int,
        movement_type: str,
        quantity_delta: int,
        reference_id: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Append an inventory movement audit row."""
        cursor = conn.execute(
            """
            INSERT INTO inventory_movements (
                product_id, movement_type, quantity_delta, reference_id, note
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (product_id, movement_type, int(quantity_delta), reference_id, note),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM inventory_movements WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        if not row:
            raise RuntimeError("Failed to retrieve inventory movement.")
        return dict(row)

    @staticmethod
    def list_for_product(
        conn: sqlite3.Connection, product_id: int, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """List recent movements for a product newest first."""
        rows = conn.execute(
            """
            SELECT * FROM inventory_movements
            WHERE product_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (product_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]
