"""Structured JSON logging and in-process request metrics for PulseFlow SaaS."""

import json
import logging
import secrets
import threading
import time
from typing import Any, Dict

from flask import Flask, Response, g, request

logger = logging.getLogger("pulseflow.http")


class RequestMetrics:
    """Thread-safe in-memory HTTP request and latency metrics collector."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.total_requests = 0
        self.total_latency_ms = 0.0
        self.status_2xx = 0
        self.status_4xx = 0
        self.status_5xx = 0
        self.started_at = time.time()

    def record(self, status_code: int, duration_ms: float) -> None:
        """Record a completed HTTP request."""
        with self._lock:
            self.total_requests += 1
            self.total_latency_ms += duration_ms
            if 200 <= status_code < 400:
                self.status_2xx += 1
            elif 400 <= status_code < 500:
                self.status_4xx += 1
            elif status_code >= 500:
                self.status_5xx += 1

    def snapshot(self) -> Dict[str, Any]:
        """Return a consistent metrics snapshot."""
        with self._lock:
            avg = (
                round(self.total_latency_ms / self.total_requests, 2)
                if self.total_requests > 0
                else 0.0
            )
            return {
                "total_requests": self.total_requests,
                "status_2xx_3xx": self.status_2xx,
                "status_4xx": self.status_4xx,
                "status_5xx": self.status_5xx,
                "avg_latency_ms": avg,
                "uptime_seconds": round(time.time() - self.started_at, 2),
            }


def register_monitoring(app: Flask) -> RequestMetrics:
    """Attach request timing, JSON logging, and metrics collection to Flask."""
    metrics = RequestMetrics()
    app.extensions["pulseflow_metrics"] = metrics

    @app.before_request
    def _start_timer() -> None:
        g.request_id = request.headers.get("X-Request-Id") or secrets.token_hex(6)
        g.request_start = time.perf_counter()

    @app.after_request
    def _record_and_log(response: Response) -> Response:
        start = getattr(g, "request_start", None)
        duration_ms = (
            round((time.perf_counter() - start) * 1000.0, 2)
            if start is not None
            else 0.0
        )
        req_id = getattr(g, "request_id", "unknown")
        metrics.record(response.status_code, duration_ms)

        response.headers["X-Request-Id"] = str(req_id)
        response.headers["X-Response-Time-Ms"] = str(duration_ms)

        log_entry = {
            "request_id": req_id,
            "method": request.method,
            "path": request.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
        }
        logger.info(json.dumps(log_entry))
        return response

    return metrics
