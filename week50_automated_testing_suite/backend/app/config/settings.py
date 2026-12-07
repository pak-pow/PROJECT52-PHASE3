"""Application settings for PulseTest automated testing & telemetry platform."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BASE_DIR.parent


class Config:
    """Central configuration with environment overrides."""

    APP_NAME: str = "PulseTest"
    APP_VERSION: str = "1.0.0"

    SECRET_KEY: str = os.environ.get("PULSETEST_SECRET_KEY", "pulsetest-dev-secret-key")
    DATA_DIR: Path = BASE_DIR / "data"
    DB_PATH: Path = Path(
        os.environ.get("PULSETEST_DB_PATH", str(DATA_DIR / "pulsetest.db"))
    )
    FRONTEND_DIR: Path = PROJECT_ROOT / "frontend"

    DEFAULT_MIN_PASS_RATE: float = 100.0
    DEFAULT_MIN_COVERAGE: float = 90.0
    DEFAULT_MIN_MUTATION_SCORE: float = 75.0
