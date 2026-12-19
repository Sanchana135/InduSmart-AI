"""User account model with secure password hashing."""

from datetime import datetime, timezone
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import db


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(50), default="Energy Analyst", nullable=False)
    organization = db.Column(db.String(150), default="InduSmart Demo Plant", nullable=False)
    department = db.Column(db.String(100), default="Operations", nullable=False)

    # User-configurable application preferences
    energy_unit = db.Column(db.String(20), default="kWh", nullable=False)
    tariff_rate = db.Column(db.Float, default=8.50, nullable=False)
    currency_symbol = db.Column(db.String(8), default="$", nullable=False)
    efficiency_target = db.Column(db.Float, default=3.20, nullable=False)
    alerts_enabled = db.Column(db.Boolean, default=True, nullable=False)

    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    last_login = db.Column(db.DateTime, nullable=True)

    predictions = db.relationship("PredictionResult", backref="user", lazy="dynamic")

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "role": self.role,
            "organization": self.organization,
            "department": self.department,
            "energy_unit": self.energy_unit,
            "tariff_rate": self.tariff_rate,
            "currency_symbol": self.currency_symbol,
            "efficiency_target": self.efficiency_target,
            "alerts_enabled": self.alerts_enabled,
        }
