"""Configuration settings for the INDUSMART AI web application."""

import os
import secrets
import warnings
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _is_production() -> bool:
    """Return True when the application is running in production mode."""
    env = os.environ.get("INDUSMART_ENV") or os.environ.get("FLASK_ENV") or "development"
    return env.strip().lower() == "production"


def _get_secret_key() -> str:
    """Load SECRET_KEY strictly from the INDUSMART_SECRET_KEY environment variable.

    - In production (INDUSMART_ENV=production or FLASK_ENV=production), raises
      RuntimeError if INDUSMART_SECRET_KEY is missing or blank.
    - In local development, generates a temporary random key so no hardcoded
      secret is ever stored in source control.
    """
    env_key = os.environ.get("INDUSMART_SECRET_KEY", "").strip()
    if env_key:
        return env_key

    if _is_production():
        raise RuntimeError(
            "INDUSMART_SECRET_KEY environment variable is required in production."
        )

    warnings.warn(
        "INDUSMART_SECRET_KEY is not set. Using a temporary development-only "
        "random SECRET_KEY. Set INDUSMART_SECRET_KEY before deploying to production.",
        UserWarning,
        stacklevel=2,
    )
    return secrets.token_hex(32)


class Config:
    """Base application configuration."""

    SECRET_KEY = _get_secret_key()

    # SQLite database stored inside the project database/ folder
    DATABASE_DIR = os.path.join(BASE_DIR, "database")
    DATABASE_PATH = os.path.join(DATABASE_DIR, "indusmart.db")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{DATABASE_PATH}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Session configuration
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # File upload settings
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "dataset", "uploads")
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 MB max upload size
    ALLOWED_EXTENSIONS = {"csv"}

    # Dataset and ML artifact paths
    DATASET_DIR = os.path.join(BASE_DIR, "dataset")
    DATASET_PATH = os.path.join(DATASET_DIR, "industrial_energy_data.csv")
    SAMPLE_UPLOAD_PATH = os.path.join(DATASET_DIR, "sample_upload_template.csv")

    ML_MODELS_DIR = os.path.join(BASE_DIR, "ml", "saved_models")
    PREDICTION_MODEL_PATH = os.path.join(ML_MODELS_DIR, "energy_rf_model.joblib")
    ANOMALY_MODEL_PATH = os.path.join(ML_MODELS_DIR, "anomaly_iforest_model.joblib")
    ANOMALY_SCALER_PATH = os.path.join(ML_MODELS_DIR, "anomaly_scaler.joblib")
    METRICS_PATH = os.path.join(ML_MODELS_DIR, "model_metrics.json")

    # Application defaults (configurable in Settings page)
    DEFAULT_ENERGY_UNIT = "kWh"
    DEFAULT_TARIFF_RATE = 8.50  # Illustrative currency unit per kWh
    DEFAULT_CURRENCY_SYMBOL = "$"
    DEFAULT_EFFICIENCY_TARGET_KWH_PER_UNIT = 3.20

    # Production units used across simulated data and UI filters
    PRODUCTION_UNITS = [
        "Assembly Line A",
        "Assembly Line B",
        "HVAC & Utilities",
        "CNC Machining",
        "Packaging Unit",
    ]


class TestingConfig(Config):
    """Configuration for automated testing."""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
