"""Admin analytics, revenue KPIs, top SKUs, and low-stock alert service."""

import sqlite3
from typing import Any, Dict, List

from app.services.inventory_service import InventoryService

ORDER_STATUSES = (
    "pending",
    "paid",
    "processing",
    "shipped",
    "delivered",
    "canceled",
    "refunded",
)


class AnalyticsService:
    """Computes store performance metrics and operational alerts for admins."""

    @staticmethod
    def get_revenue_kpis(conn: sqlite3.Connection) -> Dict[str, Any]:
        """Compute gross revenue, refunds, net revenue, and average order value."""
        row = conn.execute("""
            SELECT
                COALESCE(SUM(CASE WHEN status IN (
                    'paid', 'processing', 'shipped', 'delivered', 'refunded'
                ) THEN total_amount ELSE 0 END), 0.0) AS gross_revenue,
                COALESCE(SUM(CASE WHEN status = 'refunded'
                    THEN total_amount ELSE 0 END), 0.0) AS refunded_amount,
                COUNT(CASE WHEN status IN (
                    'paid', 'processing', 'shipped', 'delivered'
                ) THEN 1 END) AS active_orders
            FROM orders
            """).fetchone()
        gross = round(float(row["gross_revenue"]), 2)
        refunded = round(float(row["refunded_amount"]), 2)
        net = round(gross - refunded, 2)
        active_orders = int(row["active_orders"])
        aov = round(net / active_orders, 2) if active_orders > 0 else 0.0
        return {
            "gross_revenue": gross,
            "refunded_amount": refunded,
            "net_revenue": net,
            "active_orders": active_orders,
            "average_order_value": aov,
        }

    @staticmethod
    def get_order_status_breakdown(conn: sqlite3.Connection) -> Dict[str, int]:
        """Return order counts grouped by fulfillment status."""
        counts: Dict[str, int] = {status: 0 for status in ORDER_STATUSES}
        rows = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM orders GROUP BY status"
        ).fetchall()
        total = 0
        for row in rows:
            status = row["status"]
            cnt = int(row["cnt"])
            counts[status] = cnt
            total += cnt
        counts["total_orders"] = total
        return counts

    @staticmethod
    def get_top_skus(conn: sqlite3.Connection, limit: int = 5) -> List[Dict[str, Any]]:
        """Return top-selling SKUs ranked by units sold across non-canceled orders."""
        rows = conn.execute(
            """
            SELECT
                oi.product_id,
                oi.sku,
                oi.product_name,
                SUM(oi.quantity) AS units_sold,
                ROUND(SUM(oi.line_total), 2) AS revenue
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            WHERE o.status IN ('paid', 'processing', 'shipped', 'delivered')
            GROUP BY oi.product_id, oi.sku, oi.product_name
            ORDER BY units_sold DESC, revenue DESC
            LIMIT ?
            """,
            (max(1, int(limit)),),
        ).fetchall()
        return [
            {
                "product_id": int(r["product_id"]),
                "sku": r["sku"],
                "product_name": r["product_name"],
                "units_sold": int(r["units_sold"]),
                "revenue": float(r["revenue"]),
            }
            for r in rows
        ]

    @staticmethod
    def get_promo_usage(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        """Return promo code utilization metrics."""
        rows = conn.execute("""
            SELECT code, discount_type, discount_value, used_count, max_uses, is_active
            FROM promo_codes
            ORDER BY used_count DESC, code ASC
            """).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def get_dashboard_summary(
        conn: sqlite3.Connection, top_limit: int = 5
    ) -> Dict[str, Any]:
        """Assemble complete admin analytics payload."""
        low_stock_items = InventoryService.list_low_stock(conn)
        return {
            "revenue": AnalyticsService.get_revenue_kpis(conn),
            "orders_by_status": AnalyticsService.get_order_status_breakdown(conn),
            "top_skus": AnalyticsService.get_top_skus(conn, limit=top_limit),
            "low_stock_count": len(low_stock_items),
            "low_stock_items": low_stock_items,
            "promo_usage": AnalyticsService.get_promo_usage(conn),
        }
