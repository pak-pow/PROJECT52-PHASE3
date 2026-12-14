"""PromoCode Data Access Object for PulseCart v2."""

import sqlite3
from typing import Any, Dict, Optional


class PromoCodeDAO:
    """Persistence operations for promotional discount codes."""

    @staticmethod
    def upsert(
        conn: sqlite3.Connection,
        code: str,
        discount_type: str,
        discount_value: float,
        min_subtotal: float = 0.0,
        max_uses: int = 100,
    ) -> Dict[str, Any]:
        """Create or update a promo code."""
        norm_code = code.strip().upper()
        conn.execute(
            """
            INSERT INTO promo_codes (
                code, discount_type, discount_value, min_subtotal, max_uses
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET
                discount_type = excluded.discount_type,
                discount_value = excluded.discount_value,
                min_subtotal = excluded.min_subtotal,
                max_uses = excluded.max_uses
            """,
            (
                norm_code,
                discount_type,
                float(discount_value),
                float(min_subtotal),
                int(max_uses),
            ),
        )
        conn.commit()
        promo = PromoCodeDAO.get_by_code(conn, norm_code)
        if not promo:
            raise RuntimeError("Failed to retrieve promo code.")
        return promo

    @staticmethod
    def get_by_code(conn: sqlite3.Connection, code: str) -> Optional[Dict[str, Any]]:
        """Fetch a promo code by normalized uppercase code."""
        row = conn.execute(
            "SELECT * FROM promo_codes WHERE code = ?", (code.strip().upper(),)
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def increment_use(conn: sqlite3.Connection, code: str) -> None:
        """Increment used_count after a successful checkout."""
        conn.execute(
            "UPDATE promo_codes SET used_count = used_count + 1 WHERE code = ?",
            (code.strip().upper(),),
        )
        conn.commit()
