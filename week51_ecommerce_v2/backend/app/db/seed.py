"""Idempotent seed data generator for PulseCart v2."""

import sqlite3
from typing import List, Tuple

from app.models.inventory_movement import InventoryMovementDAO
from app.models.product import ProductDAO
from app.models.promo_code import PromoCodeDAO
from app.models.user import UserDAO

SEED_PRODUCTS: List[Tuple[str, str, str, float, int, int, str]] = [
    (
        "MECH-KB-01",
        "Keychron Q1 Pro Mechanical Keyboard",
        "Wireless QMK/VIA custom aluminum mechanical keyboard.",
        "Peripherals",
        199.00,
        24,
        5,
    ),
    (
        "MON-4K-02",
        "UltraSharp 27 4K USB-C Monitor",
        "IPS Black 4K productivity display with 90W power delivery.",
        "Displays",
        479.00,
        12,
        4,
    ),
    (
        "MSE-PRO-03",
        "MX Master 3S Ergonomic Mouse",
        "Quiet-click MagSpeed electromagnetic scroll mouse.",
        "Peripherals",
        99.00,
        35,
        8,
    ),
    (
        "SSD-NVME-04",
        "Samsung 990 Pro 2TB NVMe SSD",
        "PCIe 4.0 M.2 high-throughput solid state drive.",
        "Storage",
        169.00,
        18,
        5,
    ),
    (
        "DOCK-TB4-05",
        "CalDigit TS4 Thunderbolt 4 Dock",
        "18-port desktop connectivity hub with 98W charging.",
        "Accessories",
        349.00,
        8,
        3,
    ),
    (
        "HD-ANC-06",
        "Sony WH-1000XM5 ANC Headphones",
        "Multipoint Bluetooth noise-canceling studio headphones.",
        "Audio",
        329.00,
        14,
        4,
    ),
    (
        "CAM-4K-07",
        "Elgato Facecam Pro 4K60",
        "Studio-grade 4K60 USB-C streaming webcam.",
        "Accessories",
        249.00,
        4,
        5,
    ),
    (
        "MAT-DESK-08",
        "Merino Wool Felt Desk Mat",
        "Minimalist full-desk acoustic felt pad.",
        "Accessories",
        39.00,
        40,
        10,
    ),
]


def seed_database(conn: sqlite3.Connection) -> None:
    """Populate default accounts, 8 catalog products, and 2 promo codes."""
    if not UserDAO.get_by_username(conn, "admin"):
        UserDAO.create(
            conn,
            username="admin",
            email="admin@pulsecart.io",
            password="AdminPassword123!",  # nosec B106
            role="admin",
        )

    if not UserDAO.get_by_username(conn, "customer"):
        UserDAO.create(
            conn,
            username="customer",
            email="customer@pulsecart.io",
            password="CustomerPassword123!",  # nosec B106
            role="customer",
        )

    if not ProductDAO.list_products(conn, active_only=False):
        for sku, name, desc, cat, price, stock, thresh in SEED_PRODUCTS:
            prod = ProductDAO.create(
                conn,
                sku=sku,
                name=name,
                category=cat,
                price=price,
                stock=stock,
                description=desc,
                low_stock_threshold=thresh,
            )
            InventoryMovementDAO.record(
                conn,
                product_id=prod["id"],
                movement_type="restock",
                quantity_delta=stock,
                reference_id="SEED",
                note="Initial catalog inventory",
            )

    PromoCodeDAO.upsert(
        conn,
        code="PULSE10",
        discount_type="percent",
        discount_value=10.0,
        min_subtotal=50.0,
        max_uses=500,
    )
    PromoCodeDAO.upsert(
        conn,
        code="SAVE20",
        discount_type="fixed",
        discount_value=20.0,
        min_subtotal=100.0,
        max_uses=200,
    )
