"""Data-driven AI energy-saving recommendation engine for INDUSMART AI.

All recommendations are generated dynamically from the SQLite records
(simulated or uploaded) and explicitly avoid claiming verified or guaranteed
energy savings.
"""

from sqlalchemy import func

from models.anomaly_record import AnomalyRecord
from models.energy_record import EnergyRecord
from models.recommendation import Recommendation


def generate_recommendations(db_session, efficiency_target: float = 3.20) -> list[Recommendation]:
    """Analyze stored energy records and anomalies to produce practical recommendations."""
    records_count = db_session.query(func.count(EnergyRecord.id)).scalar() or 0
    if records_count == 0:
        return []

    suggestions = []

    # 1. Compare average energy intensity (kWh/unit) across production units
    unit_stats = (
        db_session.query(
            EnergyRecord.production_unit,
            func.avg(EnergyRecord.energy_consumption).label("avg_kwh"),
            func.avg(EnergyRecord.production_output).label("avg_out"),
            func.avg(EnergyRecord.operating_hours).label("avg_hrs"),
            func.avg(EnergyRecord.machine_load).label("avg_load"),
            func.count(EnergyRecord.id).label("cnt"),
        )
        .group_by(EnergyRecord.production_unit)
        .all()
    )

    unit_intensities = []
    for row in unit_stats:
        if row.avg_out and row.avg_out > 0:
            intensity = row.avg_kwh / row.avg_out
            unit_intensities.append(
                {
                    "unit": row.production_unit,
                    "avg_kwh": float(row.avg_kwh),
                    "avg_out": float(row.avg_out),
                    "avg_hrs": float(row.avg_hrs),
                    "avg_load": float(row.avg_load),
                    "intensity": float(intensity),
                    "count": int(row.cnt),
                }
            )

    if len(unit_intensities) >= 2:
        unit_intensities.sort(key=lambda x: x["intensity"], reverse=True)
        highest = unit_intensities[0]
        lowest = unit_intensities[-1]
        suggestions.append(
            {
                "category": "Unit Benchmarking",
                "title": f"Review energy intensity on {highest['unit']}",
                "description": (
                    f"{highest['unit']} averages {highest['intensity']:.2f} kWh per production unit "
                    f"({highest['avg_kwh']:.0f} kWh/day across {highest['count']} records), compared to "
                    f"{lowest['unit']} at {lowest['intensity']:.2f} kWh/unit. "
                    "Inspect process parameters and tooling differences across units. "
                    "Note: Differences may reflect distinct machine types rather than waste."
                ),
                "priority": "High" if highest["intensity"] > efficiency_target else "Medium",
                "related_unit": highest["unit"],
                "data_basis": f"Unit avg: {highest['intensity']:.2f} kWh/unit vs target {efficiency_target:.2f} kWh/unit",
            }
        )

    # 2. Check recurring anomalies per unit
    anom_unit_counts = (
        db_session.query(
            EnergyRecord.production_unit,
            func.count(AnomalyRecord.id).label("anom_cnt"),
        )
        .join(EnergyRecord, AnomalyRecord.energy_record_id == EnergyRecord.id)
        .filter(AnomalyRecord.status == "Pending Review")
        .group_by(EnergyRecord.production_unit)
        .order_by(func.count(AnomalyRecord.id).desc())
        .all()
    )

    if anom_unit_counts:
        top_unit, top_cnt = anom_unit_counts[0]
        total_pending = sum(c for _, c in anom_unit_counts)
        suggestions.append(
            {
                "category": "Anomaly Monitoring",
                "title": f"Investigate recurring abnormal usage in {top_unit}",
                "description": (
                    f"There are {total_pending} unreviewed abnormal energy records overall, with "
                    f"{top_cnt} occurring in {top_unit}. Check for idle equipment running, sensor drift, "
                    "unexpected spikes, or deferred maintenance. Data review is required to confirm root cause."
                ),
                "priority": "High" if total_pending >= 10 else "Medium",
                "related_unit": top_unit,
                "data_basis": f"{top_cnt} pending anomalies in {top_unit} ({total_pending} total pending)",
            }
        )

    # 3. Check high operating hours combined with lower machine load
    low_load_long_hrs = (
        db_session.query(
            EnergyRecord.production_unit,
            func.count(EnergyRecord.id).label("cnt"),
            func.avg(EnergyRecord.operating_hours).label("avg_h"),
            func.avg(EnergyRecord.machine_load).label("avg_l"),
        )
        .filter(EnergyRecord.operating_hours >= 18.0, EnergyRecord.machine_load <= 65.0)
        .group_by(EnergyRecord.production_unit)
        .order_by(func.count(EnergyRecord.id).desc())
        .first()
    )

    if low_load_long_hrs and low_load_long_hrs.cnt >= 3:
        suggestions.append(
            {
                "category": "Scheduling & Runtime",
                "title": f"Check extended low-load runtime on {low_load_long_hrs.production_unit}",
                "description": (
                    f"{low_load_long_hrs.cnt} records show {low_load_long_hrs.production_unit} running "
                    f"an average of {low_load_long_hrs.avg_h:.1f} hours/day at only "
                    f"{low_load_long_hrs.avg_l:.1f}% average machine load. Consider reviewing batch "
                    "scheduling or standby shutdown procedures after operational verification."
                ),
                "priority": "Medium",
                "related_unit": low_load_long_hrs.production_unit,
                "data_basis": f"{low_load_long_hrs.cnt} records with ≥18h runtime and ≤65% load",
            }
        )

    # 4. Temperature sensitivity review (HVAC & high-temp days)
    high_temp_avg = (
        db_session.query(func.avg(EnergyRecord.energy_consumption))
        .filter(EnergyRecord.temperature >= 30.0)
        .scalar()
    )
    mild_temp_avg = (
        db_session.query(func.avg(EnergyRecord.energy_consumption))
        .filter(EnergyRecord.temperature.between(18.0, 26.0))
        .scalar()
    )

    if high_temp_avg and mild_temp_avg and high_temp_avg > mild_temp_avg * 1.04:
        diff_pct = ((high_temp_avg - mild_temp_avg) / mild_temp_avg) * 100.0
        suggestions.append(
            {
                "category": "Thermal & Load Planning",
                "title": "Consider scheduling high-energy operations on cooler periods",
                "description": (
                    f"Observed consumption averages {high_temp_avg:.0f} kWh on warm days (≥30 °C) "
                    f"versus {mild_temp_avg:.0f} kWh on mild days (18–26 °C), a {diff_pct:.1f}% observed difference. "
                    "Where production schedules allow, shifting energy-intensive jobs away from peak heat "
                    "hours and inspecting HVAC setpoints may help manage demand."
                ),
                "priority": "Medium",
                "related_unit": "HVAC & Utilities",
                "data_basis": f"≥30 °C avg: {high_temp_avg:.0f} kWh vs 18–26 °C avg: {mild_temp_avg:.0f} kWh",
            }
        )

    # 5. Peak consumption days review
    overall_avg = db_session.query(func.avg(EnergyRecord.energy_consumption)).scalar() or 0
    peak_threshold = overall_avg * 1.35
    peak_count = (
        db_session.query(func.count(EnergyRecord.id))
        .filter(EnergyRecord.energy_consumption >= peak_threshold)
        .scalar()
        or 0
    )

    if peak_count > 0:
        suggestions.append(
            {
                "category": "Peak Demand",
                "title": "Review unusually high daily energy consumption events",
                "description": (
                    f"{peak_count} recorded entries exceed 135% of the overall average "
                    f"({overall_avg:.0f} kWh/day, threshold ≥ {peak_threshold:.0f} kWh). "
                    "Staggering startups of heavy machinery and inspecting peak-load logs can help "
                    "operators identify avoidable surges. Actual savings are not guaranteed without field testing."
                ),
                "priority": "High" if peak_count >= 25 else "Medium",
                "related_unit": "All Units",
                "data_basis": f"{peak_count} records ≥ {peak_threshold:.0f} kWh (135% of mean)",
            }
        )

    # 6. Check high-load stress patterns
    high_load_cnt = (
        db_session.query(func.count(EnergyRecord.id))
        .filter(EnergyRecord.machine_load >= 90.0)
        .scalar()
        or 0
    )
    if high_load_cnt >= 5:
        suggestions.append(
            {
                "category": "Equipment Health",
                "title": "Monitor equipment operating near maximum load",
                "description": (
                    f"{high_load_cnt} records show machine load at or above 90%. Sustained near-capacity "
                    "operation should be monitored for thermal stress, unexpected trips, and maintenance needs."
                ),
                "priority": "Low",
                "related_unit": "All Units",
                "data_basis": f"{high_load_cnt} records with machine load ≥ 90%",
            }
        )

    # Replace previous Active system-generated recommendations while keeping Acknowledged/Dismissed history
    db_session.query(Recommendation).filter(Recommendation.status == "Active").delete()

    created = []
    for item in suggestions:
        rec = Recommendation(
            category=item["category"],
            title=item["title"],
            description=item["description"],
            priority=item["priority"],
            related_unit=item["related_unit"],
            data_basis=item["data_basis"],
            status="Active",
        )
        db_session.add(rec)
        created.append(rec)

    db_session.commit()
    return created
