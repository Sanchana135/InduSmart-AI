"""EnergyRecord model storing simulated, uploaded, or future IoT readings."""

from datetime import datetime, timezone

from database.db import db


class EnergyRecord(db.Model):
    __tablename__ = "energy_records"

    id = db.Column(db.Integer, primary_key=True)
    record_date = db.Column(db.Date, nullable=False, index=True)
    production_unit = db.Column(db.String(100), nullable=False, index=True)

    temperature = db.Column(db.Float, nullable=False)                  # °C
    production_output = db.Column(db.Float, nullable=False)            # units
    operating_hours = db.Column(db.Float, nullable=False)              # hours
    machine_load = db.Column(db.Float, nullable=False)                 # %
    previous_energy_consumption = db.Column(db.Float, nullable=False)  # kWh
    energy_consumption = db.Column(db.Float, nullable=False)           # kWh

    # Flag for IoT-ready ingestion tracking: 'simulated', 'csv_upload', 'iot_sensor'
    source = db.Column(db.String(40), default="simulated", nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    anomaly = db.relationship(
        "AnomalyRecord",
        backref="energy_record",
        uselist=False,
        cascade="all, delete-orphan",
    )

    @property
    def energy_per_unit(self) -> float:
        if self.production_output and self.production_output > 0:
            return round(self.energy_consumption / self.production_output, 3)
        return 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "date": self.record_date.isoformat(),
            "production_unit": self.production_unit,
            "temperature": round(self.temperature, 2),
            "production_output": round(self.production_output, 1),
            "operating_hours": round(self.operating_hours, 2),
            "machine_load": round(self.machine_load, 2),
            "previous_energy_consumption": round(self.previous_energy_consumption, 2),
            "energy_consumption": round(self.energy_consumption, 2),
            "energy_per_unit": self.energy_per_unit,
            "source": self.source,
            "is_anomaly": bool(self.anomaly is not None),
        }
