"""Recommendation model storing data-driven energy-saving suggestions."""

from datetime import datetime, timezone

from database.db import db


class Recommendation(db.Model):
    __tablename__ = "recommendations"

    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(60), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, nullable=False)
    priority = db.Column(db.String(20), default="Medium", nullable=False)  # High / Medium / Low
    related_unit = db.Column(db.String(100), default="All Units", nullable=False)
    data_basis = db.Column(db.String(220), nullable=True)
    status = db.Column(db.String(30), default="Active", nullable=False)  # Active / Acknowledged / Dismissed
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "category": self.category,
            "title": self.title,
            "description": self.description,
            "priority": self.priority,
            "related_unit": self.related_unit,
            "data_basis": self.data_basis or "",
            "status": self.status,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M"),
        }
