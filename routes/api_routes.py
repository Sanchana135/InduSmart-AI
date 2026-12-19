"""JSON API endpoints powering Chart.js visuals and future IoT sensor ingestion."""

from datetime import datetime

import pandas as pd
from flask import Blueprint, jsonify, request
from sqlalchemy import func

from database.db import db
from ml.anomaly_detector import detect_anomalies_in_dataframe
from ml.predictor import load_model_metrics, predict_energy
from models.anomaly_record import AnomalyRecord
from models.energy_record import EnergyRecord
from routes.auth_routes import get_current_user

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _require_auth_json():
    if get_current_user() is None:
        return jsonify({"error": "Authentication required."}), 401
    return None


@api_bp.route("/consumption-trends")
def consumption_trends():
    """Return daily, weekly, or monthly energy consumption series for Chart.js."""
    auth_err = _require_auth_json()
    if auth_err:
        return auth_err

    granularity = request.args.get("granularity", "daily").strip().lower()
    unit = request.args.get("unit", "").strip()

    query = EnergyRecord.query.order_by(EnergyRecord.record_date.asc())
    if unit:
        query = query.filter(EnergyRecord.production_unit == unit)

    records = query.all()
    if not records:
        return jsonify({"labels": [], "energy": [], "output": [], "intensity": []})

    df = pd.DataFrame(
        [
            {
                "Date": pd.to_datetime(r.record_date),
                "Energy": r.energy_consumption,
                "Output": r.production_output,
            }
            for r in records
        ]
    )

    if granularity == "weekly":
        iso = df["Date"].dt.isocalendar()
        df["Bucket"] = iso["year"].astype(str) + "-W" + iso["week"].astype(str).str.zfill(2)
        grouped = df.groupby("Bucket", as_index=False).agg(Energy=("Energy", "sum"), Output=("Output", "sum"))
        grouped = grouped.tail(24)
    elif granularity == "monthly":
        df["Bucket"] = df["Date"].dt.strftime("%Y-%m")
        grouped = df.groupby("Bucket", as_index=False).agg(Energy=("Energy", "sum"), Output=("Output", "sum"))
        grouped = grouped.tail(12)
    else:  # daily (last 30 days)
        df["Bucket"] = df["Date"].dt.strftime("%Y-%m-%d")
        grouped = df.groupby("Bucket", as_index=False).agg(Energy=("Energy", "sum"), Output=("Output", "sum"))
        grouped = grouped.tail(30)

    intensity = [
        round(float(e / o), 3) if o > 0 else 0.0
        for e, o in zip(grouped["Energy"], grouped["Output"])
    ]

    return jsonify(
        {
            "granularity": granularity,
            "labels": grouped["Bucket"].tolist(),
            "energy": [round(float(v), 2) for v in grouped["Energy"].tolist()],
            "output": [round(float(v), 1) for v in grouped["Output"].tolist()],
            "intensity": intensity,
        }
    )


@api_bp.route("/unit-breakdown")
def unit_breakdown():
    """Return total energy consumption and efficiency per production unit."""
    auth_err = _require_auth_json()
    if auth_err:
        return auth_err

    rows = (
        db.session.query(
            EnergyRecord.production_unit,
            func.sum(EnergyRecord.energy_consumption).label("total_kwh"),
            func.sum(EnergyRecord.production_output).label("total_out"),
            func.avg(EnergyRecord.energy_consumption).label("avg_kwh"),
        )
        .group_by(EnergyRecord.production_unit)
        .order_by(func.sum(EnergyRecord.energy_consumption).desc())
        .all()
    )

    return jsonify(
        {
            "labels": [r.production_unit for r in rows],
            "total_kwh": [round(float(r.total_kwh), 2) for r in rows],
            "avg_kwh": [round(float(r.avg_kwh), 2) for r in rows],
            "total_output": [round(float(r.total_out), 1) for r in rows],
            "kwh_per_unit": [
                round(float(r.total_kwh / r.total_out), 3) if r.total_out else 0.0 for r in rows
            ],
        }
    )


@api_bp.route("/production-scatter")
def production_scatter():
    """Return sample points comparing production output vs energy consumption."""
    auth_err = _require_auth_json()
    if auth_err:
        return auth_err

    unit = request.args.get("unit", "").strip()
    query = EnergyRecord.query.order_by(EnergyRecord.record_date.desc())
    if unit:
        query = query.filter(EnergyRecord.production_unit == unit)

    records = query.limit(250).all()
    points = [
        {
            "x": round(r.production_output, 1),
            "y": round(r.energy_consumption, 2),
            "unit": r.production_unit,
            "date": r.record_date.isoformat(),
            "intensity": r.energy_per_unit,
            "is_anomaly": bool(r.anomaly is not None),
        }
        for r in records
    ]
    return jsonify({"points": points})


@api_bp.route("/model-metrics")
def model_metrics():
    """Expose saved ML evaluation metrics for charts."""
    auth_err = _require_auth_json()
    if auth_err:
        return auth_err
    return jsonify(load_model_metrics())


@api_bp.route("/predict", methods=["POST"])
def api_predict():
    """Programmatic prediction endpoint."""
    auth_err = _require_auth_json()
    if auth_err:
        return auth_err

    payload = request.get_json(silent=True) or {}
    try:
        result = predict_energy(payload)
        return jsonify(result), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/ingest", methods=["POST"])
def api_ingest_sensor():
    """IoT-ready ingestion endpoint for future live industrial sensor streams.

    Requires authenticated session in this demo build. Future production
    deployments should replace session auth with scoped device API tokens.
    """
    auth_err = _require_auth_json()
    if auth_err:
        return auth_err

    payload = request.get_json(silent=True) or {}
    required = [
        "date",
        "production_unit",
        "temperature",
        "production_output",
        "operating_hours",
        "machine_load",
        "previous_energy_consumption",
        "energy_consumption",
    ]
    missing = [f for f in required if f not in payload]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    try:
        rec_date = datetime.strptime(str(payload["date"]), "%Y-%m-%d").date()
        rec = EnergyRecord(
            record_date=rec_date,
            production_unit=str(payload["production_unit"]).strip(),
            temperature=float(payload["temperature"]),
            production_output=float(payload["production_output"]),
            operating_hours=float(payload["operating_hours"]),
            machine_load=float(payload["machine_load"]),
            previous_energy_consumption=float(payload["previous_energy_consumption"]),
            energy_consumption=float(payload["energy_consumption"]),
            source="iot_sensor",
        )
        db.session.add(rec)
        db.session.commit()

        df = pd.DataFrame(
            [
                {
                    "Energy_Consumption": rec.energy_consumption,
                    "Production_Output": rec.production_output,
                    "Operating_Hours": rec.operating_hours,
                    "Machine_Load": rec.machine_load,
                    "Temperature": rec.temperature,
                }
            ]
        )
        res = detect_anomalies_in_dataframe(df)[0]
        if res["is_anomaly"]:
            db.session.add(
                AnomalyRecord(
                    energy_record_id=rec.id,
                    anomaly_score=res["anomaly_score"],
                    severity=res["severity"],
                    reason=res["reason"],
                    status="Pending Review",
                )
            )
            db.session.commit()

        return jsonify({"record": rec.to_dict(), "anomaly": res}), 201
    except (TypeError, ValueError) as exc:
        return jsonify({"error": f"Invalid sensor payload: {exc}"}), 400
