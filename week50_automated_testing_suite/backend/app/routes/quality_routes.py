"""Mutation testing, flaky detection, and quality gate REST endpoints."""

import types
from contextlib import closing
from pathlib import Path

from flask import Blueprint, Response, current_app, jsonify, request

from app.db.connection import get_db_connection
from app.models import MutationRunDAO
from app.services import GateEvaluator, MutationEngine, RegressionDetector

quality_bp = Blueprint("quality", __name__, url_prefix="/api")


def _check(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def _default_sut_suite(mod: types.ModuleType) -> None:
    """In-memory verification suite executed against LedgerService mutants."""
    svc = mod.LedgerService()
    zero_acc = svc.create_account("zero", initial_balance=0.0)
    _check(zero_acc.balance == 0.0, "zero balance mismatch")
    _check(zero_acc.frozen is False, "frozen default mismatch")
    for bad_args in [("  ", 0.0), ("neg", -1.0)]:
        try:
            svc.create_account(bad_args[0], initial_balance=bad_args[1])
            raise AssertionError("Expected ValueError for invalid account")
        except ValueError:
            pass
    acc = svc.create_account("m1", initial_balance=500.0)
    _check(svc.deposit("m1", 50.0) == 550.0, "deposit mismatch")
    acc.frozen = True
    try:
        svc.deposit("m1", 10.0)
        raise AssertionError("Expected PermissionError for frozen account")
    except PermissionError:
        pass
    acc.frozen = False
    try:
        svc.deposit("m1", 0.0)
        raise AssertionError("Expected ValueError for zero deposit")
    except ValueError:
        pass
    svc.add_sku("EMPTY", unit_price=10.0, stock=0)
    try:
        svc.add_sku("BADP", unit_price=0.0, stock=1)
        raise AssertionError("Expected ValueError for zero price")
    except ValueError:
        pass
    svc.add_sku("SKU", unit_price=10.0, stock=20)
    try:
        svc.calculate_order_total(0.0, 1)
        raise AssertionError("Expected ValueError for zero unit_price")
    except ValueError:
        pass
    no_disc = svc.calculate_order_total(10.0, 9)
    _check(no_disc["discount"] == 0.0, "unexpected discount")
    with_disc = svc.calculate_order_total(10.0, 10)
    _check(with_disc["discount"] == 10.0, "missing bulk discount")
    _check(with_disc["total"] == 97.2, "total mismatch")
    order = svc.place_order("m1", "SKU", 10)
    _check(order["status"] == "fulfilled", "order status mismatch")
    _check(acc.balance == 452.8, "balance after order mismatch")
    svc.refund_order(str(order["order_id"]))
    _check(acc.balance == 550.0, "balance after refund mismatch")


@quality_bp.route("/mutations/run", methods=["POST"])
def run_mutations() -> tuple[Response, int]:
    """Execute an AST mutation campaign against LedgerService SUT."""
    payload = request.get_json(silent=True) or {}
    try:
        max_mutants = min(30, max(1, int(payload.get("max_mutants", 12))))
    except (TypeError, ValueError):
        max_mutants = 12

    sut_path = Path(__file__).resolve().parents[1] / "sut" / "ledger_service.py"
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        campaign = MutationEngine.run_campaign(
            conn=conn,
            target_file=sut_path,
            test_runner=_default_sut_suite,
            max_mutants=max_mutants,
        )

    return jsonify({"status": "success", "data": {"mutation": campaign}}), 201


@quality_bp.route("/mutations", methods=["GET"])
def list_mutations() -> tuple[Response, int]:
    """List recent AST mutation testing campaigns."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        runs = MutationRunDAO.list_recent(conn, limit=10)
    return jsonify({"status": "success", "data": {"mutations": runs}}), 200


@quality_bp.route("/flaky", methods=["GET"])
def get_flaky_and_regressions() -> tuple[Response, int]:
    """Return detected regressions and flaky tests across recent runs."""
    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        regressions = RegressionDetector.detect_regressions(conn)
        flaky = RegressionDetector.detect_flaky_tests(conn, recent_runs=10)

    return (
        jsonify(
            {
                "status": "success",
                "data": {"regressions": regressions, "flaky_tests": flaky},
            }
        ),
        200,
    )


@quality_bp.route("/gates/evaluate", methods=["GET", "POST"])
def evaluate_gates() -> tuple[Response, int]:
    """Evaluate CI/CD quality gate thresholds against latest telemetry."""
    payload = request.get_json(silent=True) or {}
    policy_name = str(
        payload.get("policy") or request.args.get("policy") or "production"
    )
    try:
        lint_issues = int(
            payload.get("lint_issues", request.args.get("lint_issues", 0))
        )
        security_issues = int(
            payload.get("security_issues", request.args.get("security_issues", 0))
        )
    except (TypeError, ValueError):
        return (
            jsonify({"status": "error", "message": "Invalid issue count parameter."}),
            400,
        )

    with closing(get_db_connection(current_app.config["DB_PATH"])) as conn:
        try:
            result = GateEvaluator.evaluate(
                conn=conn,
                policy_name=policy_name,
                lint_issues=lint_issues,
                security_issues=security_issues,
            )
        except ValueError as exc:
            return jsonify({"status": "error", "message": str(exc)}), 404

    return jsonify({"status": "success", "data": {"evaluation": result}}), 200
