"""Static asset serving blueprint for PulseFlow SaaS frontend."""

from pathlib import Path

from flask import Blueprint, Response, current_app, send_from_directory

from app.config.settings import Config

static_bp = Blueprint("static_routes", __name__)


def _get_frontend_dir() -> Path:
    raw = current_app.config.get("FRONTEND_DIR")
    return Path(raw) if raw is not None else Config.FRONTEND_DIR


@static_bp.route("/", methods=["GET"])
def serve_index() -> Response:
    """Serve PulseFlow SaaS SPA shell."""
    frontend_dir = _get_frontend_dir()
    return send_from_directory(str(frontend_dir / "public"), "index.html")


@static_bp.route("/src/<path:filename>", methods=["GET"])
def serve_src_assets(filename: str) -> Response:
    """Serve ES6 JS modules and CSS stylesheets."""
    frontend_dir = _get_frontend_dir()
    return send_from_directory(str(frontend_dir / "src"), filename)
