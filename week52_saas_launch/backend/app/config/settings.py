"""Application settings for PulseFlow SaaS platform."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BASE_DIR.parent


class Config:
    """Central configuration with environment variable overrides."""

    APP_NAME: str = "PulseFlow"
    APP_VERSION: str = "1.0.0"

    SECRET_KEY: str = os.environ.get(
        "PULSEFLOW_SECRET_KEY", "pulseflow-dev-jwt-secret-key"
    )
    WEBHOOK_SECRET: str = os.environ.get(
        "PULSEFLOW_WEBHOOK_SECRET", "pulseflow-dev-webhook-secret"
    )
    DATA_DIR: Path = BASE_DIR / "data"
    DB_PATH: Path = Path(
        os.environ.get("PULSEFLOW_DB_PATH", str(DATA_DIR / "pulseflow.db"))
    )
    FRONTEND_DIR: Path = PROJECT_ROOT / "frontend"

    DEFAULT_TAX_RATE: float = 0.08
