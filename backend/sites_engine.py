"""Ensaver Sites: Building electricity fitness tracker & waste detection engine."""

from __future__ import annotations

import csv
import io
import statistics
from typing import Any

from .sample_data import (
    BUILDING_PROFILES,
    INDIA_GRID_EMISSION_KG_PER_KWH,
    generate_building_telemetry,
    get_tariff_for_hour,
)


def _format_rs(amount: float) -> str:
    """Format an INR amount cleanly in Indian comma style or simple readable form."""
    rounded = int(round(amount / 100.0) * 100) if amount >= 5000 else int(round(amount))
    return f"Rs {rounded:,}"


def _infer_baselines(rows: list[dict[str, Any]], setpoint_c: float = 20.0) -> list[dict[str, Any]]:
    """
    Ensure every row has expected_hvac_kw, expected_lighting_kw, and expected_equipment_kw.
    For uploaded CSVs without ground-truth baselines, infer realistic baselines from
    statistical lower-quartile operating points and occupancy/temperature curves.
    """
    if not rows:
        return rows

    has_expected = all(
        "expected_hvac_kw" in r and "expected_lighting_kw" in r and "expected_equipment_kw" in r
        for r in rows
    )
    if has_expected:
        return rows

    hvac_vals = sorted(float(r["hvac_compressor_kw"]) for r in rows)
    light_vals = sorted(float(r["lighting_kw"]) for r in rows)
    equip_vals = sorted(float(r["equipment_kw"]) for r in rows)

    q20_hvac = hvac_vals[max(0, len(hvac_vals) // 5)]
    q20_light = light_vals[max(0, len(light_vals) // 5)]
    q80_light = light_vals[min(len(light_vals) - 1, (len(light_vals) * 4) // 5)]
    q25_equip = equip_vals[max(0, len(equip_vals) // 4)]
    q75_equip = equip_vals[min(len(equip_vals) - 1, (len(equip_vals) * 3) // 4)]

    enriched: list[dict[str, Any]] = []
    for r in rows:
        hour = int(r["hour"]) % 24
        temp = float(r.get("ambient_temp_c", 27.0))
        occ = float(r.get("occupancy_pct", 80 if 8 <= hour <= 20 else 15))
        is_night = occ < 25 or (hour >= 22 or hour <= 5)

        exp_hvac = round(q20_hvac * 0.78 + max(0.0, temp - setpoint_c) * 1.1, 2)
        exp_light = round(max(1.5, q20_light * 0.35) if is_night else q80_light * 0.95, 2)
        exp_equip = round(q25_equip * 0.75 if is_night else q75_equip * 0.92, 2)

        copy = dict(r)
        copy["expected_hvac_kw"] = exp_hvac
        copy["expected_lighting_kw"] = exp_light
        copy["expected_equipment_kw"] = exp_equip
        enriched.append(copy)
    return enriched


def parse_telemetry_csv(csv_text: str) -> list[dict[str, Any]]:
    """Parse an uploaded CSV string into normalized 24h/multi-hour telemetry rows."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        raise ValueError("CSV file is empty or missing a header row.")

    normalized_fields = {f.strip().lower(): f for f in reader.fieldnames}

    def pick(row: dict[str, str], candidates: list[str], default: float | None = None) -> float:
        for c in candidates:
            if c in normalized_fields:
                raw = (row.get(normalized_fields[c]) or "").strip()
                if raw != "":
                    return float(raw)
        if default is not None:
            return default
        raise ValueError(f"Missing required column. Expected one of: {candidates}")

    rows: list[dict[str, Any]] = []
    for idx, raw_row in enumerate(reader):
        hour_val = int(pick(raw_row, ["hour", "hr"], default=float(idx % 24))) % 24
        ts = (
            raw_row.get(normalized_fields.get("timestamp", ""), "")
            or f"Row {idx + 1} ({hour_val:02d}:00)"
        )
        hvac = pick(raw_row, ["hvac_compressor_kw", "compressor_kw", "hvac_kw", "chiller_kw"])
        lighting = pick(raw_row, ["lighting_kw", "lights_kw"], default=0.0)
        equip = pick(raw_row, ["equipment_kw", "plug_kw", "other_kw"], default=0.0)
        temp = pick(raw_row, ["ambient_temp_c", "temp_c", "temperature"], default=28.0)
        occ = pick(
            raw_row,
            ["occupancy_pct", "occupancy"],
            default=85.0 if 7 <= hour_val <= 20 else 12.0,
        )
        total = round(hvac + lighting + equip, 2)
        rows.append(
            {
                "hour": hour_val,
                "timestamp": ts,
                "ambient_temp_c": temp,
                "occupancy_pct": occ,
                "hvac_compressor_kw": round(hvac, 2),
                "lighting_kw": round(lighting, 2),
                "equipment_kw": round(equip, 2),
                "total_kw": total,
            }
        )

    if len(rows) < 6:
        raise ValueError("Please provide at least 6 hourly telemetry rows for accurate diagnosis.")

    # If multiple days were uploaded, average by hour-of-day into a clean 24h profile
    if len(rows) > 24:
        by_hour: dict[int, list[dict[str, Any]]] = {h: [] for h in range(24)}
        for r in rows:
            by_hour[r["hour"]].append(r)
        condensed = []
        for h in range(24):
            bucket = by_hour[h]
            if not bucket:
                continue
            condensed.append(
                {
                    "hour": h,
                    "timestamp": f"Avg {h:02d}:00",
                    "ambient_temp_c": round(statistics.mean(x["ambient_temp_c"] for x in bucket), 1),
                    "occupancy_pct": round(statistics.mean(x["occupancy_pct"] for x in bucket), 1),
                    "hvac_compressor_kw": round(statistics.mean(x["hvac_compressor_kw"] for x in bucket), 2),
                    "lighting_kw": round(statistics.mean(x["lighting_kw"] for x in bucket), 2),
                    "equipment_kw": round(statistics.mean(x["equipment_kw"] for x in bucket), 2),
                    "total_kw": round(statistics.mean(x["total_kw"] for x in bucket), 2),
                }
            )
        rows = condensed

    return sorted(rows, key=lambda r: r["hour"])


def analyze_building(
    site_id: str = "cold_storage",
    custom_rows: list[dict[str, Any]] | None = None,
    applied_fixes: list[str] | None = None,
    compressor_stress_pct: float = 0.0,
    custom_site_name: str | None = None,
) -> dict[str, Any]:
    """
    Analyze building electricity telemetry, detect waste, produce plain-English
    diagnostic recommendations, and simulate applied fixes.
    """
    applied_set = set(applied_fixes or [])
    profile = BUILDING_PROFILES.get(site_id, BUILDING_PROFILES["cold_storage"])
    site_name = custom_site_name or profile["name"]

    raw_rows = custom_rows if custom_rows is not None else generate_building_telemetry(site_id)
    rows = _infer_baselines(raw_rows, setpoint_c=profile["setpoint_temp_c"])

    # Allow live stress slider to simulate worsening compressor fault during judge demo
    stress_factor = 1.0 + max(-0.2, min(0.6, compressor_stress_pct / 100.0))

    # Scale factor if uploaded CSV has fewer than 24 hours
    day_scale = 24.0 / max(1, len(rows))

    daily_actual_kwh = 0.0
    daily_baseline_kwh = 0.0
    daily_actual_cost = 0.0
    daily_baseline_cost = 0.0

    # Accumulators per waste category
    comp_excess_kwh_day = 0.0
    comp_excess_cost_day = 0.0
    comp_actual_sum = 0.0
    comp_expected_sum = 0.0

    night_excess_kwh_day = 0.0
    night_excess_cost_day = 0.0
    night_actual_light_pct_samples: list[float] = []

    peak_excess_kwh_day = 0.0
    peak_shift_savings_day = 0.0

    hourly_series: list[dict[str, Any]] = []

    for row in rows:
        hour = int(row["hour"]) % 24
        rate, band = get_tariff_for_hour(hour)

        raw_hvac = float(row["hvac_compressor_kw"]) * stress_factor
        exp_hvac = float(row["expected_hvac_kw"])
        raw_light = float(row["lighting_kw"])
        exp_light = float(row["expected_lighting_kw"])
        raw_equip = float(row["equipment_kw"])
        exp_equip = float(row["expected_equipment_kw"])

        # Calculate unmitigated excess per category
        hvac_excess = max(0.0, raw_hvac - exp_hvac)
        is_low_occ = float(row.get("occupancy_pct", 50)) < 25 or (hour >= 22 or hour <= 5)
        light_excess = max(0.0, raw_light - exp_light) if is_low_occ else 0.0
        equip_peak_excess = max(0.0, raw_equip - exp_equip) if band == "peak" else 0.0

        comp_actual_sum += raw_hvac
        comp_expected_sum += exp_hvac
        comp_excess_kwh_day += hvac_excess
        comp_excess_cost_day += hvac_excess * rate

        night_excess_kwh_day += light_excess
        night_excess_cost_day += light_excess * rate
        if is_low_occ and exp_light > 0:
            night_actual_light_pct_samples.append(min(100.0, (raw_light / max(raw_light, exp_light * 4.0)) * 100.0))

        peak_excess_kwh_day += equip_peak_excess
        # Shifting peak load to off-peak saves the rate differential (11.20 - 7.40 = 3.80/kWh) + 30% demand trim
        off_peak_rate, _ = get_tariff_for_hour(2)
        peak_shift_savings_day += equip_peak_excess * (rate - off_peak_rate) + (equip_peak_excess * 0.25 * off_peak_rate)

        # Apply interactive fixes if toggled by user/judges
        sim_hvac = exp_hvac * 1.03 if "fix_compressor" in applied_set else raw_hvac
        sim_light = exp_light if ("fix_night_lights" in applied_set and is_low_occ) else raw_light
        sim_equip = exp_equip if ("fix_peak_shift" in applied_set and band == "peak") else raw_equip

        raw_total = round(raw_hvac + raw_light + raw_equip, 2)
        sim_total = round(sim_hvac + sim_light + sim_equip, 2)
        exp_total = round(exp_hvac + exp_light + exp_equip, 2)

        daily_actual_kwh += sim_total
        daily_baseline_kwh += exp_total
        daily_actual_cost += sim_total * rate
        daily_baseline_cost += exp_total * rate

        hourly_series.append(
            {
                "hour": hour,
                "label": f"{hour:02d}:00",
                "tariff_band": band,
                "tariff_rate": rate,
                "unfixed_kw": raw_total,
                "actual_kw": sim_total,
                "expected_kw": exp_total,
                "hvac_kw": round(sim_hvac, 2),
                "lighting_kw": round(sim_light, 2),
                "equipment_kw": round(sim_equip, 2),
                "waste_kw": round(max(0.0, sim_total - exp_total), 2),
            }
        )

    # Project to 30-day billing cycle
    month_factor = 30.0 * day_scale
    comp_monthly_save = round(comp_excess_cost_day * month_factor, 0)
    comp_monthly_kwh = round(comp_excess_kwh_day * month_factor, 0)
    comp_pct_over = round(((comp_actual_sum - comp_expected_sum) / max(1.0, comp_expected_sum)) * 100.0, 1)

    night_monthly_save = round(night_excess_cost_day * month_factor, 0)
    night_monthly_kwh = round(night_excess_kwh_day * month_factor, 0)

    peak_monthly_save = round(peak_shift_savings_day * month_factor, 0)
    peak_monthly_kwh = round(peak_excess_kwh_day * month_factor * 0.25, 0)

    # Build plain-English diagnostic cards
    diagnostics: list[dict[str, Any]] = []

    if comp_pct_over > 8.0:
        co2_kg = round(comp_monthly_kwh * INDIA_GRID_EMISSION_KG_PER_KWH, 0)
        diagnostics.append(
            {
                "id": "fix_compressor",
                "severity": "high" if comp_pct_over >= 22 else "medium",
                "category": "Compressor / Chiller Drift",
                "title": f"{profile['compressor_label']} is drawing {comp_pct_over:.0f}% more power than normal",
                "plain_english": (
                    f"Your {profile['compressor_label']} is using {comp_pct_over:.0f}% more power than normal "
                    f"(likely {profile['compressor_fault_note']}), and fixing it will save you "
                    f"{_format_rs(comp_monthly_save)} a month."
                ),
                "monthly_savings_inr": comp_monthly_save,
                "monthly_kwh_saved": comp_monthly_kwh,
                "monthly_co2_kg_saved": co2_kg,
                "action": "Schedule condenser cleaning, refrigerant check & VFD recalibration",
                "payback_days": 14,
                "applied": "fix_compressor" in applied_set,
            }
        )

    if night_monthly_save > 1200:
        co2_kg = round(night_monthly_kwh * INDIA_GRID_EMISSION_KG_PER_KWH, 0)
        diagnostics.append(
            {
                "id": "fix_night_lights",
                "severity": "medium",
                "category": "After-Hours Vampire Load",
                "title": "Lights & non-essential ACs stay on overnight",
                "plain_english": (
                    f"Your lighting and zone circuits stay active between 10 PM and 6 AM when occupancy drops below 20%. "
                    f"Adding automated occupancy & schedule shutoff will save you {_format_rs(night_monthly_save)} a month."
                ),
                "monthly_savings_inr": night_monthly_save,
                "monthly_kwh_saved": night_monthly_kwh,
                "monthly_co2_kg_saved": co2_kg,
                "action": "Enable smart night setback & occupancy relay cutoff (10 PM - 6 AM)",
                "payback_days": 7,
                "applied": "fix_night_lights" in applied_set,
            }
        )

    if peak_monthly_save > 800:
        co2_kg = round(peak_monthly_kwh * INDIA_GRID_EMISSION_KG_PER_KWH, 0)
        diagnostics.append(
            {
                "id": "fix_peak_shift",
                "severity": "medium" if peak_monthly_save > 5000 else "low",
                "category": "Peak Tariff Overlap (6 PM - 10 PM)",
                "title": "Heavy equipment cycles during Rs 11.20/kWh peak hours",
                "plain_english": (
                    f"Discretionary loads (defrost / laundry / charging) spike during the Rs 11.20/kWh evening peak window. "
                    f"Shifting them to off-peak hours (Rs 7.40/kWh) will save you {_format_rs(peak_monthly_save)} a month."
                ),
                "monthly_savings_inr": peak_monthly_save,
                "monthly_kwh_saved": peak_monthly_kwh,
                "monthly_co2_kg_saved": co2_kg,
                "action": "Pre-cool before 6 PM and shift heavy batch cycles to after 10 PM",
                "payback_days": 3,
                "applied": "fix_peak_shift" in applied_set,
            }
        )

    unfixed_monthly_bill = round(
        sum(
            (
                float(r["hvac_compressor_kw"]) * stress_factor
                + float(r["lighting_kw"])
                + float(r["equipment_kw"])
            )
            * get_tariff_for_hour(int(r["hour"]))[0]
            for r in rows
        )
        * month_factor,
        0,
    )
    current_monthly_bill = round(daily_actual_cost * month_factor, 0)
    clean_baseline_bill = round(daily_baseline_cost * month_factor, 0)

    total_detectable_savings_inr = sum(d["monthly_savings_inr"] for d in diagnostics)
    realized_savings_inr = round(max(0.0, unfixed_monthly_bill - current_monthly_bill), 0)
    remaining_waste_inr = round(max(0.0, current_monthly_bill - clean_baseline_bill), 0)

    unfixed_monthly_kwh = round(
        sum(
            float(r["hvac_compressor_kw"]) * stress_factor + float(r["lighting_kw"]) + float(r["equipment_kw"])
            for r in rows
        )
        * month_factor,
        0,
    )
    current_monthly_kwh = round(daily_actual_kwh * month_factor, 0)
    realized_kwh_saved = round(max(0.0, unfixed_monthly_kwh - current_monthly_kwh), 0)
    potential_kwh_saved = sum(d["monthly_kwh_saved"] for d in diagnostics)
    realized_co2_kg = round(realized_kwh_saved * INDIA_GRID_EMISSION_KG_PER_KWH, 0)
    potential_co2_kg = round(potential_kwh_saved * INDIA_GRID_EMISSION_KG_PER_KWH, 0)

    # Energy Fitness Score (0-100): 100 = right on clean baseline, drops with % waste
    waste_ratio = remaining_waste_inr / max(1.0, current_monthly_bill)
    fitness_score = max(25, min(98, int(round(100 - waste_ratio * 190))))

    return {
        "site": {
            "id": profile["id"] if custom_rows is None else "custom_csv",
            "name": site_name,
            "type": profile["type"] if custom_rows is None else "Uploaded Facility Telemetry",
            "area_sqft": profile["area_sqft"],
            "fitness_score": fitness_score,
            "fitness_grade": "Optimal" if fitness_score >= 85 else ("Needs Tune-Up" if fitness_score >= 68 else "High Waste Alert"),
        },
        "summary": {
            "unfixed_monthly_bill_inr": unfixed_monthly_bill,
            "current_monthly_bill_inr": current_monthly_bill,
            "clean_baseline_bill_inr": clean_baseline_bill,
            "potential_monthly_savings_inr": total_detectable_savings_inr,
            "realized_monthly_savings_inr": realized_savings_inr,
            "remaining_waste_inr": remaining_waste_inr,
            "potential_co2_kg_month": potential_co2_kg,
            "realized_co2_kg_month": realized_co2_kg,
            "unfixed_monthly_kwh": unfixed_monthly_kwh,
            "current_monthly_kwh": current_monthly_kwh,
            "waste_pct_of_bill": round((remaining_waste_inr / max(1.0, current_monthly_bill)) * 100.0, 1),
        },
        "diagnostics": diagnostics,
        "hourly_series": hourly_series,
    }
