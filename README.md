# INDUSMART AI
**AI-Powered Industrial Energy and Process Optimization System**

INDUSMART AI is a full-stack industrial energy management platform built with **Python, Flask, SQLite, Scikit-learn, Bootstrap 5, and Chart.js**. It monitors electricity consumption, predicts future energy demand using **Random Forest Regression**, detects unusual consumption patterns with **Isolation Forest**, analyzes energy per production unit, and generates transparent, data-driven recommendations.

> **Important Transparency Notice:** This application ships with a **simulated industrial dataset** (1,300 rows across 5 production units) for education, prototyping, and innovation challenge demonstrations. It does **not** represent real factory data, and its recommendations do **not** claim verified energy savings without real-world validation.

---
##Live Demo
[https://indusmart-ai.onrender.com]
## Key Features & Modules

1. **Professional Landing Page (`/`)** — Modern industrial UI, module overview, dashboard preview, live database summary counts, and login/registration entry points.
2. **User Authentication (`/login`, `/register`, `/logout`)** — Secure account creation and sign-in with Werkzeug salted password hashing, validation, session cookies, and route protection.
3. **Industrial Dashboard (`/dashboard`)** — Dynamic SQLite-calculated KPIs: total consumption, average consumption, predicted next-day energy, indicative efficiency index, pending anomaly alerts, Daily/Weekly/Monthly Chart.js trend charts, unit breakdown chart, recent activity, and active suggestions.
4. **Energy Monitoring (`/monitoring/`)** — Historical kWh records, date/unit/source filters, pagination, validated CSV upload (auto-runs anomaly scan on new rows), and downloadable sample CSV template.
5. **ML Energy Prediction (`/predictions`)** — Random Forest Regressor pipeline using `Production_Unit` (one-hot encoded), `Temperature`, `Production_Output`, `Operating_Hours`, `Machine_Load`, and `Previous_Energy_Consumption`. Shows real test-split `MAE`, `RMSE`, `R²`, Actual vs Predicted chart, Feature Importance chart, saved forecast history, and a Retrain button.
6. **Anomaly Detection (`/anomalies`)** — Isolation Forest flagging unusual consumption records with severity tags, plain-language statistical explanations, status filters, on-demand rescan, and operator review modal with notes.
7. **AI Recommendations (`/recommendations`)** — Dynamically generated operational suggestions based on unit intensity comparisons, recurring anomalies, extended low-load runtime, temperature effects, and peak events.
8. **Production Analysis (`/production`)** — Compares electricity consumption vs production output, calculates `kWh/unit`, displays scatter & weekly intensity trend charts, and benchmarks units against the user's configured target.
9. **Reports & CSV Export (`/reports`)** — Daily, weekly, and monthly energy summary reports, demo cost estimates, prediction/anomaly summaries, and one-click CSV downloads.
10. **Settings & Profile (`/settings`)** — Edit profile, update password, configure display units, tariff rate, target intensity, alert toggle, and inspect the IoT-ready ingestion hook (`POST /api/ingest`).

---

## Project Structure

```text
InduSmart_AI/
├── app.py                        # Flask application factory & entry point
├── config.py                     # Configuration & file paths
├── requirements.txt              # Python package dependencies
├── database/
│   ├── db.py                     # SQLAlchemy instance
│   ├── init_db.py                # DB creation & demo seeding helpers
│   └── indusmart.db              # Auto-created SQLite database
├── models/                       # SQLAlchemy ORM tables
│   ├── user.py
│   ├── energy_record.py
│   ├── prediction_result.py
│   ├── anomaly_record.py
│   └── recommendation.py
├── dataset/
│   ├── generate_dataset.py       # Simulated dataset generator (1,300 rows)
│   ├── industrial_energy_data.csv
│   └── sample_upload_template.csv
├── ml/
│   ├── train_models.py           # Trains RF & Isolation Forest, saves metrics
│   ├── predictor.py              # Random Forest prediction service
│   ├── anomaly_detector.py       # Isolation Forest detection + explanations
│   ├── recommender.py            # Data-driven recommendation engine
│   └── saved_models/             # Persisted .joblib artifacts & metrics JSON
├── routes/                       # Flask blueprints
│   ├── auth_routes.py
│   ├── main_routes.py
│   ├── energy_routes.py
│   ├── ml_routes.py
│   ├── analytics_routes.py
│   └── api_routes.py
├── templates/                    # Jinja2 HTML5 templates
├── static/                       # CSS, JS, and SVG logo assets
└── tests/
    └── test_app.py               # Automated pytest test suite
```

---

## Demo Account Credentials

- **Email:** `admin@indusmart.ai`
- **Password:** `InduSmart@2026`

*(You can also click **Fill** on the login page or register your own account.)*

---

## Running on Windows (PowerShell)

Open PowerShell inside the `InduSmart_AI` workspace folder:

```powershell
# 1. Navigate to the project folder
cd "c:\Users\nandh\OneDrive\Desktop\InduSmart_AI"

# 2. (Optional) Create & activate a virtual environment
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
python -m pip install -r requirements.txt

# 4. Generate simulated dataset (1,300 rows)
python dataset\generate_dataset.py

# 5. Train Random Forest & Isolation Forest models
python ml\train_models.py

# 6. Start the Flask web application
python app.py
```

Then open your browser to: **http://127.0.0.1:5000**

*(Note: If you run `python app.py` directly without steps 4–5, the app automatically generates the dataset, trains the models, and seeds SQLite on first startup.)*

---

## Running Automated Tests

```powershell
pytest -v
```

---

## Simulated Dataset Schema & Units

| Column | Unit | Description |
| :--- | :--- | :--- |
| `Date` | `YYYY-MM-DD` | Recording date |
| `Production_Unit` | text | Subsystem (`Assembly Line A/B`, `HVAC & Utilities`, `CNC Machining`, `Packaging Unit`) |
| `Temperature` | `°C` | Ambient / facility temperature |
| `Production_Output` | `units` | Finished production quantity |
| `Operating_Hours` | `hours` | Equipment operating duration (`0.1–24`) |
| `Machine_Load` | `%` | Average machine load utilization (`0–100`) |
| `Previous_Energy_Consumption` | `kWh` | Prior day's electricity usage |
| `Energy_Consumption` | `kWh` | Recorded daily electricity consumption |

---

## Future Development & Real IoT Integration

- Connect live smart meters / PLCs via MQTT, Modbus, or OPC-UA forwarding to `POST /api/ingest`.
- Replace session authentication on `/api/ingest` with scoped device API tokens for production gateways.
- Add HTTPS/TLS, PostgreSQL migration, automated scheduled model retraining, and real-time email/SMS alerting.
- Validate model accuracy and efficiency recommendations against actual measured plant data before operational claims.
