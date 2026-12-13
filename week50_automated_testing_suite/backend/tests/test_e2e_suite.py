"""End-to-end telemetry lifecycle and concurrency stress tests for PulseTest."""

from concurrent.futures import ThreadPoolExecutor


def test_full_quality_telemetry_lifecycle_e2e(client) -> None:
    """Verify Trigger -> Cases/Coverage -> Mutation -> Flaky -> Gate Evaluation."""
    # 1. Trigger full_pyramid suite
    run_res = client.post(
        "/api/runs/trigger",
        json={"suite_name": "full_pyramid", "trigger_source": "e2e"},
    )
    assert run_res.status_code == 201
    run_data = run_res.get_json()["data"]
    run_id = run_data["run"]["id"]
    assert run_data["run"]["status"] == "passed"
    assert run_data["run"]["coverage_pct"] >= 90.0
    assert len(run_data["cases"]) >= 7

    # 2. Verify run cases and coverage endpoint
    cases_res = client.get(f"/api/runs/{run_id}/cases")
    assert cases_res.status_code == 200
    assert len(cases_res.get_json()["data"]["coverage"]) >= 1

    # 3. Run AST mutation campaign
    mut_res = client.post("/api/mutations/run", json={"max_mutants": 12})
    assert mut_res.status_code == 201
    mutation = mut_res.get_json()["data"]["mutation"]
    assert mutation["total_mutants"] == 12
    assert mutation["mutation_score"] >= 75.0

    # 4. Check flaky & regression endpoint
    flaky_res = client.get("/api/flaky")
    assert flaky_res.status_code == 200
    flaky_data = flaky_res.get_json()["data"]
    assert flaky_data["regressions"] == []
    assert flaky_data["flaky_tests"] == []

    # 5. Evaluate production quality gate -> must pass all 5 checks
    gate_res = client.post(
        "/api/gates/evaluate",
        json={"policy": "production", "lint_issues": 0, "security_issues": 0},
    )
    assert gate_res.status_code == 200
    evaluation = gate_res.get_json()["data"]["evaluation"]
    assert evaluation["passed"] is True
    assert all(check["passed"] for check in evaluation["checks"])


def test_concurrent_telemetry_queries_stress(app) -> None:
    """Execute 25 parallel telemetry queries across 8 threads under SQLite WAL."""
    endpoints = [
        "/api/health",
        "/api/suites",
        "/api/runs?limit=10",
        "/api/mutations",
        "/api/flaky",
    ]

    def _hit(idx: int) -> tuple[int, str]:
        local_client = app.test_client()
        url = endpoints[idx % len(endpoints)]
        resp = local_client.get(url)
        return resp.status_code, resp.get_json()["status"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(_hit, range(25)))

    assert len(outcomes) == 25
    for code, status in outcomes:
        assert code == 200
        assert status in {"ok", "success"}
