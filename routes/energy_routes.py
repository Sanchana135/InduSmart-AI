"""Energy Monitoring module routes: filtering, historical view, and CSV upload."""

import io
from datetime import datetime

import pandas as pd
from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from sqlalchemy import func

from config import Config
from database.db import db
from ml.anomaly_detector import detect_anomalies_in_dataframe
from models.anomaly_record import AnomalyRecord
from models.energy_record import EnergyRecord
from routes.auth_routes import get_current_user, login_required

energy_bp = Blueprint("energy", __name__, url_prefix="/monitoring")

REQUIRED_CSV_COLUMNS = [
    "Date",
    "Temperature",
    "Production_Output",
    "Operating_Hours",
    "Machine_Load",
    "Previous_Energy_Consumption",
    "Energy_Consumption",
]


def _allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_EXTENSIONS


@energy_bp.route("/")
@login_required
def monitoring():
    """Display historical electricity consumption with filters and pagination."""
    user = get_current_user()
    selected_unit = request.args.get("unit", "").strip()
    start_date_str = request.args.get("start_date", "").strip()
    end_date_str = request.args.get("end_date", "").strip()
    source_filter = request.args.get("source", "").strip()
    page = max(1, request.args.get("page", 1, type=int))
    per_page = 20

    query = EnergyRecord.query

    if selected_unit:
        query = query.filter(EnergyRecord.production_unit == selected_unit)

    if source_filter:
        query = query.filter(EnergyRecord.source == source_filter)

    if start_date_str:
        try:
            start_dt = datetime.strptime(start_date_str, "%Y-%m-%d").date()
            query = query.filter(EnergyRecord.record_date >= start_dt)
        except ValueError:
            flash("Invalid start date format. Use YYYY-MM-DD.", "warning")

    if end_date_str:
        try:
            end_dt = datetime.strptime(end_date_str, "%Y-%m-%d").date()
            query = query.filter(EnergyRecord.record_date <= end_dt)
        except ValueError:
            flash("Invalid end date format. Use YYYY-MM-DD.", "warning")

    # Summary stats for the filtered selection
    summary = query.with_entities(
        func.count(EnergyRecord.id),
        func.sum(EnergyRecord.energy_consumption),
        func.avg(EnergyRecord.energy_consumption),
        func.max(EnergyRecord.energy_consumption),
        func.min(EnergyRecord.energy_consumption),
    ).first()

    filtered_count = summary[0] or 0
    filtered_total = summary[1] or 0.0
    filtered_avg = summary[2] or 0.0
    filtered_max = summary[3] or 0.0
    filtered_min = summary[4] or 0.0

    pagination = (
        query.order_by(EnergyRecord.record_date.desc(), EnergyRecord.id.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )

    units = [
        r[0]
        for r in db.session.query(EnergyRecord.production_unit)
        .distinct()
        .order_by(EnergyRecord.production_unit)
        .all()
    ]

    return render_template(
        "monitoring.html",
        user=user,
        records=pagination.items,
        pagination=pagination,
        units=units,
        selected_unit=selected_unit,
        start_date=start_date_str,
        end_date=end_date_str,
        source_filter=source_filter,
        filtered_count=filtered_count,
        filtered_total=filtered_total,
        filtered_avg=filtered_avg,
        filtered_max=filtered_max,
        filtered_min=filtered_min,
        required_columns=REQUIRED_CSV_COLUMNS,
    )


@energy_bp.route("/upload", methods=["POST"])
@login_required
def upload_csv():
    """Validate and ingest an uploaded CSV file of industrial energy records."""
    user = get_current_user()
    file = request.files.get("csv_file")
    default_unit = request.form.get("default_unit", "Assembly Line A").strip() or "Assembly Line A"

    if file is None or file.filename == "":
        flash("Please select a CSV file to upload.", "danger")
        return redirect(url_for("energy.monitoring"))

    if not _allowed_file(file.filename):
        flash("Only .csv files are supported.", "danger")
        return redirect(url_for("energy.monitoring"))

    try:
        raw_bytes = file.read()
        if not raw_bytes:
            flash("The uploaded CSV file is empty.", "danger")
            return redirect(url_for("energy.monitoring"))

        df = pd.read_csv(io.BytesIO(raw_bytes))
    except Exception as exc:
        flash(f"Could not read CSV file: {exc}", "danger")
        return redirect(url_for("energy.monitoring"))

    # Normalize whitespace in headers
    df.columns = [str(c).strip() for c in df.columns]

    missing_cols = [col for col in REQUIRED_CSV_COLUMNS if col not in df.columns]
    if missing_cols:
        flash(
            f"CSV is missing required column(s): {', '.join(missing_cols)}. "
            "Download the sample CSV template for the expected format.",
            "danger",
        )
        return redirect(url_for("energy.monitoring"))

    if "Production_Unit" not in df.columns:
        df["Production_Unit"] = default_unit

    if len(df) == 0:
        flash("CSV file contains headers but no data rows.", "danger")
        return redirect(url_for("energy.monitoring"))

    if len(df) > 5000:
        flash("Maximum 5,000 rows per upload. Please split larger files.", "danger")
        return redirect(url_for("energy.monitoring"))

    valid_rows = []
    skipped = 0
    for _, row in df.iterrows():
        try:
            parsed_date = pd.to_datetime(row["Date"]).date()
            temp = float(row["Temperature"])
            output = float(row["Production_Output"])
            hours = float(row["Operating_Hours"])
            load = float(row["Machine_Load"])
            prev_e = float(row["Previous_Energy_Consumption"])
            energy = float(row["Energy_Consumption"])
            unit = str(row["Production_Unit"]).strip() or default_unit

            if output <= 0 or energy <= 0 or not (0 < hours <= 24) or not (0 <= load <= 100):
                skipped += 1
                continue

            valid_rows.append(
                {
                    "Date": parsed_date,
                    "Production_Unit": unit,
                    "Temperature": temp,
                    "Production_Output": output,
                    "Operating_Hours": hours,
                    "Machine_Load": load,
                    "Previous_Energy_Consumption": prev_e,
                    "Energy_Consumption": energy,
                }
            )
        except (TypeError, ValueError):
            skipped += 1

    if not valid_rows:
        flash("No valid rows found in CSV after validation. Check numeric values and date formats.", "danger")
        return redirect(url_for("energy.monitoring"))

    inserted_records = []
    for item in valid_rows:
        rec = EnergyRecord(
            record_date=item["Date"],
            production_unit=item["Production_Unit"],
            temperature=item["Temperature"],
            production_output=item["Production_Output"],
            operating_hours=item["Operating_Hours"],
            machine_load=item["Machine_Load"],
            previous_energy_consumption=item["Previous_Energy_Consumption"],
            energy_consumption=item["Energy_Consumption"],
            source="csv_upload",
            uploaded_by=user.id,
        )
        db.session.add(rec)
        inserted_records.append(rec)

    db.session.commit()

    # Automatically run Isolation Forest anomaly detection on newly uploaded records
    valid_df = pd.DataFrame(valid_rows)
    anomaly_results = detect_anomalies_in_dataframe(valid_df)
    flagged_count = 0
    for rec, res in zip(inserted_records, anomaly_results):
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
            flagged_count += 1
    db.session.commit()

    msg = f"Uploaded {len(inserted_records)} record(s) successfully."
    if skipped:
        msg += f" Skipped {skipped} invalid row(s)."
    if flagged_count:
        msg += f" Isolation Forest flagged {flagged_count} potential anomaly record(s) for review."
    flash(msg, "success")
    return redirect(url_for("energy.monitoring", source="csv_upload"))


@energy_bp.route("/sample-csv")
@login_required
def download_sample_csv():
    """Download a sample CSV template for testing CSV upload."""
    return send_file(
        Config.SAMPLE_UPLOAD_PATH,
        as_attachment=True,
        download_name="indusmart_sample_energy_data.csv",
        mimetype="text/csv",
    )
