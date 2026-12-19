"""Anomaly detection service using the saved Isolation Forest model."""

import os
import joblib
import numpy as np
import pandas as pd

from config import Config
from ml.predictor import load_model_metrics
from ml.train_models import ANOMALY_FEATURES, train_and_save_models

_iforest_cache = None
_scaler_cache = None


def load_anomaly_artifacts():
    """Load saved Isolation Forest model and StandardScaler."""
    global _iforest_cache, _scaler_cache
    if _iforest_cache is not None and _scaler_cache is not None:
        return _iforest_cache, _scaler_cache

    if not (
        os.path.exists(Config.ANOMALY_MODEL_PATH)
        and os.path.exists(Config.ANOMALY_SCALER_PATH)
    ):
        train_and_save_models()

    _iforest_cache = joblib.load(Config.ANOMALY_MODEL_PATH)
    _scaler_cache = joblib.load(Config.ANOMALY_SCALER_PATH)
    return _iforest_cache, _scaler_cache


def reload_anomaly_artifacts() -> None:
    """Clear cached models after retraining."""
    global _iforest_cache, _scaler_cache
    _iforest_cache = None
    _scaler_cache = None


def _build_explanation(row: dict, stats: dict) -> tuple[str, str]:
    """Generate a clear, data-backed explanation and severity for a flagged record."""
    reasons = []
    severity_score = 0

    def z_score(val: float, key: str) -> float:
        info = stats.get(key, {})
        mean = info.get("mean", 0.0)
        std = info.get("std", 1.0) or 1.0
        return (val - mean) / std

    e_val = float(row["Energy_Consumption"])
    epu_val = float(row["Energy_Per_Unit"])
    hrs_val = float(row["Operating_Hours"])
    load_val = float(row["Machine_Load"])
    temp_val = float(row["Temperature"])

    ze = z_score(e_val, "Energy_Consumption")
    zepu = z_score(epu_val, "Energy_Per_Unit")
    zhrs = z_score(hrs_val, "Operating_Hours")
    zload = z_score(load_val, "Machine_Load")
    ztemp = z_score(temp_val, "Temperature")

    e_mean = stats.get("Energy_Consumption", {}).get("mean", 0)
    epu_mean = stats.get("Energy_Per_Unit", {}).get("mean", 0)

    if ze >= 1.5:
        reasons.append(
            f"Electricity usage ({e_val:.1f} kWh) is significantly above the dataset mean ({e_mean:.1f} kWh)"
        )
        severity_score += 2
    elif ze <= -1.5:
        reasons.append(
            f"Electricity usage ({e_val:.1f} kWh) is unusually low compared to the dataset mean ({e_mean:.1f} kWh)"
        )
        severity_score += 1

    if zepu >= 1.5:
        reasons.append(
            f"Energy intensity ({epu_val:.2f} kWh/unit) exceeds typical efficiency ({epu_mean:.2f} kWh/unit)"
        )
        severity_score += 2
    elif zepu <= -1.5:
        reasons.append(
            f"Energy intensity ({epu_val:.2f} kWh/unit) dropped unexpectedly low (possible meter or shutdown anomaly)"
        )
        severity_score += 1

    if abs(zload) >= 1.5:
        direction = "high" if zload > 0 else "low"
        reasons.append(f"Machine load ({load_val:.1f}%) is unusually {direction}")
        severity_score += 1

    if abs(zhrs) >= 1.5:
        direction = "extended" if zhrs > 0 else "short"
        reasons.append(f"Operating hours ({hrs_val:.1f} h) indicate a {direction} runtime pattern")
        severity_score += 1

    if abs(ztemp) >= 1.5:
        direction = "elevated" if ztemp > 0 else "low"
        reasons.append(f"Ambient temperature ({temp_val:.1f} °C) is {direction}, affecting cooling/heating demand")
        severity_score += 1

    if not reasons:
        reasons.append(
            f"Unusual combination of consumption ({e_val:.1f} kWh), output efficiency ({epu_val:.2f} kWh/unit), and load ({load_val:.1f}%)"
        )
        severity_score = 1

    if severity_score >= 4:
        severity = "High"
    elif severity_score >= 2:
        severity = "Medium"
    else:
        severity = "Low"

    return "; ".join(reasons) + ".", severity


def detect_anomalies_in_dataframe(df: pd.DataFrame) -> list[dict]:
    """Run Isolation Forest over a DataFrame of energy records.

    Returns a list of result dictionaries aligned with df rows.
    """
    if df.empty:
        return []

    iforest, scaler = load_anomaly_artifacts()
    metrics = load_model_metrics()
    stats = metrics.get("anomaly_model", {}).get("feature_stats", {})

    work = df.copy()
    output_safe = work["Production_Output"].replace(0, np.nan)
    work["Energy_Per_Unit"] = (work["Energy_Consumption"] / output_safe).fillna(0.0)

    X = work[ANOMALY_FEATURES].astype(float)
    X_scaled = scaler.transform(X)

    preds = iforest.predict(X_scaled)          # -1 = anomaly, 1 = normal
    scores = iforest.decision_function(X_scaled)  # Lower = more anomalous

    results = []
    for idx, (_, row) in enumerate(work.iterrows()):
        is_anomaly = bool(preds[idx] == -1)
        score = float(scores[idx])

        if is_anomaly:
            reason, severity = _build_explanation(row.to_dict(), stats)
        else:
            reason = "Within normal operating pattern."
            severity = "Normal"

        results.append(
            {
                "is_anomaly": is_anomaly,
                "anomaly_score": round(score, 4),
                "severity": severity,
                "reason": reason,
            }
        )
    return results
