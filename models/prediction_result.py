"""PredictionResult model storing Random Forest energy consumption forecasts."""

from datetime import datetime, timezone

from database.db import db


class PredictionResult(db.Model):
    __tablename__ = "prediction_results"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    production_unit = db.Column(db.String(100), default="All Units", nullable=False)
    target_date = db.Column(db.Date, nullable=True)

    temperature = db.Column(db.Float, nullable=False)
    production_output = db.Column(db.Float, nullable=False)
    operating_hours = db.Column(db.Float, nullable=False)
    machine_load = db.Column(db.Float, nullable=False)
    previous_energy_consumption = db.Column(db.Float, nullable=False)

    predicted_energy = db.Column(db.Float, nullable=False)
    range_low = db.Column(db.Float, nullable=True)
    range_high = db.Column(db.Float, nullable=True)
    model_version = db.Column(db.String(40), default="RF-v1.0", nullable=False)

    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "production_unit": self.production_unit,
            "target_date": self.target_date.isoformat() if self.target_date else None,
            "temperature": self.temperature,
            "production_output": self.production_output,
            "operating_hours": self.operating_hours,
            "machine_load": self.machine_load,
            "previous_energy_consumption": self.previous_energy_consumption,
            "predicted_energy": round(self.predicted_energy, 2),
            "range_low": round(self.range_low, 2) if self.range_low is not None else None,
            "range_high": round(self.range_high, 2) if self.range_high is not None else None,
            "model_version": self.model_version,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M"),
        }
