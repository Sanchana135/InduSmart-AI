"""Automated pytest suite verifying INDUSMART AI core functionality."""

import io
import os
import sys

import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app
from config import TestingConfig
from database.db import db
from ml.predictor import predict_energy
from models.anomaly_record import AnomalyRecord
from models.energy_record import EnergyRecord
from models.prediction_result import PredictionResult
from models.user import User


@pytest.fixture()
def app():
    test_app = create_app(TestingConfig, seed_demo=True)
    with test_app.app_context():
        yield test_app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login_demo(client):
    return client.post(
        "/login",
        data={"email": "admin@indusmart.ai", "password": "InduSmart@2026"},
        follow_redirects=True,
    )


def test_landing_page_loads(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"INDUSMART" in resp.data
    assert b"simulated" in resp.data.lower()


def test_dashboard_requires_login(client):
    resp = client.get("/dashboard", follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_register_login_logout_flow(client, app):
    # Register new user
    resp = client.post(
        "/register",
        data={
            "full_name": "Test Student",
            "email": "student@indusmart.ai",
            "organization": "Demo Lab",
            "department": "AI",
            "password": "StrongPassword1!",
            "confirm_password": "StrongPassword1!",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Industrial Energy Dashboard" in resp.data

    with app.app_context():
        user = User.query.filter_by(email="student@indusmart.ai").first()
        assert user is not None
        assert user.check_password("StrongPassword1!")
        assert not user.check_password("wrong-password")

    # Logout
    resp = client.get("/logout", follow_redirects=True)
    assert resp.status_code == 200
    assert b"signed out" in resp.data.lower()

    # Protected route redirects again
    assert client.get("/monitoring/").status_code == 302


def test_all_authenticated_pages_render(client):
    login_demo(client)
    routes = [
        "/dashboard",
        "/monitoring/",
        "/predictions",
        "/anomalies",
        "/recommendations",
        "/production",
        "/reports",
        "/reports?period=daily",
        "/reports?period=weekly",
        "/reports?period=monthly",
        "/settings",
    ]
    for route in routes:
        resp = client.get(route)
        assert resp.status_code == 200, f"Route failed: {route} -> {resp.status_code}"


def test_energy_prediction_module_and_validation(client, app):
    login_demo(client)

    # Valid prediction
    resp = client.post(
        "/predictions",
        data={
            "action": "predict",
            "production_unit": "Assembly Line A",
            "target_date": "2026-12-20",
            "Temperature": "25.0",
            "Production_Output": "420",
            "Operating_Hours": "15.5",
            "Machine_Load": "74",
            "Previous_Energy_Consumption": "1950",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Predicted Requirement" in resp.data

    with app.app_context():
        assert PredictionResult.query.count() >= 1

    # Invalid input raises ValueError cleanly
    with pytest.raises(ValueError):
        predict_energy(
            {
                "Temperature": "abc",
                "Production_Output": -10,
                "Operating_Hours": 30,
                "Machine_Load": 150,
                "Previous_Energy_Consumption": "",
            }
        )


def test_csv_upload_and_validation(client, app):
    login_demo(client)

    # Bad CSV missing columns
    bad_csv = b"Date,Temp\n2026-12-21,25\n"
    resp = client.post(
        "/monitoring/upload",
        data={"csv_file": (io.BytesIO(bad_csv), "bad.csv")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"missing required column" in resp.data.lower()

    # Valid CSV with one extreme anomaly row
    good_csv = (
        "Date,Production_Unit,Temperature,Production_Output,Operating_Hours,Machine_Load,Previous_Energy_Consumption,Energy_Consumption\n"
        "2026-12-21,Assembly Line A,24.5,450,16.0,75.0,2000.0,2050.0\n"
        "2026-12-22,CNC Machining,39.0,150,23.5,98.0,2200.0,9800.0\n"
    ).encode("utf-8")

    with app.app_context():
        before_count = EnergyRecord.query.count()

    resp = client.post(
        "/monitoring/upload",
        data={"csv_file": (io.BytesIO(good_csv), "valid.csv")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Uploaded 2 record(s) successfully" in resp.data

    with app.app_context():
        assert EnergyRecord.query.count() == before_count + 2


def test_anomaly_review_workflow(client, app):
    login_demo(client)
    with app.app_context():
        anom = AnomalyRecord.query.first()
        assert anom is not None
        anom_id = anom.id

    resp = client.post(
        f"/anomalies/{anom_id}/review",
        data={"status": "Reviewed", "review_notes": "Checked cooling fan relay."},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    with app.app_context():
        updated = db.session.get(AnomalyRecord, anom_id)
        assert updated.status == "Reviewed"
        assert "cooling fan" in updated.review_notes


def test_api_endpoints_and_csv_exports(client):
    # API blocks unauthenticated requests
    assert client.get("/api/consumption-trends").status_code == 401

    login_demo(client)
    for ep in [
        "/api/consumption-trends?granularity=daily",
        "/api/consumption-trends?granularity=weekly",
        "/api/consumption-trends?granularity=monthly",
        "/api/unit-breakdown",
        "/api/production-scatter",
        "/api/model-metrics",
    ]:
        r = client.get(ep)
        assert r.status_code == 200
        assert r.is_json

    # CSV report exports
    for period in ("daily", "weekly", "monthly"):
        r = client.get(f"/reports/export/{period}")
        assert r.status_code == 200
        assert "text/csv" in r.headers["Content-Type"]
        assert b"Total_Energy_kWh" in r.data

    # Sample CSV download
    r = client.get("/monitoring/sample-csv")
    assert r.status_code == 200
    assert b"Energy_Consumption" in r.data
