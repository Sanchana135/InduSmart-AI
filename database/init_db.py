"""Database initialization and realistic demo data seeding helpers."""

import os
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from config import Config
from database.db import db
from dataset.generate_dataset import generate_dataset, save_sample_upload_csv
from ml.anomaly_detector import detect_anomalies_in_dataframe
from ml.predictor import predict_energy
from ml.recommender import generate_recommendations
from ml.train_models import train_and_save_models
from models.anomaly_record import AnomalyRecord
from models.energy_record import EnergyRecord
from models.prediction_result import PredictionResult
from models.recommendation import Recommendation
from models.user import User


def ensure_dataset_and_models() -> None:
    """Guarantee that the simulated CSV dataset and trained ML models exist."""
    os.makedirs(Config.DATASET_DIR, exist_ok=True)
    os.makedirs(Config.ML_MODELS_DIR, exist_ok=True)
    os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)

    if not os.path.exists(Config.DATASET_PATH):
        df = generate_dataset(num_days=260, seed=42)
        df.to_csv(Config.DATASET_PATH, index=False)
        save_sample_upload_csv(df, Config.SAMPLE_UPLOAD_PATH)
    elif not os.path.exists(Config.SAMPLE_UPLOAD_PATH):
        df = pd.read_csv(Config.DATASET_PATH)
        save_sample_upload_csv(df, Config.SAMPLE_UPLOAD_PATH)

    if not (
        os.path.exists(Config.PREDICTION_MODEL_PATH)
        and os.path.exists(Config.ANOMALY_MODEL_PATH)
        and os.path.exists(Config.ANOMALY_SCALER_PATH)
        and os.path.exists(Config.METRICS_PATH)
    ):
        train_and_save_models(Config.DATASET_PATH)


def seed_database(force_demo_data: bool = True) -> None:
    """Create tables and seed initial demo account, energy records, anomalies, predictions, and recommendations."""
    os.makedirs(Config.DATABASE_DIR, exist_ok=True)
    db.create_all()

    if not force_demo_data:
        return

    ensure_dataset_and_models()

    # 1. Seed default demo user for easy student/reviewer exploration
    demo_user = User.query.filter_by(email="admin@indusmart.ai").first()
    if demo_user is None:
        demo_user = User(
            full_name="InduSmart Demo Engineer",
            email="admin@indusmart.ai",
            role="Plant Energy Manager",
            organization="InduSmart Demo Facility",
            department="Energy & Process Optimization",
        )
        demo_user.set_password("InduSmart@2026")
        db.session.add(demo_user)
        db.session.commit()

    # 2. Seed simulated EnergyRecords if table is empty
    if EnergyRecord.query.count() == 0:
        df = pd.read_csv(Config.DATASET_PATH)
        records_to_insert = []

        for _, row in df.iterrows():
            parsed_date = datetime.strptime(str(row["Date"]), "%Y-%m-%d").date()
            rec = EnergyRecord(
                record_date=parsed_date,
                production_unit=str(row["Production_Unit"]),
                temperature=float(row["Temperature"]),
                production_output=float(row["Production_Output"]),
                operating_hours=float(row["Operating_Hours"]),
                machine_load=float(row["Machine_Load"]),
                previous_energy_consumption=float(row["Previous_Energy_Consumption"]),
                energy_consumption=float(row["Energy_Consumption"]),
                source="simulated",
                uploaded_by=demo_user.id,
            )
            records_to_insert.append(rec)

        db.session.bulk_save_objects(records_to_insert, return_defaults=True)
        db.session.commit()

        # Run Isolation Forest anomaly detection across seeded records
        anomaly_results = detect_anomalies_in_dataframe(df)
        anomalies_to_insert = []
        for rec, res in zip(records_to_insert, anomaly_results):
            if res["is_anomaly"]:
                anomalies_to_insert.append(
                    AnomalyRecord(
                        energy_record_id=rec.id,
                        anomaly_score=res["anomaly_score"],
                        severity=res["severity"],
                        reason=res["reason"],
                        status="Pending Review",
                    )
                )

        if anomalies_to_insert:
            db.session.bulk_save_objects(anomalies_to_insert)
            db.session.commit()

    # 3. Seed a few next-day forecast records using the trained RF model
    if PredictionResult.query.count() == 0:
        latest_date = db.session.query(db.func.max(EnergyRecord.record_date)).scalar()
        if latest_date:
            latest_records = EnergyRecord.query.filter_by(record_date=latest_date).all()
            next_day = latest_date + timedelta(days=1)
            for rec in latest_records:
                pred = predict_energy(
                    {
                        "Production_Unit": rec.production_unit,
                        "Temperature": rec.temperature,
                        "Production_Output": rec.production_output,
                        "Operating_Hours": rec.operating_hours,
                        "Machine_Load": rec.machine_load,
                        "Previous_Energy_Consumption": rec.energy_consumption,
                    }
                )
                db.session.add(
                    PredictionResult(
                        user_id=demo_user.id,
                        production_unit=rec.production_unit,
                        target_date=next_day,
                        temperature=rec.temperature,
                        production_output=rec.production_output,
                        operating_hours=rec.operating_hours,
                        machine_load=rec.machine_load,
                        previous_energy_consumption=rec.energy_consumption,
                        predicted_energy=pred["predicted_kwh"],
                        range_low=pred["range_low_kwh"],
                        range_high=pred["range_high_kwh"],
                        model_version=pred["model_version"],
                    )
                )
            db.session.commit()

    # 4. Seed data-driven recommendations if empty
    if Recommendation.query.count() == 0:
        generate_recommendations(db.session, efficiency_target=Config.DEFAULT_EFFICIENCY_TARGET_KWH_PER_UNIT)
