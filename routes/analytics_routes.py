"""Production Analysis and Reports (with CSV exports) routes."""

import csv
import io
from datetime import datetime, timezone

import pandas as pd
from flask import Blueprint, Response, render_template, request
from sqlalchemy import func

from database.db import db
from models.anomaly_record import AnomalyRecord
from models.energy_record import EnergyRecord
from models.prediction_result import PredictionResult
from routes.auth_routes import get_current_user, login_required

analytics_bp = Blueprint("analytics", __name__)


def _build_report_dataframe(period: str) -> pd.DataFrame:
    """Aggregate EnergyRecord rows into daily, weekly, or monthly summary DataFrame."""
    records = EnergyRecord.query.order_by(EnergyRecord.record_date.asc()).all()
    if not records:
        return pd.DataFrame(
            columns=[
                "Period",
                "Records",
                "Total_Energy_kWh",
                "Avg_Energy_kWh",
                "Total_Output_Units",
                "Energy_Per_Unit_kWh",
                "Avg_Temperature_C",
                "Avg_Machine_Load_Pct",
                "Anomaly_Count",
            ]
        )

    df = pd.DataFrame(
        [
            {
                "Date": pd.to_datetime(r.record_date),
                "Energy": r.energy_consumption,
                "Output": r.production_output,
                "Temp": r.temperature,
                "Load": r.machine_load,
                "Is_Anomaly": 1 if r.anomaly is not None else 0,
            }
            for r in records
        ]
    )

    if period == "daily":
        df["Period"] = df["Date"].dt.strftime("%Y-%m-%d")
    elif period == "weekly":
        iso = df["Date"].dt.isocalendar()
        df["Period"] = iso["year"].astype(str) + "-W" + iso["week"].astype(str).str.zfill(2)
    else:  # monthly
        df["Period"] = df["Date"].dt.strftime("%Y-%m")

    grouped = (
        df.groupby("Period", as_index=False)
        .agg(
            Records=("Energy", "count"),
            Total_Energy_kWh=("Energy", "sum"),
            Avg_Energy_kWh=("Energy", "mean"),
            Total_Output_Units=("Output", "sum"),
            Avg_Temperature_C=("Temp", "mean"),
            Avg_Machine_Load_Pct=("Load", "mean"),
            Anomaly_Count=("Is_Anomaly", "sum"),
        )
        .sort_values("Period", ascending=False)
    )

    grouped["Energy_Per_Unit_kWh"] = grouped.apply(
        lambda row: round(row["Total_Energy_kWh"] / row["Total_Output_Units"], 3)
        if row["Total_Output_Units"] > 0
        else 0.0,
        axis=1,
    )

    grouped["Total_Energy_kWh"] = grouped["Total_Energy_kWh"].round(2)
    grouped["Avg_Energy_kWh"] = grouped["Avg_Energy_kWh"].round(2)
    grouped["Total_Output_Units"] = grouped["Total_Output_Units"].round(1)
    grouped["Avg_Temperature_C"] = grouped["Avg_Temperature_C"].round(2)
    grouped["Avg_Machine_Load_Pct"] = grouped["Avg_Machine_Load_Pct"].round(2)

    return grouped[
        [
            "Period",
            "Records",
            "Total_Energy_kWh",
            "Avg_Energy_kWh",
            "Total_Output_Units",
            "Energy_Per_Unit_kWh",
            "Avg_Temperature_C",
            "Avg_Machine_Load_Pct",
            "Anomaly_Count",
        ]
    ]


@analytics_bp.route("/production")
@login_required
def production():
    """Production analysis comparing energy consumption against production output."""
    user = get_current_user()
    selected_unit = request.args.get("unit", "").strip()

    unit_rows = (
        db.session.query(
            EnergyRecord.production_unit,
            func.count(EnergyRecord.id).label("records"),
            func.sum(EnergyRecord.energy_consumption).label("total_kwh"),
            func.sum(EnergyRecord.production_output).label("total_output"),
            func.avg(EnergyRecord.machine_load).label("avg_load"),
            func.avg(EnergyRecord.operating_hours).label("avg_hours"),
        )
        .group_by(EnergyRecord.production_unit)
        .order_by(EnergyRecord.production_unit)
        .all()
    )

    unit_summary = []
    for row in unit_rows:
        intensity = (row.total_kwh / row.total_output) if row.total_output and row.total_output > 0 else 0.0
        target = user.efficiency_target or 3.20
        status = "On Target" if intensity <= target else "Above Target"
        unit_summary.append(
            {
                "unit": row.production_unit,
                "records": int(row.records),
                "total_kwh": round(float(row.total_kwh), 2),
                "total_output": round(float(row.total_output), 1),
                "kwh_per_unit": round(float(intensity), 3),
                "avg_load": round(float(row.avg_load), 1),
                "avg_hours": round(float(row.avg_hours), 1),
                "status": status,
            }
        )

    total_kwh = sum(u["total_kwh"] for u in unit_summary)
    total_output = sum(u["total_output"] for u in unit_summary)
    overall_intensity = (total_kwh / total_output) if total_output > 0 else 0.0
    best_unit = min(unit_summary, key=lambda u: u["kwh_per_unit"]) if unit_summary else None
    highest_unit = max(unit_summary, key=lambda u: u["kwh_per_unit"]) if unit_summary else None

    units = [u["unit"] for u in unit_summary]
    return render_template(
        "production.html",
        user=user,
        unit_summary=unit_summary,
        total_kwh=total_kwh,
        total_output=total_output,
        overall_intensity=overall_intensity,
        best_unit=best_unit,
        highest_unit=highest_unit,
        units=units,
        selected_unit=selected_unit,
    )


@analytics_bp.route("/reports")
@login_required
def reports():
    """Generate daily, weekly, and monthly energy, prediction, and anomaly reports."""
    user = get_current_user()
    period = request.args.get("period", "monthly").strip().lower()
    if period not in {"daily", "weekly", "monthly"}:
        period = "monthly"

    df = _build_report_dataframe(period)
    rows = df.head(60).to_dict(orient="records")

    total_kwh = db.session.query(func.sum(EnergyRecord.energy_consumption)).scalar() or 0.0
    total_output = db.session.query(func.sum(EnergyRecord.production_output)).scalar() or 0.0
    est_cost = total_kwh * (user.tariff_rate or 8.50)

    pred_count = db.session.query(func.count(PredictionResult.id)).scalar() or 0
    avg_pred_kwh = db.session.query(func.avg(PredictionResult.predicted_energy)).scalar() or 0.0
    recent_predictions = (
        PredictionResult.query.order_by(PredictionResult.created_at.desc()).limit(5).all()
    )

    anom_total = db.session.query(func.count(AnomalyRecord.id)).scalar() or 0
    anom_pending = AnomalyRecord.query.filter_by(status="Pending Review").count()
    anom_high = AnomalyRecord.query.filter_by(severity="High").count()
    anom_reviewed = AnomalyRecord.query.filter_by(status="Reviewed").count()

    return render_template(
        "reports.html",
        user=user,
        period=period,
        report_rows=rows,
        total_kwh=total_kwh,
        total_output=total_output,
        est_cost=est_cost,
        pred_count=pred_count,
        avg_pred_kwh=avg_pred_kwh,
        recent_predictions=recent_predictions,
        anom_total=anom_total,
        anom_pending=anom_pending,
        anom_high=anom_high,
        anom_reviewed=anom_reviewed,
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    )


@analytics_bp.route("/reports/export/<period>")
@login_required
def export_report_csv(period: str):
    """Export daily, weekly, or monthly energy summary report as CSV."""
    period = period.lower().strip()
    if period not in {"daily", "weekly", "monthly"}:
        period = "monthly"

    df = _build_report_dataframe(period)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(list(df.columns))
    for row in df.itertuples(index=False):
        writer.writerow(list(row))

    filename = f"indusmart_{period}_energy_report_{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
