"""Train Machine Learning models for INDUSMART AI.

Models trained on the simulated industrial dataset:
1. Random Forest Regressor Pipeline -> Predicts Energy_Consumption (kWh)
   Numeric Features: Temperature, Production_Output, Operating_Hours,
                     Machine_Load, Previous_Energy_Consumption
   Categorical Feature: Production_Unit (one-hot encoded)
2. Isolation Forest -> Detects abnormal energy consumption patterns
   Features: Energy_Consumption, Energy_Per_Unit, Operating_Hours,
             Machine_Load, Temperature

Saves trained models, scaler, and real evaluation metrics to ml/saved_models/.
"""

import json
import os
import sys
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from config import Config

NUMERIC_PREDICTION_FEATURES = [
    "Temperature",
    "Production_Output",
    "Operating_Hours",
    "Machine_Load",
    "Previous_Energy_Consumption",
]
CATEGORICAL_PREDICTION_FEATURES = ["Production_Unit"]
PREDICTION_FEATURES = CATEGORICAL_PREDICTION_FEATURES + NUMERIC_PREDICTION_FEATURES
TARGET_COLUMN = "Energy_Consumption"

ANOMALY_FEATURES = [
    "Energy_Consumption",
    "Energy_Per_Unit",
    "Operating_Hours",
    "Machine_Load",
    "Temperature",
]


def load_training_dataframe(csv_path: str | None = None) -> pd.DataFrame:
    """Load and clean the industrial dataset CSV."""
    path = csv_path or Config.DATASET_PATH
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"Dataset not found at {path}. Run dataset/generate_dataset.py first."
        )

    df = pd.read_csv(path)
    required_cols = set(NUMERIC_PREDICTION_FEATURES + [TARGET_COLUMN, "Date"])
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")

    if "Production_Unit" not in df.columns:
        df["Production_Unit"] = "Assembly Line A"
    df["Production_Unit"] = df["Production_Unit"].fillna("Assembly Line A").astype(str)

    # Coerce numeric columns and drop invalid rows safely
    for col in NUMERIC_PREDICTION_FEATURES + [TARGET_COLUMN]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=NUMERIC_PREDICTION_FEATURES + [TARGET_COLUMN]).copy()
    df = df[df["Production_Output"] > 0].copy()
    df["Energy_Per_Unit"] = df["Energy_Consumption"] / df["Production_Output"]
    return df


def train_and_save_models(csv_path: str | None = None) -> dict:
    """Train both Random Forest and Isolation Forest models and persist artifacts."""
    os.makedirs(Config.ML_MODELS_DIR, exist_ok=True)
    df = load_training_dataframe(csv_path)

    # ---- 1. Random Forest Regressor Pipeline for Energy Prediction ----
    X = df[PREDICTION_FEATURES]
    y = df[TARGET_COLUMN]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    preprocessor = ColumnTransformer(
        transformers=[
            ("unit", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_PREDICTION_FEATURES),
            ("num", "passthrough", NUMERIC_PREDICTION_FEATURES),
        ]
    )

    rf_pipeline = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            (
                "regressor",
                RandomForestRegressor(
                    n_estimators=220,
                    max_depth=16,
                    min_samples_split=4,
                    min_samples_leaf=2,
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    rf_pipeline.fit(X_train, y_train)

    y_pred = rf_pipeline.predict(X_test)
    mae = float(mean_absolute_error(y_test, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_test, y_pred)))
    r2 = float(r2_score(y_test, y_pred))

    # Build a sample of actual vs predicted values for evaluation chart
    sample_size = min(40, len(y_test))
    actual_vs_pred = [
        {"actual": round(float(a), 2), "predicted": round(float(p), 2)}
        for a, p in zip(y_test.iloc[:sample_size], y_pred[:sample_size])
    ]

    # Aggregate one-hot Production_Unit importances back into readable feature names
    raw_importances = rf_pipeline.named_steps["regressor"].feature_importances_
    raw_names = rf_pipeline.named_steps["preprocessor"].get_feature_names_out()
    grouped_importances: dict[str, float] = {}
    for name, imp in zip(raw_names, raw_importances):
        if name.startswith("unit__"):
            key = "Production_Unit"
        elif name.startswith("num__"):
            key = name.replace("num__", "")
        else:
            key = name
        grouped_importances[key] = grouped_importances.get(key, 0.0) + float(imp)

    feature_importances = {
        feat: round(val, 4)
        for feat, val in sorted(grouped_importances.items(), key=lambda item: item[1], reverse=True)
    }

    # ---- 2. Isolation Forest for Anomaly Detection ----
    X_anom = df[ANOMALY_FEATURES]
    scaler = StandardScaler()
    X_anom_scaled = scaler.fit_transform(X_anom)

    iforest = IsolationForest(
        n_estimators=150,
        contamination=0.055,
        random_state=42,
        n_jobs=-1,
    )
    iforest.fit(X_anom_scaled)
    anom_preds = iforest.predict(X_anom_scaled)
    anom_count = int((anom_preds == -1).sum())

    # Save reference statistics used for human-readable anomaly explanations
    feature_stats = {}
    for col in ANOMALY_FEATURES:
        feature_stats[col] = {
            "mean": round(float(df[col].mean()), 3),
            "std": round(float(df[col].std() or 1.0), 3),
            "p95": round(float(df[col].quantile(0.95)), 3),
            "p05": round(float(df[col].quantile(0.05)), 3),
        }

    # Save model artifacts
    joblib.dump(rf_pipeline, Config.PREDICTION_MODEL_PATH)
    joblib.dump(iforest, Config.ANOMALY_MODEL_PATH)
    joblib.dump(scaler, Config.ANOMALY_SCALER_PATH)

    metrics = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "data_note": (
            "Metrics are computed on a held-out 20% test split of SIMULATED "
            "industrial data for demonstration only. Real-world accuracy depends "
            "on actual plant sensor data."
        ),
        "dataset_rows": int(len(df)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "prediction_model": {
            "algorithm": "Random Forest Regressor",
            "features": PREDICTION_FEATURES,
            "mae": round(mae, 2),
            "rmse": round(rmse, 2),
            "r2": round(r2, 4),
            "feature_importances": feature_importances,
            "actual_vs_predicted_sample": actual_vs_pred,
        },
        "anomaly_model": {
            "algorithm": "Isolation Forest",
            "features": ANOMALY_FEATURES,
            "contamination": 0.055,
            "flagged_in_training": anom_count,
            "normal_in_training": int(len(df) - anom_count),
            "feature_stats": feature_stats,
        },
    }

    with open(Config.METRICS_PATH, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, indent=2)

    return metrics


def main() -> None:
    metrics = train_and_save_models()
    pm = metrics["prediction_model"]
    am = metrics["anomaly_model"]
    print("ML models trained and saved successfully!")
    print(f"Dataset rows: {metrics['dataset_rows']} (train={metrics['train_rows']}, test={metrics['test_rows']})")
    print(f"Random Forest -> MAE: {pm['mae']} kWh | RMSE: {pm['rmse']} kWh | R²: {pm['r2']}")
    print(f"Isolation Forest -> Flagged anomalies in dataset: {am['flagged_in_training']} / {metrics['dataset_rows']}")


if __name__ == "__main__":
    main()
