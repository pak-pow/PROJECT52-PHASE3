# PulseCart v2 (Week 51: Production E-Commerce Platform)

A full-stack e-commerce platform built with Python/Flask, SQLite WAL, and a modular ES6 Single-Page Application.

## Key Capabilities

- **Atomic Inventory & Optimistic Concurrency Control (`inventory_service.py`)**: Versioned compare-and-swap stock reservations (`reserve_stock`, `release_stock`, `commit_stock`, `restock_product`) backed by an immutable `inventory_movements` audit ledger.
- **Cart Manager & Promo Engine (`cart_service.py`)**: Persistent per-user carts, `percent` and `fixed` promo codes (`PULSE10`, `SAVE20`), free-shipping threshold (`$100.00`, otherwise `$9.99`), and `8%` tax calculation.
- **Deterministic Order Fulfillment FSM & Idempotent Checkout (`order_service.py`)**: Enforces valid state transitions across `pending`, `paid`, `processing`, `shipped`, `delivered`, `canceled`, and `refunded`, with `Idempotency-Key` deduplication and automatic stock rollback on reservation failure.
- **HS256 JWT Authentication & RBAC (`auth_service.py`)**: Standard-library HMAC-SHA256 JWT issuance/verification with PBKDF2-HMAC-SHA256 password hashing and `@require_auth(roles=...)` route guards.
- **Admin Analytics & Workbench (`analytics_service.py`, `admin_panel.js`)**: Gross/net revenue KPIs, order status breakdown, top-selling SKUs, low-stock restock alerts, SKU creation, and order FSM controls.
- **Modular ES6 Frontend (`frontend/`)**: Storefront search/category filtering, cart/checkout flow, customer order history/cancellation, admin workbench, and Dark/Light theme toggle.

## Project Structure

```text
week51_ecommerce_v2/
├── backend/
│   ├── app/
│   │   ├── config/settings.py
│   │   ├── db/{connection.py, schema.py, seed.py}
│   │   ├── models/{user.py, product.py, inventory_movement.py, cart_item.py, promo_code.py, order.py}
│   │   ├── routes/{health.py, static_routes.py, auth_routes.py, catalog_routes.py, cart_routes.py, order_routes.py, admin_routes.py}
│   │   └── services/{inventory_service.py, cart_service.py, order_service.py, auth_service.py, analytics_service.py}
│   ├── tests/
│   └── run.py
└── frontend/
    ├── public/index.html
    └── src/{api.js, app_shell.js, storefront.js, cart_checkout.js, orders_view.js, admin_panel.js, styles/base.css}
```

## Quick Start

```bash
cd week51_ecommerce_v2/backend
python run.py
```

Open `http://127.0.0.1:5000` in your browser. Seeded demo credentials:
- **Customer:** `customer` / `CustomerPassword123!`
- **Admin:** `admin` / `AdminPassword123!`

## Quality Verification

```bash
cd week51_ecommerce_v2/backend
python -m isort --check --profile black app tests
python -m black --check app tests
python -m flake8 --config=.flake8 app tests
python -m bandit -r app
python -m pytest -v --cov=app --cov-report=term-missing
```

Latest verified run: **22 passed in 2.85s**, **91% statement coverage**, **0 Flake8 errors**, **0 Bandit issues** across 2076 lines of code.
