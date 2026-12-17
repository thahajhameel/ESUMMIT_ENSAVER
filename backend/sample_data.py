"""Realistic synthetic telemetry and cloud grid datasets for Ensaver."""

from __future__ import annotations

import math

INDIA_GRID_EMISSION_KG_PER_KWH = 0.716  # CEA India weighted average emission factor
INR_PER_USD = 84.5

TARIFF_SCHEDULE_INR = {
    "off_peak": {"hours": list(range(0, 6)) + [22, 23], "rate": 7.40, "label": "Off-Peak (10 PM - 6 AM)"},
    "normal": {"hours": list(range(6, 18)), "rate": 8.60, "label": "Normal (6 AM - 6 PM)"},
    "peak": {"hours": [18, 19, 20, 21], "rate": 11.20, "label": "Peak (6 PM - 10 PM)"},
}


def get_tariff_for_hour(hour: int) -> tuple[float, str]:
    """Return (rate_inr_per_kwh, band_name) for a given 0-23 hour."""
    h = hour % 24
    for band, cfg in TARIFF_SCHEDULE_INR.items():
        if h in cfg["hours"]:
            return cfg["rate"], band
    return 8.60, "normal"


BUILDING_PROFILES = {
    "cold_storage": {
        "id": "cold_storage",
        "name": "ArcticFresh Cold Storage (Pune)",
        "type": "Cold Storage & Logistics",
        "area_sqft": 28000,
        "monthly_bill_baseline_hint": 385000,
        "setpoint_temp_c": 18.0,
        "open_hours": (6, 20),
        "compressor_label": "Cold Room Compressor #2",
        "compressor_fault_note": "dirty condenser coils & low refrigerant pressure",
    },
    "hotel": {
        "id": "hotel",
        "name": "Saffron Palms Hotel (Jaipur)",
        "type": "Hospitality (120 Keys)",
        "area_sqft": 64000,
        "monthly_bill_baseline_hint": 540000,
        "setpoint_temp_c": 22.0,
        "open_hours": (6, 23),
        "compressor_label": "Central Chiller Plant A",
        "compressor_fault_note": "stuck bypass valve & uncalibrated VFD drive",
    },
    "hospital": {
        "id": "hospital",
        "name": "CareFirst Multi-Specialty Hospital (Bengaluru)",
        "type": "Healthcare (180 Beds)",
        "area_sqft": 95000,
        "monthly_bill_baseline_hint": 890000,
        "setpoint_temp_c": 21.0,
        "open_hours": (7, 21),
        "compressor_label": "OPD & Diagnostics AHU Chiller",
        "compressor_fault_note": "clogged air filters & continuous bypass damper",
    },
}


def generate_building_telemetry(site_id: str) -> list[dict]:
    """Generate 24-hour representative hourly sub-meter telemetry for a building."""
    if site_id not in BUILDING_PROFILES:
        site_id = "cold_storage"

    rows: list[dict] = []
    for hour in range(24):
        # Realistic ambient temperature curve (cooler at 4-5 AM, hotter at 2-3 PM)
        ambient = round(25.0 + 9.0 * math.sin((hour - 9) * math.pi / 12.0), 1)

        if site_id == "cold_storage":
            occupancy = 85 if 8 <= hour <= 18 else (40 if 6 <= hour <= 20 else 8)
            expected_hvac = 19.5 + max(0.0, ambient - 18.0) * 0.45
            # Fault: Compressor draws ~28% more than expected across all hours (~Rs 40,000/mo waste)
            actual_hvac = round(expected_hvac * 1.28 + (0.2 if hour % 3 == 0 else 0.0), 2)

            expected_lighting = 11.5 if 6 <= hour <= 20 else 2.2
            # Waste: Loading bay & mezzanine lights left at ~78% overnight
            actual_lighting = round(11.8 if 6 <= hour <= 20 else 9.0, 2)

            expected_equipment = 18.0 if 8 <= hour <= 18 else 6.0
            # Peak waste: Defrost & dock charging scheduled right during 18-21 peak tariff
            actual_equipment = round(24.5 if 18 <= hour <= 21 else expected_equipment * 1.04, 2)

        elif site_id == "hotel":
            occupancy = 55 if 9 <= hour <= 17 else (90 if hour >= 19 or hour <= 6 else 70)
            expected_hvac = 58.0 + max(0.0, ambient - 22.0) * 1.6 + (occupancy * 0.14)
            # Fault: Chiller running 29% over baseline due to stuck valve
            actual_hvac = round(expected_hvac * 1.29, 2)

            expected_lighting = 22.0 if 7 <= hour <= 23 else 5.5
            # Waste: Banquet hall & facade lights left on overnight
            actual_lighting = round(23.0 if 7 <= hour <= 23 else 17.5, 2)

            expected_equipment = 26.0 if 7 <= hour <= 22 else 9.0
            # Waste: Laundry boilers & kitchen preheat peaking during 18-21 tariff
            actual_equipment = round(38.0 if 18 <= hour <= 21 else expected_equipment * 1.05, 2)

        else:  # hospital
            occupancy = 95 if 8 <= hour <= 19 else (65 if 19 < hour <= 22 else 45)
            expected_hvac = 96.0 + max(0.0, ambient - 21.0) * 1.9 + (occupancy * 0.18)
            # Fault: OPD & Diagnostics AHU running 26% high (and not stepping down at night)
            actual_hvac = round(expected_hvac * 1.26, 2)

            expected_lighting = 36.0 if 7 <= hour <= 21 else 14.0
            # Waste: Outpatient wings lit at 80% overnight
            actual_lighting = round(37.0 if 7 <= hour <= 21 else 29.0, 2)

            expected_equipment = 48.0 if 8 <= hour <= 20 else 22.0
            actual_equipment = round(62.0 if 18 <= hour <= 21 else expected_equipment * 1.03, 2)

        total_kw = round(actual_hvac + actual_lighting + actual_equipment, 2)
        rows.append(
            {
                "hour": hour,
                "timestamp": f"2026-12-17 {hour:02d}:00",
                "ambient_temp_c": ambient,
                "occupancy_pct": occupancy,
                "hvac_compressor_kw": actual_hvac,
                "lighting_kw": actual_lighting,
                "equipment_kw": actual_equipment,
                "total_kw": total_kw,
                "expected_hvac_kw": round(expected_hvac, 2),
                "expected_lighting_kw": round(expected_lighting, 2),
                "expected_equipment_kw": round(expected_equipment, 2),
            }
        )
    return rows


# 6 Cloud regions with 24-hour carbon intensity (gCO2eq/kWh) and spot price multiplier
CLOUD_REGIONS = {
    "ap-south-1": {
        "id": "ap-south-1",
        "name": "Mumbai (India)",
        "provider": "AWS / Cloud India",
        "residency": "india",
        "pue": 1.38,
        "energy_mix": "72% Coal, 16% Renewables, 12% Gas/Hydro",
        "base_price_usd_hr": 3.40,
        "carbon_curve": [
            720, 725, 730, 730, 725, 715, 700, 680, 650, 620, 595, 585,
            590, 605, 625, 655, 690, 725, 750, 760, 755, 745, 735, 725,
        ],
        "price_mult_curve": [
            0.88, 0.85, 0.84, 0.84, 0.86, 0.90, 0.96, 1.04, 1.12, 1.18, 1.22, 1.24,
            1.20, 1.16, 1.15, 1.18, 1.22, 1.26, 1.28, 1.24, 1.15, 1.04, 0.96, 0.91,
        ],
    },
    "ap-south-2": {
        "id": "ap-south-2",
        "name": "Hyderabad (India)",
        "provider": "AWS / Cloud India",
        "residency": "india",
        "pue": 1.30,
        "energy_mix": "54% Coal, 36% Solar/Wind, 10% Hydro",
        "base_price_usd_hr": 3.25,
        "carbon_curve": [
            640, 645, 650, 650, 640, 610, 560, 500, 440, 395, 370, 360,
            365, 385, 420, 480, 550, 615, 650, 660, 655, 650, 645, 642,
        ],
        "price_mult_curve": [
            0.86, 0.83, 0.82, 0.82, 0.84, 0.88, 0.94, 1.00, 1.05, 1.08, 1.10, 1.12,
            1.10, 1.08, 1.06, 1.10, 1.15, 1.20, 1.22, 1.18, 1.08, 0.98, 0.92, 0.88,
        ],
    },
    "ap-southeast-1": {
        "id": "ap-southeast-1",
        "name": "Singapore",
        "provider": "APAC Hub",
        "residency": "global",
        "pue": 1.32,
        "energy_mix": "92% Natural Gas, 8% Solar",
        "base_price_usd_hr": 3.75,
        "carbon_curve": [
            405, 402, 400, 398, 400, 405, 412, 418, 420, 415, 405, 398,
            395, 398, 404, 412, 420, 426, 428, 424, 418, 414, 410, 408,
        ],
        "price_mult_curve": [
            0.90, 0.88, 0.87, 0.87, 0.89, 0.93, 0.98, 1.05, 1.12, 1.16, 1.18, 1.20,
            1.18, 1.15, 1.14, 1.16, 1.20, 1.22, 1.20, 1.15, 1.08, 1.00, 0.95, 0.92,
        ],
    },
    "eu-north-1": {
        "id": "eu-north-1",
        "name": "Stockholm (Sweden)",
        "provider": "EU Green Region",
        "residency": "eu_us",
        "pue": 1.15,
        "energy_mix": "55% Hydro, 32% Nuclear, 13% Wind",
        "base_price_usd_hr": 2.95,
        "carbon_curve": [
            22, 21, 20, 20, 21, 23, 26, 29, 32, 33, 32, 30,
            29, 30, 31, 33, 35, 34, 32, 29, 27, 25, 24, 23,
        ],
        "price_mult_curve": [
            0.78, 0.75, 0.74, 0.74, 0.76, 0.80, 0.88, 0.96, 1.04, 1.08, 1.10, 1.08,
            1.04, 1.02, 1.02, 1.05, 1.08, 1.06, 1.00, 0.94, 0.88, 0.84, 0.81, 0.79,
        ],
    },
    "us-west-2": {
        "id": "us-west-2",
        "name": "Oregon (USA)",
        "provider": "US West Hydro",
        "residency": "eu_us",
        "pue": 1.18,
        "energy_mix": "64% Hydro, 22% Wind/Solar, 14% Gas",
        "base_price_usd_hr": 2.85,
        "carbon_curve": [
            92, 88, 84, 80, 78, 82, 95, 110, 115, 108, 96, 88,
            82, 80, 84, 92, 108, 125, 132, 128, 118, 108, 100, 96,
        ],
        "price_mult_curve": [
            0.74, 0.72, 0.70, 0.70, 0.72, 0.76, 0.84, 0.94, 1.02, 1.06, 1.08, 1.06,
            1.02, 0.98, 0.96, 1.00, 1.06, 1.10, 1.08, 1.02, 0.94, 0.86, 0.80, 0.76,
        ],
    },
    "ca-central-1": {
        "id": "ca-central-1",
        "name": "Montreal (Canada)",
        "provider": "Canada Hydro",
        "residency": "eu_us",
        "pue": 1.16,
        "energy_mix": "94% Hydro, 6% Wind",
        "base_price_usd_hr": 3.00,
        "carbon_curve": [
            19, 18, 18, 18, 18, 19, 21, 23, 25, 26, 25, 24,
            23, 23, 24, 25, 27, 28, 27, 25, 23, 21, 20, 19,
        ],
        "price_mult_curve": [
            0.76, 0.74, 0.73, 0.73, 0.75, 0.80, 0.88, 0.96, 1.04, 1.08, 1.10, 1.08,
            1.05, 1.02, 1.02, 1.04, 1.08, 1.06, 1.02, 0.96, 0.90, 0.84, 0.80, 0.78,
        ],
    },
}

GPU_PROFILES = {
    "H100_8x": {"label": "8x NVIDIA H100 (AI Training)", "it_power_kw": 5.6, "price_scale": 3.2},
    "A100_4x": {"label": "4x NVIDIA A100 (Fine-Tuning)", "it_power_kw": 1.8, "price_scale": 1.4},
    "T4_8x": {"label": "8x NVIDIA T4 (Batch Inference)", "it_power_kw": 0.75, "price_scale": 0.65},
    "CPU_64": {"label": "64-vCPU High-Mem (ETL / Sim)", "it_power_kw": 0.45, "price_scale": 0.35},
}

INITIAL_COMPUTE_JOBS = [
    {
        "job_name": "Vision-Defect Model Training v4",
        "gpu_type": "H100_8x",
        "duration_hours": 6,
        "deadline_hours": 18,
        "default_region": "ap-south-1",
        "residency": "global",
        "priority_mode": "balanced",
    },
    {
        "job_name": "Nightly Credit Risk Feature Pipeline",
        "gpu_type": "A100_4x",
        "duration_hours": 4,
        "deadline_hours": 12,
        "default_region": "ap-south-1",
        "residency": "india_only",
        "priority_mode": "balanced",
    },
    {
        "job_name": "CT-Scan 3D Reconstruction Batch",
        "gpu_type": "T4_8x",
        "duration_hours": 5,
        "deadline_hours": 20,
        "default_region": "ap-southeast-1",
        "residency": "global",
        "priority_mode": "min_carbon",
    },
]
