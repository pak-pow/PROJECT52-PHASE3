# PulseTest - Automated Testing Suite & Quality Telemetry (Week 50)

PulseTest is a DevOps & QA engineering platform featuring a multi-tier automated test pyramid (Unit, Integration, Contract, Property-Based Fuzzing, and E2E/Concurrency), an AST-based mutation testing engine, SQLite WAL run/coverage telemetry, flaky test & regression detection, CI/CD quality gate evaluation, and an interactive ES6 telemetry workbench.

---

## 1. Architectural Overview

```
+-------------------------------------------------------------------+
|                   PulseTest System Architecture                   |
|                                                                   |
|  Telemetry Workbench (ES6 SPA + Responsive CSS)                   |
|  - RunOverviewPanel, CoveragePanel, MutationPanel, FlakyGatePanel |
|                                |                                  |
|                                v                                  |
|  REST Telemetry Gateway (Flask Blueprints)                        |
|  - /api/suites     /api/runs       /api/runs/trigger              |
|  - /api/mutations  /api/flaky      /api/gates/evaluate            |
|  - /api/health                                                    |
|                                |                                  |
|                                v                                  |
|  QA & Analysis Engines (SQLite WAL)                               |
|  - RunnerEngine (Pytest + JUnit XML + Coverage JSON)              |
|  - MutationEngine (Python AST Single-Site Mutator)                |
|  - RegressionDetector (Regressions & Flakiness Score)             |
|  - GateEvaluator & ContractValidator                              |
+-------------------------------------------------------------------+
```

---

## 2. Telemetry Database Schema (SQLite WAL)

| Table | Purpose | Key Columns |
| :--- | :--- | :--- |
| `test_runs` | Execution run summaries | `id`, `suite_name`, `trigger_source`, `status`, `total_tests`, `passed_tests`, `failed_tests`, `duration_ms`, `coverage_pct` |
| `test_cases` | Case-level outcomes & tiers | `id`, `run_id`, `node_id`, `suite_tier`, `status`, `duration_ms`, `error_message` |
| `coverage_reports` | Per-module statement coverage | `id`, `run_id`, `module_name`, `statements`, `missed`, `coverage_pct` |
| `mutation_runs` | AST mutation campaign metrics | `id`, `target_module`, `total_mutants`, `killed_mutants`, `survived_mutants`, `mutation_score`, `details_json` |
| `quality_gates` | CI/CD policy thresholds | `id`, `policy_name`, `min_pass_rate`, `min_coverage_pct`, `min_mutation_score`, `max_lint_issues`, `max_security_issues` |

---

## 3. REST API & CI/CD Reference

- `GET /api/suites` — List available test pyramid suite targets (`unit`, `integration`, `contract`, `fuzz`, `full_pyramid`).
- `GET /api/runs` — List recent test runs.
- `POST /api/runs/trigger` — Execute a target pytest suite and persist run, case, and coverage telemetry.
- `GET /api/runs/<id>/cases` — Retrieve test cases and module coverage for a run.
- `POST /api/mutations/run` — Execute an AST mutation campaign against `LedgerService`.
- `GET /api/mutations` — List recent mutation campaigns.
- `GET /api/flaky` — Detect regressions and oscillating flaky tests across recent runs.
- `GET / POST /api/gates/evaluate` — Evaluate `production` quality gate thresholds.
- GitHub Actions CI: `.github/workflows/ci.yml` enforces `isort`, `black`, `flake8`, `bandit`, and `pytest --cov-fail-under=90`.

---

## 4. Running & Quality Gates

```bash
cd week50_automated_testing_suite/backend
python -m pytest -v --cov=app --cov-report=term-missing
python -m flake8 --config=.flake8 app tests
python -m black --check app tests
python -m isort --check --profile black app tests
python -m bandit -r app
```
