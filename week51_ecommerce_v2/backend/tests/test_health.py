"""Health and static serving tests for PulseCart v2."""


def test_health_endpoint_returns_200(client) -> None:
    """Verify /api/health reports ok status and seeded product count."""
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "ok"
    assert data["app"] == "PulseCart v2"
    assert data["products_seeded"] == 8


def test_static_index_serving(client) -> None:
    """Verify / serves the frontend HTML shell."""
    res = client.get("/")
    assert res.status_code == 200
    assert b"PulseCart v2" in res.data


def test_security_headers_present(client) -> None:
    """Verify security headers are applied."""
    res = client.get("/api/health")
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "SAMEORIGIN"
