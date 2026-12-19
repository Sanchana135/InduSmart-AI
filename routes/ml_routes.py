"""Machine learning routes: Predictions, Anomaly Detection, and Recommendations."""

from datetime import datetime, timezone

import pandas as pd
from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import func

from config import Config
from database.db import db
from ml.anomaly_detector import detect_anomalies_in_dataframe, reload_anomaly_artifacts
from ml.predictor import (
    load_model_metrics,
    predict_energy,
    reload_prediction_artifacts,
)
from ml.recommender import generate_recommendations
from ml.train_models import train_and_save_models
from models.anomaly_record import AnomalyRecord
from models.energy_record import EnergyRecord
from models.prediction_result import PredictionResult
from models.recommendation import Recommendation
from routes.auth_routes import get_current_user, login_required

ml_bp = Blueprint("ml", __name__)


@ml_bp.route("/predictions", methods=["GET", "POST"])
@login_required
def predictions():
    """Interactive Random Forest energy consumption forecasting page."""
    user = get_current_user()
    latest_result = None
    form_values = {
        "production_unit": "Assembly Line A",
        "target_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "Temperature": 26.5,
        "Production_Output": 450,
        "Operating_Hours": 16.0,
        "Machine_Load": 75.0,
        "Previous_Energy_Consumption": 2050.0,
    }

    if request.method == "POST":
        action = request.form.get("action", "predict")

        if action == "retrain":
            try:
                train_and_save_models()
                reload_prediction_artifacts()
                reload_anomaly_artifacts()
                flash("ML models retrained successfully from the current dataset.", "success")
            except Exception as exc:
                flash(f"Model retraining failed: {exc}", "danger")
            return redirect(url_for("ml.predictions"))

        unit = request.form.get("production_unit", "Assembly Line A").strip()
        target_date_str = request.form.get("target_date", "").strip()
        raw_inputs = {
            "Production_Unit": unit,
            "Temperature": request.form.get("Temperature"),
            "Production_Output": request.form.get("Production_Output"),
            "Operating_Hours": request.form.get("Operating_Hours"),
            "Machine_Load": request.form.get("Machine_Load"),
            "Previous_Energy_Consumption": request.form.get("Previous_Energy_Consumption"),
        }
        form_values = {"production_unit": unit, "target_date": target_date_str, **raw_inputs}

        try:
            latest_result = predict_energy(raw_inputs)
            parsed_target = None
            if target_date_str:
                try:
                    parsed_target = datetime.strptime(target_date_str, "%Y-%m-%d").date()
                except ValueError:
                    parsed_target = None

            saved = PredictionResult(
                user_id=user.id,
                production_unit=unit,
                target_date=parsed_target,
                temperature=latest_result["inputs"]["Temperature"],
                production_output=latest_result["inputs"]["Production_Output"],
                operating_hours=latest_result["inputs"]["Operating_Hours"],
                machine_load=latest_result["inputs"]["Machine_Load"],
                previous_energy_consumption=latest_result["inputs"]["Previous_Energy_Consumption"],
                predicted_energy=latest_result["predicted_kwh"],
                range_low=latest_result["range_low_kwh"],
                range_high=latest_result["range_high_kwh"],
                model_version=latest_result["model_version"],
            )
            db.session.add(saved)
            db.session.commit()
            flash(
                f"Predicted energy consumption: {latest_result['predicted_kwh']:,.2f} kWh "
                f"(saved to history).",
                "success",
            )
        except ValueError as exc:
            flash(f"Input validation error: {exc}", "danger")
        except Exception as exc:
            flash(f"Prediction error: {exc}", "danger")

    metrics = load_model_metrics()
    history = (
        PredictionResult.query.order_by(PredictionResult.created_at.desc(), PredictionResult.id.desc())
        .limit(20)
        .all()
    )
    units = [
        r[0]
        for r in db.session.query(EnergyRecord.production_unit)
        .distinct()
        .order_by(EnergyRecord.production_unit)
        .all()
    ] or Config.PRODUCTION_UNITS

    return render_template(
        "predictions.html",
        user=user,
        form_values=form_values,
        latest_result=latest_result,
        metrics=metrics,
        history=history,
        units=units,
    )


@ml_bp.route("/anomalies")
@login_required
def anomalies():
    """Display Isolation Forest detected anomalies with review workflow."""
    user = get_current_user()
    status_filter = request.args.get("status", "").strip()
    severity_filter = request.args.get("severity", "").strip()
    unit_filter = request.args.get("unit", "").strip()

    query = AnomalyRecord.query.join(EnergyRecord)

    if status_filter:
        query = query.filter(AnomalyRecord.status == status_filter)
    if severity_filter:
        query = query.filter(AnomalyRecord.severity == severity_filter)
    if unit_filter:
        query = query.filter(EnergyRecord.production_unit == unit_filter)

    anomaly_rows = (
        query.order_by(
            db.case(
                (AnomalyRecord.status == "Pending Review", 1),
                (AnomalyRecord.status == "Reviewed", 2),
                else_=3,
            ),
            EnergyRecord.record_date.desc(),
        )
        .limit(150)
        .all()
    )

    total_records = db.session.query(func.count(EnergyRecord.id)).scalar() or 0
    total_anomalies = db.session.query(func.count(AnomalyRecord.id)).scalar() or 0
    normal_records = max(0, total_records - total_anomalies)
    pending_count = AnomalyRecord.query.filter_by(status="Pending Review").count()
    reviewed_count = AnomalyRecord.query.filter_by(status="Reviewed").count()
    false_pos_count = AnomalyRecord.query.filter_by(status="False Positive").count()
    high_severity_count = AnomalyRecord.query.filter_by(severity="High").count()

    units = [
        r[0]
        for r in db.session.query(EnergyRecord.production_unit)
        .distinct()
        .order_by(EnergyRecord.production_unit)
        .all()
    ]

    metrics = load_model_metrics()
    return render_template(
        "anomalies.html",
        user=user,
        anomalies=anomaly_rows,
        total_records=total_records,
        total_anomalies=total_anomalies,
        normal_records=normal_records,
        pending_count=pending_count,
        reviewed_count=reviewed_count,
        false_pos_count=false_pos_count,
        high_severity_count=high_severity_count,
        status_filter=status_filter,
        severity_filter=severity_filter,
        unit_filter=unit_filter,
        units=units,
        metrics=metrics,
    )


@ml_bp.route("/anomalies/rescan", methods=["POST"])
@login_required
def rescan_anomalies():
    """Run Isolation Forest across any EnergyRecords not yet evaluated."""
    records = EnergyRecord.query.all()
    if not records:
        flash("No energy records found to scan.", "warning")
        return redirect(url_for("ml.anomalies"))

    df = pd.DataFrame(
        [
            {
                "Energy_Consumption": r.energy_consumption,
                "Production_Output": r.production_output,
                "Operating_Hours": r.operating_hours,
                "Machine_Load": r.machine_load,
                "Temperature": r.temperature,
            }
            for r in records
        ]
    )

    results = detect_anomalies_in_dataframe(df)
    existing_ids = {a.energy_record_id for a in AnomalyRecord.query.with_entities(AnomalyRecord.energy_record_id).all()}

    added = 0
    for rec, res in zip(records, results):
        if res["is_anomaly"] and rec.id not in existing_ids:
            db.session.add(
                AnomalyRecord(
                    energy_record_id=rec.id,
                    anomaly_score=res["anomaly_score"],
                    severity=res["severity"],
                    reason=res["reason"],
                    status="Pending Review",
                )
            )
            added += 1

    db.session.commit()
    flash(
        f"Anomaly scan completed across {len(records)} records. Newly flagged: {added}.",
        "success",
    )
    return redirect(url_for("ml.anomalies"))


@ml_bp.route("/anomalies/<int:anomaly_id>/review", methods=["POST"])
@login_required
def review_anomaly(anomaly_id: int):
    """Update status and operator review notes for an anomaly record."""
    user = get_current_user()
    anomaly = db.session.get(AnomalyRecord, anomaly_id)
    if anomaly is None:
        flash("Anomaly record not found.", "danger")
        return redirect(url_for("ml.anomalies"))

    new_status = request.form.get("status", "Reviewed").strip()
    if new_status not in {"Pending Review", "Reviewed", "False Positive"}:
        new_status = "Reviewed"

    anomaly.status = new_status
    anomaly.review_notes = request.form.get("review_notes", "").strip()
    anomaly.reviewed_by = user.id
    anomaly.reviewed_at = datetime.now(timezone.utc)
    db.session.commit()

    flash(f"Anomaly #{anomaly.id} updated to '{new_status}'.", "success")
    return redirect(url_for("ml.anomalies"))


@ml_bp.route("/recommendations")
@login_required
def recommendations():
    """Display data-driven energy-saving recommendations."""
    user = get_current_user()
    status_filter = request.args.get("status", "").strip()
    query = Recommendation.query
    if status_filter:
        query = query.filter_by(status=status_filter)

    recs = (
        query.order_by(
            db.case(
                (Recommendation.status == "Active", 1),
                (Recommendation.status == "Acknowledged", 2),
                else_=3,
            ),
            db.case(
                (Recommendation.priority == "High", 1),
                (Recommendation.priority == "Medium", 2),
                else_=3,
            ),
            Recommendation.created_at.desc(),
        )
        .all()
    )

    active_count = Recommendation.query.filter_by(status="Active").count()
    ack_count = Recommendation.query.filter_by(status="Acknowledged").count()
    high_count = Recommendation.query.filter_by(priority="High", status="Active").count()

    return render_template(
        "recommendations.html",
        user=user,
        recommendations=recs,
        active_count=active_count,
        ack_count=ack_count,
        high_count=high_count,
        status_filter=status_filter,
    )


@ml_bp.route("/recommendations/refresh", methods=["POST"])
@login_required
def refresh_recommendations():
    """Re-analyze database records and regenerate active recommendations."""
    user = get_current_user()
    created = generate_recommendations(db.session, efficiency_target=user.efficiency_target or 3.20)
    flash(f"Generated {len(created)} updated data-driven recommendation(s).", "success")
    return redirect(url_for("ml.recommendations"))


@ml_bp.route("/recommendations/<int:rec_id>/status", methods=["POST"])
@login_required
def update_recommendation_status(rec_id: int):
    rec = db.session.get(Recommendation, rec_id)
    if rec is None:
        flash("Recommendation not found.", "danger")
        return redirect(url_for("ml.recommendations"))

    new_status = request.form.get("status", "Acknowledged").strip()
    if new_status in {"Active", "Acknowledged", "Dismissed"}:
        rec.status = new_status
        db.session.commit()
        flash(f"Recommendation marked as '{new_status}'.", "success")
    return redirect(url_for("ml.recommendations"))
