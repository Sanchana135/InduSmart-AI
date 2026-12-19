"""Landing page, main dashboard, and settings/profile routes."""

from datetime import timedelta

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from sqlalchemy import func

from database.db import db
from ml.predictor import load_model_metrics
from models.anomaly_record import AnomalyRecord
from models.energy_record import EnergyRecord
from models.prediction_result import PredictionResult
from models.recommendation import Recommendation
from routes.auth_routes import get_current_user, login_required

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def landing():
    """Public landing page with live summary counts from the database."""
    total_records = db.session.query(func.count(EnergyRecord.id)).scalar() or 0
    total_units = db.session.query(func.count(func.distinct(EnergyRecord.production_unit))).scalar() or 0
    total_anomalies = db.session.query(func.count(AnomalyRecord.id)).scalar() or 0
    try:
        metrics = load_model_metrics()
        r2_score = metrics.get("prediction_model", {}).get("r2", 0.0)
    except Exception:
        r2_score = None

    return render_template(
        "landing.html",
        total_records=total_records,
        total_units=total_units,
        total_anomalies=total_anomalies,
        r2_score=r2_score,
        user=get_current_user(),
    )


@main_bp.route("/dashboard")
@login_required
def dashboard():
    """Main authenticated industrial energy dashboard (100% DB-driven metrics)."""
    user = get_current_user()

    total_energy = db.session.query(func.sum(EnergyRecord.energy_consumption)).scalar() or 0.0
    avg_energy = db.session.query(func.avg(EnergyRecord.energy_consumption)).scalar() or 0.0
    total_output = db.session.query(func.sum(EnergyRecord.production_output)).scalar() or 0.0
    total_records = db.session.query(func.count(EnergyRecord.id)).scalar() or 0

    avg_intensity = (total_energy / total_output) if total_output > 0 else 0.0
    # Compute an indicative efficiency score relative to the user's configured target
    target = user.efficiency_target or 3.20
    if avg_intensity > 0:
        efficiency_pct = max(0.0, min(100.0, (target / avg_intensity) * 100.0))
    else:
        efficiency_pct = 0.0

    # Latest 30 days consumption vs previous 30 days trend
    max_date = db.session.query(func.max(EnergyRecord.record_date)).scalar()
    recent_30_kwh = 0.0
    prev_30_kwh = 0.0
    if max_date:
        d30 = max_date - timedelta(days=29)
        d60 = max_date - timedelta(days=59)
        recent_30_kwh = (
            db.session.query(func.sum(EnergyRecord.energy_consumption))
            .filter(EnergyRecord.record_date >= d30)
            .scalar()
            or 0.0
        )
        prev_30_kwh = (
            db.session.query(func.sum(EnergyRecord.energy_consumption))
            .filter(EnergyRecord.record_date >= d60, EnergyRecord.record_date < d30)
            .scalar()
            or 0.0
        )
    trend_pct = (
        ((recent_30_kwh - prev_30_kwh) / prev_30_kwh) * 100.0 if prev_30_kwh > 0 else 0.0
    )

    # Latest predicted energy consumption across recent predictions
    latest_preds = (
        PredictionResult.query.order_by(PredictionResult.created_at.desc()).limit(5).all()
    )
    if latest_preds:
        predicted_next_total = sum(p.predicted_energy for p in latest_preds)
        predicted_avg = predicted_next_total / len(latest_preds)
    else:
        predicted_next_total = 0.0
        predicted_avg = 0.0

    # Abnormal usage alerts
    pending_anomalies = AnomalyRecord.query.filter_by(status="Pending Review").count()
    total_anomalies = AnomalyRecord.query.count()
    recent_anomalies = (
        AnomalyRecord.query.join(EnergyRecord)
        .order_by(EnergyRecord.record_date.desc(), AnomalyRecord.anomaly_score.asc())
        .limit(5)
        .all()
    )

    # Recommendations
    recommendations = (
        Recommendation.query.filter_by(status="Active")
        .order_by(
            db.case(
                (Recommendation.priority == "High", 1),
                (Recommendation.priority == "Medium", 2),
                else_=3,
            )
        )
        .limit(4)
        .all()
    )

    # Recent activity feed (latest energy records + latest predictions combined)
    recent_records = (
        EnergyRecord.query.order_by(EnergyRecord.record_date.desc(), EnergyRecord.id.desc())
        .limit(6)
        .all()
    )

    metrics = load_model_metrics()
    return render_template(
        "dashboard.html",
        user=user,
        total_energy=total_energy,
        avg_energy=avg_energy,
        recent_30_kwh=recent_30_kwh,
        trend_pct=trend_pct,
        total_output=total_output,
        total_records=total_records,
        avg_intensity=avg_intensity,
        efficiency_pct=efficiency_pct,
        predicted_next_total=predicted_next_total,
        predicted_avg=predicted_avg,
        pending_anomalies=pending_anomalies,
        total_anomalies=total_anomalies,
        recent_anomalies=recent_anomalies,
        recommendations=recommendations,
        recent_records=recent_records,
        model_metrics=metrics,
    )


@main_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    """User profile and application configuration page."""
    user = get_current_user()

    if request.method == "POST":
        action = request.form.get("action", "profile")

        if action == "profile":
            full_name = request.form.get("full_name", "").strip()
            organization = request.form.get("organization", "").strip()
            department = request.form.get("department", "").strip()
            role = request.form.get("role", "").strip()

            if len(full_name) < 2:
                flash("Full name must be at least 2 characters.", "danger")
            else:
                user.full_name = full_name
                user.organization = organization or user.organization
                user.department = department or user.department
                user.role = role or user.role
                session["user_name"] = user.full_name
                db.session.commit()
                flash("Profile details updated successfully.", "success")

        elif action == "preferences":
            try:
                tariff = float(request.form.get("tariff_rate", user.tariff_rate))
                eff_target = float(request.form.get("efficiency_target", user.efficiency_target))
                if tariff < 0 or tariff > 500:
                    raise ValueError("Tariff rate must be between 0 and 500.")
                if eff_target <= 0 or eff_target > 100:
                    raise ValueError("Efficiency target must be between 0.1 and 100 kWh/unit.")

                user.currency_symbol = request.form.get("currency_symbol", "$").strip()[:4] or "$"
                user.energy_unit = request.form.get("energy_unit", "kWh").strip()[:10] or "kWh"
                user.tariff_rate = round(tariff, 2)
                user.efficiency_target = round(eff_target, 2)
                user.alerts_enabled = request.form.get("alerts_enabled") == "on"
                db.session.commit()
                flash("Application settings saved.", "success")
            except ValueError as exc:
                flash(str(exc), "danger")

        elif action == "password":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")
            if not user.check_password(current_pw):
                flash("Current password is incorrect.", "danger")
            elif len(new_pw) < 8:
                flash("New password must be at least 8 characters.", "danger")
            elif new_pw != confirm_pw:
                flash("New passwords do not match.", "danger")
            else:
                user.set_password(new_pw)
                db.session.commit()
                flash("Password updated successfully.", "success")

        return redirect(url_for("main.settings"))

    return render_template("settings.html", user=user)
