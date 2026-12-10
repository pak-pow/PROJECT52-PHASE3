"""Pytest suite orchestrator and coverage telemetry parser for PulseTest."""

import json
import sqlite3
import subprocess  # nosec B404
import sys
import tempfile
import time
import xml.etree.ElementTree as ET  # nosec B405
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.models.coverage_report import CoverageReportDAO
from app.models.test_case import TestCaseDAO
from app.models.test_run import TestRunDAO

SUITES: Dict[str, Tuple[str, List[str]]] = {
    "unit": ("unit", ["tests/test_sut_unit.py"]),
    "integration": ("integration", ["tests/test_sut_integration.py"]),
    "contract": ("contract", ["tests/test_sut_contract.py"]),
    "fuzz": ("fuzz", ["tests/test_sut_fuzz.py"]),
    "full_pyramid": (
        "unit",
        [
            "tests/test_sut_unit.py",
            "tests/test_sut_integration.py",
            "tests/test_sut_contract.py",
            "tests/test_sut_fuzz.py",
        ],
    ),
}


def _infer_tier(classname: str, default_tier: str) -> str:
    lower = classname.lower()
    if "integration" in lower:
        return "integration"
    if "contract" in lower:
        return "contract"
    if "fuzz" in lower:
        return "fuzz"
    if "e2e" in lower:
        return "e2e"
    return default_tier


class RunnerEngine:
    """Executes target pytest suites and records run/coverage telemetry."""

    @staticmethod
    def list_suites() -> List[Dict[str, Any]]:
        """Return available suite definitions."""
        return [
            {"name": name, "default_tier": tier, "paths": paths}
            for name, (tier, paths) in SUITES.items()
        ]

    @staticmethod
    def execute_suite(
        conn: sqlite3.Connection,
        suite_name: str = "full_pyramid",
        trigger_source: str = "manual",
        backend_dir: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Run pytest with JUnit XML + coverage JSON and persist telemetry."""
        if suite_name not in SUITES:
            raise ValueError(f"Unknown test suite: {suite_name}")

        default_tier, rel_paths = SUITES[suite_name]
        work_dir = (
            Path(backend_dir)
            if backend_dir is not None
            else Path(__file__).resolve().parents[2]
        )

        run = TestRunDAO.create(
            conn,
            suite_name=suite_name,
            trigger_source=trigger_source,
            status="running",
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            junit_path = tmp_path / "junit.xml"
            cov_json_path = tmp_path / "coverage.json"

            cmd = [
                sys.executable,
                "-m",
                "pytest",
                *rel_paths,
                f"--junitxml={junit_path}",
                "--cov=app.sut",
                f"--cov-report=json:{cov_json_path}",
                "-q",
            ]

            start_ts = time.perf_counter()
            proc = subprocess.run(  # nosec B603
                cmd,
                cwd=str(work_dir),
                capture_output=True,
                text=True,
                check=False,
            )
            elapsed_ms = round((time.perf_counter() - start_ts) * 1000.0, 2)

            cases, passed, failed, skipped = RunnerEngine._parse_junit(
                junit_path, default_tier
            )
            for case in cases:
                TestCaseDAO.record(
                    conn=conn,
                    run_id=run["id"],
                    node_id=case["node_id"],
                    suite_tier=case["suite_tier"],
                    status=case["status"],
                    duration_ms=case["duration_ms"],
                    error_message=case["error_message"],
                )

            total_cov = RunnerEngine._parse_coverage(conn, run["id"], cov_json_path)

        total_tests = len(cases)
        final_status = "passed" if proc.returncode == 0 and failed == 0 else "failed"
        finalized = TestRunDAO.finalize(
            conn=conn,
            run_id=run["id"],
            status=final_status,
            total_tests=total_tests,
            passed_tests=passed,
            failed_tests=failed,
            skipped_tests=skipped,
            duration_ms=elapsed_ms,
            coverage_pct=total_cov,
        )
        return finalized or run

    @staticmethod
    def _parse_junit(
        junit_path: Path, default_tier: str
    ) -> Tuple[List[Dict[str, Any]], int, int, int]:
        """Parse JUnit XML report into structured test case rows."""
        if not junit_path.exists():
            return [], 0, 0, 0

        tree = ET.parse(junit_path)  # nosec B314
        root = tree.getroot()
        cases: List[Dict[str, Any]] = []
        passed = 0
        failed = 0
        skipped = 0

        for tc in root.iter("testcase"):
            classname = tc.attrib.get("classname", "")
            name = tc.attrib.get("name", "unknown")
            dur_ms = round(float(tc.attrib.get("time", "0")) * 1000.0, 2)
            node_id = f"{classname}::{name}" if classname else name
            tier = _infer_tier(classname, default_tier)

            failure_el = tc.find("failure")
            error_el = tc.find("error")
            skip_el = tc.find("skipped")

            if failure_el is not None or error_el is not None:
                status = "failed"
                err_node = failure_el if failure_el is not None else error_el
                err_msg = (err_node.attrib.get("message") or (err_node.text or ""))[
                    :300
                ]
                failed += 1
            elif skip_el is not None:
                status = "skipped"
                err_msg = None
                skipped += 1
            else:
                status = "passed"
                err_msg = None
                passed += 1

            cases.append(
                {
                    "node_id": node_id,
                    "suite_tier": tier,
                    "status": status,
                    "duration_ms": dur_ms,
                    "error_message": err_msg,
                }
            )

        return cases, passed, failed, skipped

    @staticmethod
    def _parse_coverage(
        conn: sqlite3.Connection, run_id: int, cov_json_path: Path
    ) -> float:
        """Parse pytest-cov JSON output and persist module coverage rows."""
        if not cov_json_path.exists():
            return 0.0

        data = json.loads(cov_json_path.read_text(encoding="utf-8"))
        files = data.get("files", {})
        for file_path, info in files.items():
            summary = info.get("summary", {})
            stmts = int(summary.get("num_statements", 0))
            missed = int(summary.get("missing_lines", 0))
            pct = float(summary.get("percent_covered", 0.0))
            CoverageReportDAO.record(conn, run_id, file_path, stmts, missed, pct)

        totals = data.get("totals", {})
        return round(float(totals.get("percent_covered", 0.0)), 2)
