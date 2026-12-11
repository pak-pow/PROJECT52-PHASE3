"""Test run orchestration and coverage REST endpoints for PulseTest."""

from contextlib import closing

from flask import Blueprint, Response, current_app, jsonify, request

from app.db.connection import get_db_connection
from app.models import CoverageReportDAO, TestCaseDAO, TestRunDAO
from app.services import RunnerEngine

run_bp = Blueprint("runs", __name__, url_prefix="/api")


@run_bp.route("/suites", methods=["GET"])
def list_suites() -> tuple[Response, int]:
    """List available test pyramid suite definitions."""
    return (
        jsonify(
            {
                "status": "success",
                "data": {"suites": RunnerEngine.list_suites()},
            }
        ),
        200,
    )


@run_bp.route("/runs", methods=["GET"])
def list_runs() -> tuple[Response, int]:
    """List recent test execution runs."""
    try:
        limit = min(100, max(1, int(request.args.get("limit", 25))))
    except ValueError:
        limit = 25

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        runs = TestRunDAO.list_recent(conn, limit=limit)

    return jsonify({"status": "success", "data": {"runs": runs}}), 200


@run_bp.route("/runs/trigger", methods=["POST"])
def trigger_run() -> tuple[Response, int]:
    """Execute a target pytest suite and record telemetry."""
    payload = request.get_json(silent=True) or {}
    suite_name = str(payload.get("suite_name") or "full_pyramid").strip()
    trigger_source = str(payload.get("trigger_source") or "api").strip()

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        try:
            run = RunnerEngine.execute_suite(
                conn,
                suite_name=suite_name,
                trigger_source=trigger_source,
            )
            cases = TestCaseDAO.list_for_run(conn, run["id"])
            coverage = CoverageReportDAO.list_for_run(conn, run["id"])
        except ValueError as exc:
            return jsonify({"status": "error", "message": str(exc)}), 400

    return (
        jsonify(
            {
                "status": "success",
                "data": {"run": run, "cases": cases, "coverage": coverage},
            }
        ),
        201,
    )


@run_bp.route("/runs/<int:run_id>/cases", methods=["GET"])
def get_run_cases(run_id: int) -> tuple[Response, int]:
    """Return test cases and module coverage for a specific run."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        run = TestRunDAO.get_by_id(conn, run_id)
        if not run:
            return (
                jsonify({"status": "error", "message": "Run not found."}),
                404,
            )
        cases = TestCaseDAO.list_for_run(conn, run_id)
        coverage = CoverageReportDAO.list_for_run(conn, run_id)

    return (
        jsonify(
            {
                "status": "success",
                "data": {"run": run, "cases": cases, "coverage": coverage},
            }
        ),
        200,
    )
