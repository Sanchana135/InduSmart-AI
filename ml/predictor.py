"""Energy consumption prediction service using the saved Random Forest pipeline."""

import json
import os
import joblib
import numpy as np
import pandas as pd

from config import Config
from ml.train_models import (
    NUMERIC_PREDICTION_FEATURES,
    PREDICTION_FEATURES,
    train_and_save_models,
)

_rf_model_cache = None
_metrics_cache = None

# Realistic input validation bounds for industrial simulation
INPUT_BOUNDS = {
    "Temperature": (-10.0, 60.0, "°C"),
    "Production_Output": (1.0, 5000.0, "units"),
    "Operating_Hours": (0.1, 24.0, "hours"),
    "Machine_Load": (1.0, 100.0, "%"),
    "Previous_Energy_Consumption": (1.0, 50000.0, "kWh"),
}


def load_prediction_model():
    """Load the saved Random Forest pipeline, training once if missing."""
    global _rf_model_cache
    if _rf_model_cache is not None:
        return _rf_model_cache

    if not os.path.exists(Config.PREDICTION_MODEL_PATH):
        train_and_save_models()

    _rf_model_cache = joblib.load(Config.PREDICTION_MODEL_PATH)
    return _rf_model_cache


def reload_prediction_artifacts() -> None:
    """Clear caches after retraining models."""
    global _rf_model_cache, _metrics_cache
    _rf_model_cache = None
    _metrics_cache = None


def load_model_metrics() -> dict:
    """Load saved evaluation metrics JSON."""
    global _metrics_cache
    if _metrics_cache is not None:
        return _metrics_cache

    if not os.path.exists(Config.METRICS_PATH):
        train_and_save_models()

    with open(Config.METRICS_PATH, "r", encoding="utf-8") as fh:
        _metrics_cache = json.load(fh)
    return _metrics_cache


def validate_prediction_inputs(raw_inputs: dict) -> tuple[dict, list[str]]:
    """Validate and convert raw prediction inputs, returning (clean_dict, errors)."""
    cleaned = {}
    errors = []

    unit = str(raw_inputs.get("Production_Unit") or raw_inputs.get("production_unit") or "Assembly Line A").strip()
    cleaned["Production_Unit"] = unit or "Assembly Line A"

    for field in NUMERIC_PREDICTION_FEATURES:
        raw_val = raw_inputs.get(field)
        if raw_val is None or str(raw_val).strip() == "":
            errors.append(f"{field.replace('_', ' ')} is required.")
            continue

        try:
            value = float(raw_val)
        except (TypeError, ValueError):
            errors.append(f"{field.replace('_', ' ')} must be a valid number.")
            continue

        if not np.isfinite(value):
            errors.append(f"{field.replace('_', ' ')} must be a finite number.")
            continue

        low, high, unit_label = INPUT_BOUNDS[field]
        if value < low or value > high:
            errors.append(
                f"{field.replace('_', ' ')} must be between {low} and {high} {unit_label}."
            )
            continue

        cleaned[field] = round(value, 2)

    return cleaned, errors


def predict_energy(features: dict) -> dict:
    """Predict energy consumption (kWh) from validated feature dictionary."""
    cleaned, errors = validate_prediction_inputs(features)
    if errors:
        raise ValueError(" | ".join(errors))

    pipeline = load_prediction_model()
    input_df = pd.DataFrame([cleaned], columns=PREDICTION_FEATURES)

    # Support both Pipeline(preprocessor, regressor) and raw regressor fallback
    if hasattr(pipeline, "named_steps"):
        X_trans = pipeline.named_steps["preprocessor"].transform(input_df)
        rf_estimator = pipeline.named_steps["regressor"]
        tree_preds = np.array([tree.predict(X_trans)[0] for tree in rf_estimator.estimators_])
    else:
        tree_preds = np.array([tree.predict(input_df.values)[0] for tree in pipeline.estimators_])

    predicted_kwh = float(np.mean(tree_preds))
    spread_std = float(np.std(tree_preds))

    lower_est = max(0.0, predicted_kwh - 1.28 * spread_std)
    upper_est = predicted_kwh + 1.28 * spread_std

    metrics = load_model_metrics()
    pm = metrics.get("prediction_model", {})

    return {
        "predicted_kwh": round(predicted_kwh, 2),
        "range_low_kwh": round(lower_est, 2),
        "range_high_kwh": round(upper_est, 2),
        "energy_per_unit": round(predicted_kwh / cleaned["Production_Output"], 3),
        "model_version": "RF-v1.1",
        "metrics": {
            "mae": pm.get("mae"),
            "rmse": pm.get("rmse"),
            "r2": pm.get("r2"),
        },
        "inputs": cleaned,
    }
