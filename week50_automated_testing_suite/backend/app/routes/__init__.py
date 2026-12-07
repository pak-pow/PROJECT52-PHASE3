"""Route blueprints package for PulseTest."""

from app.routes.health import health_bp
from app.routes.static_routes import static_bp

__all__ = ["health_bp", "static_bp"]
