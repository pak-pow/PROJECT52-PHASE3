"""Integration tests for PulseCart v2 REST API blueprints."""

from pathlib import Path

from app import create_app


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_auth_and_catalog_routes(tmp_path: Path) -> None:
    """Verify auth registration/login/me and catalog CRUD + restock routes."""
    app = create_app(
        {
            "DB_PATH": tmp_path / "catalog_api.db",
            "SECRET_KEY": "integration-secret",
        }
    )
    client = app.test_client()

    # Register customer
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "shopper1",
            "email": "shopper1@example.com",
            "password": "password123",
        },
    )
    assert reg.status_code == 201
    cust_token = reg.get_json()["token"]

    # Duplicate register -> 409
    dup = client.post(
        "/api/auth/register",
        json={
            "username": "shopper1",
            "email": "other@example.com",
            "password": "password123",
        },
    )
    assert dup.status_code == 409

    # Login seeded admin
    admin_login = client.post(
        "/api/auth/login",
        json={"identifier": "admin", "password": "AdminPassword123!"},
    )
    assert admin_login.status_code == 200
    admin_token = admin_login.get_json()["token"]

    # Me endpoint
    me_res = client.get("/api/auth/me", headers=_auth_header(cust_token))
    assert me_res.status_code == 200
    assert me_res.get_json()["user"]["username"] == "shopper1"

    # Catalog list & filter
    prod_res = client.get("/api/products?search=MECH")
    assert prod_res.status_code == 200
    assert len(prod_res.get_json()["products"]) >= 1

    # Customer cannot create product -> 403
    forbidden = client.post(
        "/api/products",
        headers=_auth_header(cust_token),
        json={
            "sku": "NEW-SKU-1",
            "name": "Forbidden Item",
            "category": "Accessories",
            "price": 19.99,
            "stock": 10,
        },
    )
    assert forbidden.status_code == 403

    # Admin creates product -> 201
    created = client.post(
        "/api/products",
        headers=_auth_header(admin_token),
        json={
            "sku": "NEW-SKU-1",
            "name": "Pro USB Hub",
            "category": "Accessories",
            "price": 49.99,
            "stock": 4,
            "low_stock_threshold": 5,
        },
    )
    assert created.status_code == 201
    pid = created.get_json()["product"]["id"]

    # Duplicate SKU -> 409
    dup_sku = client.post(
        "/api/products",
        headers=_auth_header(admin_token),
        json={
            "sku": "NEW-SKU-1",
            "name": "Duplicate",
            "category": "Accessories",
            "price": 10.0,
            "stock": 1,
        },
    )
    assert dup_sku.status_code == 409

    # Update & restock
    upd = client.put(
        f"/api/products/{pid}",
        headers=_auth_header(admin_token),
        json={"price": 54.99},
    )
    assert upd.status_code == 200
    assert upd.get_json()["product"]["price"] == 54.99

    restock = client.post(
        f"/api/products/{pid}/restock",
        headers=_auth_header(admin_token),
        json={"quantity": 6, "note": "Weekly delivery"},
    )
    assert restock.status_code == 200
    assert restock.get_json()["product"]["stock"] == 10


def test_cart_checkout_orders_and_admin_routes(tmp_path: Path) -> None:
    """Verify cart CRUD, idempotent checkout, order cancel, and admin FSM."""
    app = create_app(
        {
            "DB_PATH": tmp_path / "orders_api.db",
            "SECRET_KEY": "integration-secret",
        }
    )
    client = app.test_client()

    cust_token = client.post(
        "/api/auth/login",
        json={"identifier": "customer", "password": "CustomerPassword123!"},
    ).get_json()["token"]
    admin_token = client.post(
        "/api/auth/login",
        json={"identifier": "admin", "password": "AdminPassword123!"},
    ).get_json()["token"]

    products = client.get("/api/products").get_json()["products"]
    p1, p2 = products[0], products[1]

    # Add two items, remove one, preview quote with promo
    add1 = client.post(
        "/api/cart",
        headers=_auth_header(cust_token),
        json={"product_id": p1["id"], "quantity": 2},
    )
    assert add1.status_code == 200

    add2 = client.post(
        "/api/cart",
        headers=_auth_header(cust_token),
        json={"product_id": p2["id"], "quantity": 1},
    )
    assert add2.status_code == 200

    rem = client.delete(
        f"/api/cart?product_id={p2['id']}",
        headers=_auth_header(cust_token),
    )
    assert rem.status_code == 200
    assert len(rem.get_json()["items"]) == 1

    quote = client.post(
        "/api/cart/quote",
        headers=_auth_header(cust_token),
        json={"promo_code": "PULSE10"},
    )
    assert quote.status_code == 200
    assert quote.get_json()["promo_code"] == "PULSE10"

    # Idempotent checkout
    co1 = client.post(
        "/api/orders/checkout",
        headers={**_auth_header(cust_token), "Idempotency-Key": "api-key-001"},
        json={"shipping_address": "742 Evergreen Terrace", "promo_code": "PULSE10"},
    )
    assert co1.status_code == 201
    ord1 = co1.get_json()["order"]

    co2 = client.post(
        "/api/orders/checkout",
        headers={**_auth_header(cust_token), "Idempotency-Key": "api-key-001"},
        json={"shipping_address": "742 Evergreen Terrace", "promo_code": "PULSE10"},
    )
    assert co2.status_code == 201
    assert co2.get_json()["order"]["id"] == ord1["id"]

    # Customer lists own orders
    my_orders = client.get("/api/orders", headers=_auth_header(cust_token))
    assert my_orders.status_code == 200
    assert len(my_orders.get_json()["orders"]) == 1

    # Admin analytics, low-stock, orders, and FSM status transitions
    assert (
        client.get("/api/admin/analytics", headers=_auth_header(cust_token)).status_code
        == 403
    )

    analytics = client.get("/api/admin/analytics", headers=_auth_header(admin_token))
    assert analytics.status_code == 200
    assert analytics.get_json()["revenue"]["active_orders"] == 1

    low_stock = client.get("/api/admin/low-stock", headers=_auth_header(admin_token))
    assert low_stock.status_code == 200

    all_orders = client.get("/api/admin/orders", headers=_auth_header(admin_token))
    assert all_orders.status_code == 200
    assert len(all_orders.get_json()["orders"]) == 1

    ship = client.put(
        f"/api/admin/orders/{ord1['id']}/status",
        headers=_auth_header(admin_token),
        json={"status": "processing"},
    )
    assert ship.status_code == 200
    assert ship.get_json()["order"]["status"] == "processing"

    bad_fsm = client.put(
        f"/api/admin/orders/{ord1['id']}/status",
        headers=_auth_header(admin_token),
        json={"status": "delivered"},
    )
    assert bad_fsm.status_code == 400

    # Place second order and cancel it
    client.post(
        "/api/cart",
        headers=_auth_header(cust_token),
        json={"product_id": p2["id"], "quantity": 1},
    )
    ord2 = client.post(
        "/api/orders/checkout",
        headers={**_auth_header(cust_token), "Idempotency-Key": "api-key-002"},
        json={"shipping_address": "742 Evergreen Terrace"},
    ).get_json()["order"]

    cancel_res = client.post(
        f"/api/orders/{ord2['id']}/cancel",
        headers=_auth_header(cust_token),
    )
    assert cancel_res.status_code == 200
    assert cancel_res.get_json()["order"]["status"] == "canceled"
