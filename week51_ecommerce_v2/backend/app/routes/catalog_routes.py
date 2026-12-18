"""Product catalog and admin restock REST endpoints for PulseCart v2."""

import sqlite3
from contextlib import closing
from typing import Tuple

from flask import Blueprint, Response, current_app, jsonify, request

from app.db.connection import get_db_connection
from app.models.product import ProductDAO
from app.services.auth_service import require_auth
from app.services.inventory_service import InventoryError, InventoryService

catalog_bp = Blueprint("catalog", __name__)


@catalog_bp.route("/api/products", methods=["GET"])
def list_products() -> Tuple[Response, int]:
    """List catalog products with optional category and search filters."""
    category = request.args.get("category")
    search = request.args.get("search")
    include_inactive = request.args.get("include_inactive") == "1"

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        products = ProductDAO.list_products(
            conn,
            category=category,
            search=search,
            active_only=not include_inactive,
        )
    return jsonify({"products": products}), 200


@catalog_bp.route("/api/products", methods=["POST"])
@require_auth(roles=("admin",))
def create_product() -> Tuple[Response, int]:
    """Create a new catalog SKU (admin only)."""
    data = request.get_json(silent=True) or {}
    required = ("sku", "name", "category", "price", "stock")
    missing = [f for f in required if f not in data]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    try:
        price = float(data["price"])
        stock = int(data["stock"])
        low_threshold = int(data.get("low_stock_threshold", 5))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid numeric product fields."}), 400

    if price < 0 or stock < 0:
        return jsonify({"error": "Price and stock must be non-negative."}), 400

    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            product = ProductDAO.create(
                conn=conn,
                sku=str(data["sku"]),
                name=str(data["name"]),
                category=str(data["category"]),
                price=price,
                stock=stock,
                description=str(data.get("description", "")),
                low_stock_threshold=low_threshold,
            )
        return jsonify({"product": product}), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "Product SKU already exists."}), 409


@catalog_bp.route("/api/products/<int:product_id>", methods=["PUT"])
@require_auth(roles=("admin",))
def update_product(product_id: int) -> Tuple[Response, int]:
    """Update product metadata (admin only)."""
    data = request.get_json(silent=True) or {}
    try:
        price = float(data["price"]) if "price" in data else None
        low_threshold = (
            int(data["low_stock_threshold"]) if "low_stock_threshold" in data else None
        )
        is_active = int(data["is_active"]) if "is_active" in data else None
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid numeric field in update payload."}), 400

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        product = ProductDAO.update(
            conn=conn,
            product_id=product_id,
            name=data.get("name"),
            price=price,
            category=data.get("category"),
            description=data.get("description"),
            low_stock_threshold=low_threshold,
            is_active=is_active,
        )
    if not product:
        return jsonify({"error": "Product not found."}), 404
    return jsonify({"product": product}), 200


@catalog_bp.route("/api/products/<int:product_id>/restock", methods=["POST"])
@require_auth(roles=("admin",))
def restock_product(product_id: int) -> Tuple[Response, int]:
    """Add stock units to a product and record an audit movement (admin only)."""
    data = request.get_json(silent=True) or {}
    if "quantity" not in data:
        return jsonify({"error": "quantity is required."}), 400
    try:
        quantity = int(data["quantity"])
    except (TypeError, ValueError):
        return jsonify({"error": "quantity must be an integer."}), 400

    note = str(data.get("note", "Admin restock"))
    try:
        with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
            product = InventoryService.restock_product(
                conn, product_id, quantity, note=note
            )
        return jsonify({"product": product}), 200
    except InventoryError as exc:
        status = 404 if "not found" in str(exc).lower() else 400
        return jsonify({"error": str(exc)}), status
