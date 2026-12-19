"""Generate a realistic simulated industrial energy dataset for INDUSMART AI.

NOTE: This script produces SIMULATED industrial data for demonstration,
education, and model prototyping only. It does NOT represent real factory
measurements or verified operational efficiency claims.

Columns & Units:
- Date: ISO date (YYYY-MM-DD)
- Production_Unit: Industrial production unit / subsystem name
- Temperature: Ambient/facility temperature (°C)
- Production_Output: Finished units produced during the shift/day (units)
- Operating_Hours: Equipment operating duration (hours)
- Machine_Load: Average machine load utilization (%)
- Previous_Energy_Consumption: Prior day's electricity consumption (kWh)
- Energy_Consumption: Recorded electricity consumption (kWh)
"""

import os
import sys
import numpy as np
import pandas as pd

# Allow running directly as a standalone script
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from config import Config

# Base operating profiles per production unit (simulated)
UNIT_PROFILES = {
    "Assembly Line A": {
        "base_kwh": 320.0,
        "output_mean": 460.0,
        "output_std": 55.0,
        "kwh_per_unit": 2.45,
        "hours_mean": 16.5,
        "load_mean": 76.0,
        "temp_sensitivity": 3.8,
        "anomaly_rate": 0.045,
    },
    "Assembly Line B": {
        "base_kwh": 280.0,
        "output_mean": 390.0,
        "output_std": 50.0,
        "kwh_per_unit": 2.75,
        "hours_mean": 15.0,
        "load_mean": 72.0,
        "temp_sensitivity": 3.4,
        "anomaly_rate": 0.055,
    },
    "HVAC & Utilities": {
        "base_kwh": 410.0,
        "output_mean": 320.0,
        "output_std": 40.0,
        "kwh_per_unit": 1.65,
        "hours_mean": 21.0,
        "load_mean": 68.0,
        "temp_sensitivity": 11.5,
        "anomaly_rate": 0.050,
    },
    "CNC Machining": {
        "base_kwh": 360.0,
        "output_mean": 240.0,
        "output_std": 35.0,
        "kwh_per_unit": 4.30,
        "hours_mean": 14.0,
        "load_mean": 81.0,
        "temp_sensitivity": 2.6,
        "anomaly_rate": 0.060,
    },
    "Packaging Unit": {
        "base_kwh": 195.0,
        "output_mean": 540.0,
        "output_std": 65.0,
        "kwh_per_unit": 1.35,
        "hours_mean": 15.5,
        "load_mean": 69.0,
        "temp_sensitivity": 2.2,
        "anomaly_rate": 0.040,
    },
}


def generate_dataset(num_days: int = 260, seed: int = 42) -> pd.DataFrame:
    """Generate simulated daily records across 5 units (260 * 5 = 1,300 rows)."""
    rng = np.random.default_rng(seed)

    # End near the current project date so dashboard charts feel fresh
    end_date = pd.Timestamp("2026-12-18")
    dates = pd.date_range(end=end_date, periods=num_days, freq="D")

    records = []

    for unit_name, profile in UNIT_PROFILES.items():
        prev_energy = None

        for idx, dt in enumerate(dates):
            day_of_week = dt.dayofweek
            is_weekend = day_of_week >= 5

            # Seasonal ambient temperature curve (°C), realistic industrial indoor-outdoor blend
            day_of_year = dt.dayofyear
            seasonal_temp = 24.0 + 9.0 * np.sin(2 * np.pi * (day_of_year - 80) / 365.0)
            temperature = float(np.clip(seasonal_temp + rng.normal(0, 2.3), 12.0, 42.0))

            # Production drops modestly on weekends
            weekend_factor = 0.72 if is_weekend else 1.0

            # Gentle weekly rhythm
            output = float(
                np.clip(
                    rng.normal(profile["output_mean"], profile["output_std"]) * weekend_factor,
                    80.0,
                    900.0,
                )
            )

            operating_hours = float(
                np.clip(
                    rng.normal(profile["hours_mean"], 1.9) * (0.80 if is_weekend else 1.0),
                    4.0,
                    24.0,
                )
            )

            # Machine load correlates modestly with output and operating intensity
            load_target = profile["load_mean"] + (output - profile["output_mean"]) * 0.035
            machine_load = float(np.clip(rng.normal(load_target, 6.0), 30.0, 100.0))

            # Baseline energy calculation (physical-inspired relationship)
            temp_effect = abs(temperature - 22.0) * profile["temp_sensitivity"]
            load_effect = (machine_load - 50.0) * 4.8
            hours_effect = operating_hours * 16.5
            output_effect = output * profile["kwh_per_unit"]

            expected_energy = (
                profile["base_kwh"]
                + output_effect
                + hours_effect
                + load_effect
                + temp_effect
            )

            if prev_energy is None:
                prev_energy = float(round(expected_energy + rng.normal(0, 35.0), 2))

            # Small autocorrelation with previous day's energy
            noise = rng.normal(0, 28.0)
            energy = expected_energy + 0.12 * (prev_energy - expected_energy) + noise

            # Inject realistic abnormal spikes/drops for anomaly detection demo
            if rng.random() < profile["anomaly_rate"]:
                if rng.random() < 0.78:
                    # High-consumption spike (e.g., idle running, overload, cooling fault)
                    spike_factor = rng.uniform(1.25, 1.48)
                    energy = expected_energy * spike_factor
                    if rng.random() < 0.4:
                        machine_load = float(np.clip(machine_load + rng.uniform(8, 18), 35, 100))
                else:
                    # Abnormally low drop (e.g., partial shutdown or meter glitch)
                    drop_factor = rng.uniform(0.55, 0.72)
                    energy = max(120.0, expected_energy * drop_factor)

            energy = float(round(max(120.0, energy), 2))

            records.append(
                {
                    "Date": dt.strftime("%Y-%m-%d"),
                    "Production_Unit": unit_name,
                    "Temperature": round(temperature, 2),
                    "Production_Output": round(output, 1),
                    "Operating_Hours": round(operating_hours, 2),
                    "Machine_Load": round(machine_load, 2),
                    "Previous_Energy_Consumption": round(prev_energy, 2),
                    "Energy_Consumption": energy,
                }
            )
            prev_energy = energy

    df = pd.DataFrame(records)
    df.sort_values(by=["Date", "Production_Unit"], inplace=True)
    df.reset_index(drop=True, inplace=True)
    return df


def save_sample_upload_csv(df: pd.DataFrame, output_path: str) -> None:
    """Create a small 10-row sample CSV users can download and test uploading."""
    sample = df.tail(10).copy()
    # Advance dates by a few days so upload demonstrates new records cleanly
    sample_dates = pd.to_datetime(sample["Date"]) + pd.Timedelta(days=10)
    sample["Date"] = sample_dates.dt.strftime("%Y-%m-%d")
    sample.to_csv(output_path, index=False)


def main() -> None:
    os.makedirs(Config.DATASET_DIR, exist_ok=True)
    df = generate_dataset(num_days=260, seed=42)
    df.to_csv(Config.DATASET_PATH, index=False)
    save_sample_upload_csv(df, Config.SAMPLE_UPLOAD_PATH)
    print(f"Generated simulated dataset: {Config.DATASET_PATH} ({len(df)} records)")
    print(f"Generated sample upload CSV: {Config.SAMPLE_UPLOAD_PATH}")


if __name__ == "__main__":
    main()
