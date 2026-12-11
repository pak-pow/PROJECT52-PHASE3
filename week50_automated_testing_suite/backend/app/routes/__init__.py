"""Route blueprints package for PulseTest."""

from app.routes.health import health_bp
from app.routes.quality_routes import quality_bp
from app.routes.run_routes import run_bp
from app.routes.static_routes import static_bp

__all__ = ["health_bp", "quality_bp", "run_bp", "static_bp"]
