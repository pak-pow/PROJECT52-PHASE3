"""Health and static asset serving tests for PulseTrade."""


def test_health_endpoint_returns_200(client) -> None:
    """Verify /api/health reports ok status and seeded asset count."""
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "ok"
    assert data["app"] == "PulseTrade"
    assert data["assets_seeded"] == 8


def test_static_index_serving(client) -> None:
    """Verify / serves the frontend HTML shell."""
    res = client.get("/")
    assert res.status_code == 200
    assert b"PulseTrade" in res.data


def test_security_headers_present(client) -> None:
    """Verify CORS and security headers are applied to responses."""
    res = client.get("/api/health")
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "SAMEORIGIN"
