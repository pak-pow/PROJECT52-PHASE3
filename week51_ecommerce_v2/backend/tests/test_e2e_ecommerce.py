"""End-to-end lifecycle and 20-thread concurrency stress tests for PulseCart v2."""

import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from typing import List, Tuple

from app import create_app
from app.db.connection import get_db_connection
from app.db.schema import init_db
from app.models.product import ProductDAO
from app.services.auth_service import AuthService
from app.services.cart_service import CartService
from app.services.inventory_service import InventoryError
from app.services.order_service import OrderService


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_full_ecommerce_lifecycle_e2e(tmp_path: Path) -> None:
    """Verify full user + admin E2E journey from registration to analytics."""
    app = create_app(
        {
            "DB_PATH": tmp_path / "e2e_lifecycle.db",
            "SECRET_KEY": "e2e-secret-key",
        }
    )
    client = app.test_client()

    # 1. Health and SPA shell
    assert client.get("/").status_code == 200
    assert client.get("/api/health").status_code == 200

    # 2. Register customer and browse catalog
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "e2ebuyer",
            "email": "e2e@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    cust_token = reg.get_json()["token"]

    products = client.get("/api/products?category=Peripherals").get_json()["products"]
    assert len(products) >= 1
    target = products[0]

    # 3. Add to cart and preview promo quote
    cart_res = client.post(
        "/api/cart",
        headers=_auth(cust_token),
        json={"product_id": target["id"], "quantity": 2},
    )
    assert cart_res.status_code == 200

    quote_res = client.post(
        "/api/cart/quote",
        headers=_auth(cust_token),
        json={"promo_code": "PULSE10"},
    )
    assert quote_res.status_code == 200
    assert quote_res.get_json()["promo_code"] == "PULSE10"

    # 4. Idempotent checkout + replay
    idem_key = "e2e-checkout-key-001"
    co1 = client.post(
        "/api/orders/checkout",
        headers={**_auth(cust_token), "Idempotency-Key": idem_key},
        json={"shipping_address": "1600 Amphitheatre Pkwy", "promo_code": "PULSE10"},
    )
    assert co1.status_code == 201
    order_id = co1.get_json()["order"]["id"]

    co2 = client.post(
        "/api/orders/checkout",
        headers={**_auth(cust_token), "Idempotency-Key": idem_key},
        json={"shipping_address": "1600 Amphitheatre Pkwy", "promo_code": "PULSE10"},
    )
    assert co2.status_code == 201
    assert co2.get_json()["order"]["id"] == order_id

    # 5. Admin advances order through FSM: paid -> processing -> shipped -> delivered
    admin_token = client.post(
        "/api/auth/login",
        json={"identifier": "admin", "password": "AdminPassword123!"},
    ).get_json()["token"]

    for next_state in ("processing", "shipped", "delivered"):
        fsm = client.put(
            f"/api/admin/orders/{order_id}/status",
            headers=_auth(admin_token),
            json={"status": next_state},
        )
        assert fsm.status_code == 200
        assert fsm.get_json()["order"]["status"] == next_state

    # 6. Admin analytics reflects delivered order and promo usage
    analytics = client.get(
        "/api/admin/analytics", headers=_auth(admin_token)
    ).get_json()
    assert analytics["revenue"]["active_orders"] == 1
    assert analytics["orders_by_status"]["delivered"] == 1
    assert analytics["top_skus"][0]["sku"] == target["sku"]
    assert analytics["top_skus"][0]["units_sold"] == 2
    promos = {p["code"]: p for p in analytics["promo_usage"]}
    assert promos["PULSE10"]["used_count"] == 1


def test_concurrent_oversell_stress_benchmark(tmp_path: Path) -> None:
    """Run 20 parallel checkouts against 5 units of stock and prove zero overselling."""
    db_path = tmp_path / "stress_wal.db"
    init_db(db_path=db_path, seed_defaults=True)

    user_ids: List[int] = []
    with closing(get_db_connection(db_path)) as setup_conn:
        limited = ProductDAO.create(
            setup_conn,
            sku="STRESS-GPU-01",
            name="Limited Edition Accelerator",
            category="Hardware",
            price=299.0,
            stock=5,
            low_stock_threshold=2,
        )
        limited_id = int(limited["id"])
        for idx in range(20):
            reg = AuthService.register_user(
                setup_conn,
                username=f"racer_{idx}",
                email=f"racer_{idx}@example.com",
                password="RacePassword123!",
            )
            uid = int(reg["user"]["id"])
            CartService.add_or_update_item(setup_conn, uid, limited_id, 1)
            user_ids.append(uid)

    barrier = threading.Barrier(20)

    def attempt_checkout(idx: int) -> Tuple[bool, str]:
        uid = user_ids[idx]
        barrier.wait()
        with closing(get_db_connection(db_path)) as worker_conn:
            try:
                order = OrderService.checkout(
                    worker_conn,
                    user_id=uid,
                    shipping_address=f"{100 + idx} Concurrency Blvd",
                    idempotency_key=f"stress-key-{idx}",
                )
                return True, str(order["id"])
            except InventoryError as exc:
                return False, str(exc)

    with ThreadPoolExecutor(max_workers=20) as pool:
        outcomes = list(pool.map(attempt_checkout, range(20)))

    successes = [o for o in outcomes if o[0]]
    failures = [o for o in outcomes if not o[0]]

    assert 1 <= len(successes) <= 5
    assert len(successes) + len(failures) == 20

    with closing(get_db_connection(db_path)) as verify_conn:
        final_prod = ProductDAO.get_by_id(verify_conn, limited_id)
        assert final_prod is not None
        assert int(final_prod["stock"]) == 5
        assert int(final_prod["reserved_stock"]) == len(successes)
        assert int(final_prod["available_stock"]) == 5 - len(successes)
        assert int(final_prod["available_stock"]) >= 0

        row = verify_conn.execute(
            "SELECT COALESCE(SUM(quantity), 0) AS qty "
            "FROM order_items WHERE product_id = ?",
            (limited_id,),
        ).fetchone()
        assert int(row["qty"]) == len(successes)
