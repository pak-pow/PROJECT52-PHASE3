"""Health and static serving tests for PulseTest."""


def test_health_endpoint_returns_200(client) -> None:
    """Verify /api/health returns ok status and seeded run count."""
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "ok"
    assert data["app"] == "PulseTest"
    assert data["runs_recorded"] >= 1


def test_static_index_serving(client) -> None:
    """Verify / serves the frontend HTML shell."""
    res = client.get("/")
    assert res.status_code == 200
    assert b"PulseTest" in res.data


def test_security_headers_present(client) -> None:
    """Verify security headers are applied."""
    res = client.get("/api/health")
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "SAMEORIGIN"
