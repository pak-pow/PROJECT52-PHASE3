"""Integration tests for PulseTest telemetry REST API Gateway."""


def test_suites_and_run_trigger_endpoints(client) -> None:
    """Verify /api/suites, /api/runs/trigger, /api/runs, and /cases."""
    suites_res = client.get("/api/suites")
    assert suites_res.status_code == 200
    assert any(
        s["name"] == "full_pyramid" for s in suites_res.get_json()["data"]["suites"]
    )

    trig_res = client.post(
        "/api/runs/trigger",
        json={"suite_name": "unit", "trigger_source": "api_test"},
    )
    assert trig_res.status_code == 201
    trig_data = trig_res.get_json()["data"]
    assert trig_data["run"]["status"] == "passed"
    assert len(trig_data["cases"]) >= 3
    assert len(trig_data["coverage"]) >= 1
    run_id = trig_data["run"]["id"]

    runs_res = client.get("/api/runs?limit=5")
    assert runs_res.status_code == 200
    assert any(r["id"] == run_id for r in runs_res.get_json()["data"]["runs"])

    cases_res = client.get(f"/api/runs/{run_id}/cases")
    assert cases_res.status_code == 200
    assert len(cases_res.get_json()["data"]["cases"]) >= 3

    # Unknown suite / missing run -> 400 / 404
    assert (
        client.post("/api/runs/trigger", json={"suite_name": "bad_suite"}).status_code
        == 400
    )
    assert client.get("/api/runs/999999/cases").status_code == 404


def test_mutations_flaky_and_gate_evaluation_endpoints(client) -> None:
    """Verify /api/mutations/run, /api/mutations, /api/flaky, and /api/gates."""
    mut_res = client.post("/api/mutations/run", json={"max_mutants": 12})
    assert mut_res.status_code == 201
    mutation = mut_res.get_json()["data"]["mutation"]
    assert mutation["total_mutants"] == 12
    assert mutation["mutation_score"] >= 65.0

    list_mut = client.get("/api/mutations")
    assert list_mut.status_code == 200
    assert len(list_mut.get_json()["data"]["mutations"]) >= 1

    flaky_res = client.get("/api/flaky")
    assert flaky_res.status_code == 200
    assert "regressions" in flaky_res.get_json()["data"]
    assert "flaky_tests" in flaky_res.get_json()["data"]

    # Trigger full_pyramid so coverage >= 90% and mutation run exists
    client.post("/api/runs/trigger", json={"suite_name": "full_pyramid"})
    gate_res = client.post(
        "/api/gates/evaluate",
        json={"policy": "production", "lint_issues": 0, "security_issues": 0},
    )
    assert gate_res.status_code == 200
    eval_data = gate_res.get_json()["data"]["evaluation"]
    assert eval_data["policy"] == "production"
    assert len(eval_data["checks"]) == 5

    assert client.get("/api/gates/evaluate?policy=unknown").status_code == 404
