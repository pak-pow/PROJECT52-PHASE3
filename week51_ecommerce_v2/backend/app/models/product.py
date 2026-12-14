"""Product Data Access Object with optimistic locking for PulseCart v2."""

import sqlite3
from typing import Any, Dict, List, Optional


class ProductDAO:
    """Persistence operations for catalog SKUs and inventory counters."""

    @staticmethod
    def _enrich(row: sqlite3.Row) -> Dict[str, Any]:
        item = dict(row)
        item["available_stock"] = max(
            0, int(item["stock"]) - int(item["reserved_stock"])
        )
        return item

    @staticmethod
    def create(
        conn: sqlite3.Connection,
        sku: str,
        name: str,
        category: str,
        price: float,
        stock: int,
        description: str = "",
        low_stock_threshold: int = 5,
    ) -> Dict[str, Any]:
        """Insert a new product SKU."""
        cursor = conn.execute(
            """
            INSERT INTO products (
                sku, name, description, category, price,
                stock, reserved_stock, low_stock_threshold
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                sku.strip().upper(),
                name.strip(),
                description.strip(),
                category.strip(),
                round(float(price), 2),
                int(stock),
                int(low_stock_threshold),
            ),
        )
        conn.commit()
        prod = ProductDAO.get_by_id(conn, cursor.lastrowid)
        if not prod:
            raise RuntimeError("Failed to retrieve created product.")
        return prod

    @staticmethod
    def get_by_id(
        conn: sqlite3.Connection, product_id: int
    ) -> Optional[Dict[str, Any]]:
        """Fetch a product by ID."""
        row = conn.execute(
            "SELECT * FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        return ProductDAO._enrich(row) if row else None

    @staticmethod
    def get_by_sku(conn: sqlite3.Connection, sku: str) -> Optional[Dict[str, Any]]:
        """Fetch a product by SKU."""
        row = conn.execute(
            "SELECT * FROM products WHERE sku = ?", (sku.strip().upper(),)
        ).fetchone()
        return ProductDAO._enrich(row) if row else None

    @staticmethod
    def list_products(
        conn: sqlite3.Connection,
        category: Optional[str] = None,
        search: Optional[str] = None,
        active_only: bool = True,
    ) -> List[Dict[str, Any]]:
        """List catalog products filtered by category and search keyword."""
        clauses: List[str] = []
        params: List[Any] = []
        if active_only:
            clauses.append("is_active = 1")
        if category:
            clauses.append("LOWER(category) = LOWER(?)")
            params.append(category.strip())
        if search:
            clauses.append("(LOWER(name) LIKE ? OR LOWER(sku) LIKE ?)")
            pattern = f"%{search.strip().lower()}%"
            params.extend([pattern, pattern])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM products {where_sql} ORDER BY id ASC",  # nosec B608
            tuple(params),
        ).fetchall()
        return [ProductDAO._enrich(r) for r in rows]

    @staticmethod
    def update(
        conn: sqlite3.Connection,
        product_id: int,
        name: Optional[str] = None,
        price: Optional[float] = None,
        category: Optional[str] = None,
        description: Optional[str] = None,
        low_stock_threshold: Optional[int] = None,
        is_active: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        """Update mutable product metadata."""
        existing = ProductDAO.get_by_id(conn, product_id)
        if not existing:
            return None
        conn.execute(
            """
            UPDATE products
            SET name = ?, price = ?, category = ?, description = ?,
                low_stock_threshold = ?, is_active = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                name.strip() if name is not None else existing["name"],
                round(float(price), 2) if price is not None else existing["price"],
                category.strip() if category is not None else existing["category"],
                (
                    description.strip()
                    if description is not None
                    else existing["description"]
                ),
                (
                    int(low_stock_threshold)
                    if low_stock_threshold is not None
                    else existing["low_stock_threshold"]
                ),
                int(is_active) if is_active is not None else existing["is_active"],
                product_id,
            ),
        )
        conn.commit()
        return ProductDAO.get_by_id(conn, product_id)

    @staticmethod
    def reserve_with_version(
        conn: sqlite3.Connection,
        product_id: int,
        quantity: int,
        expected_version: int,
    ) -> bool:
        """Atomically reserve stock using optimistic version locking."""
        cursor = conn.execute(
            """
            UPDATE products
            SET reserved_stock = reserved_stock + ?,
                version = version + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND version = ?
              AND (stock - reserved_stock) >= ?
            """,
            (int(quantity), product_id, int(expected_version), int(quantity)),
        )
        conn.commit()
        return cursor.rowcount == 1
