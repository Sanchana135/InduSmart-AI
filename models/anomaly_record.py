"""AnomalyRecord model storing Isolation Forest anomaly flags and review notes."""

from datetime import datetime, timezone

from database.db import db


class AnomalyRecord(db.Model):
    __tablename__ = "anomaly_records"

    id = db.Column(db.Integer, primary_key=True)
    energy_record_id = db.Column(
        db.Integer,
        db.ForeignKey("energy_records.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    anomaly_score = db.Column(db.Float, nullable=False)
    severity = db.Column(db.String(20), default="Medium", nullable=False)  # Low / Medium / High
    reason = db.Column(db.Text, nullable=False)

    # Review workflow: 'Pending Review', 'Reviewed', 'False Positive'
    status = db.Column(db.String(30), default="Pending Review", nullable=False, index=True)
    review_notes = db.Column(db.Text, nullable=True)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    detected_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    def to_dict(self) -> dict:
        rec = self.energy_record
        return {
            "id": self.id,
            "energy_record_id": self.energy_record_id,
            "date": rec.record_date.isoformat() if rec else None,
            "production_unit": rec.production_unit if rec else None,
            "energy_consumption": round(rec.energy_consumption, 2) if rec else None,
            "production_output": round(rec.production_output, 1) if rec else None,
            "energy_per_unit": rec.energy_per_unit if rec else None,
            "anomaly_score": round(self.anomaly_score, 4),
            "severity": self.severity,
            "reason": self.reason,
            "status": self.status,
            "review_notes": self.review_notes or "",
            "detected_at": self.detected_at.strftime("%Y-%m-%d %H:%M"),
        }
