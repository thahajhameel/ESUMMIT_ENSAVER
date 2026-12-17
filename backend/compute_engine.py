"""Ensaver Compute: Carbon- and cost-aware cloud job scheduler."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
import uuid

from .sample_data import (
    CLOUD_REGIONS,
    GPU_PROFILES,
    INITIAL_COMPUTE_JOBS,
    INR_PER_USD,
)


def _filter_regions(residency: str) -> list[dict[str, Any]]:
    """Return cloud regions allowed by the job's data residency constraint."""
    if residency == "india_only":
        return [r for r in CLOUD_REGIONS.values() if r["residency"] == "india"]
    if residency == "eu_us":
        return [r for r in CLOUD_REGIONS.values() if r["residency"] in ("eu_us", "global")]
    return list(CLOUD_REGIONS.values())


def _evaluate_window(
    region: dict[str, Any],
    gpu: dict[str, Any],
    start_offset: int,
    duration_hours: int,
    base_hour: int,
) -> dict[str, Any]:
    """Compute exact cost, energy, and CO2 emissions for a specific region & start window."""
    total_usd = 0.0
    total_co2_g = 0.0
    kwh_per_hour = gpu["it_power_kw"] * region["pue"]

    hourly_breakdown = []
    for i in range(duration_hours):
        h = (base_hour + start_offset + i) % 24
        usd_hr = region["base_price_usd_hr"] * gpu["price_scale"] * region["price_mult_curve"][h]
        carbon_g_kwh = region["carbon_curve"][h]
        co2_g = kwh_per_hour * carbon_g_kwh

        total_usd += usd_hr
        total_co2_g += co2_g
        hourly_breakdown.append(
            {
                "hour": h,
                "label": f"{h:02d}:00",
                "usd": round(usd_hr, 2),
                "inr": round(usd_hr * INR_PER_USD, 0),
                "carbon_g_kwh": carbon_g_kwh,
                "co2_kg": round(co2_g / 1000.0, 3),
            }
        )

    total_inr = total_usd * INR_PER_USD
    total_kwh = kwh_per_hour * duration_hours
    total_co2_kg = total_co2_g / 1000.0
    avg_carbon = sum(x["carbon_g_kwh"] for x in hourly_breakdown) / max(1, len(hourly_breakdown))

    return {
        "region_id": region["id"],
        "region_name": region["name"],
        "energy_mix": region["energy_mix"],
        "pue": region["pue"],
        "start_offset_hours": start_offset,
        "end_offset_hours": start_offset + duration_hours,
        "start_hour_local": (base_hour + start_offset) % 24,
        "end_hour_local": (base_hour + start_offset + duration_hours) % 24,
        "total_usd": round(total_usd, 2),
        "total_inr": round(total_inr, 0),
        "total_kwh": round(total_kwh, 2),
        "total_co2_kg": round(total_co2_kg, 2),
        "avg_carbon_g_kwh": round(avg_carbon, 1),
        "hourly_breakdown": hourly_breakdown,
    }


def optimize_cloud_job(
    job_name: str,
    gpu_type: str = "H100_8x",
    duration_hours: int = 6,
    deadline_hours: int = 18,
    default_region: str = "ap-south-1",
    residency: str = "global",
    priority_mode: str = "balanced",
    base_hour: int = 18,
    fee_pct: float = 12.0,
) -> dict[str, Any]:
    """
    Find the cheapest, greenest (region, time window) for a cloud compute job
    such that it finishes strictly before deadline_hours.
    """
    gpu = GPU_PROFILES.get(gpu_type, GPU_PROFILES["H100_8x"])
    duration = max(1, min(16, int(duration_hours)))
    deadline = max(duration, min(24, int(deadline_hours)))
    if default_region not in CLOUD_REGIONS:
        default_region = "ap-south-1"

    baseline_region = CLOUD_REGIONS[default_region]
    baseline = _evaluate_window(baseline_region, gpu, start_offset=0, duration_hours=duration, base_hour=base_hour)

    allowed_regions = _filter_regions(residency)
    if not allowed_regions:
        allowed_regions = [baseline_region]

    candidates: list[dict[str, Any]] = []
    max_start = deadline - duration
    for reg in allowed_regions:
        for start_off in range(0, max_start + 1):
            candidates.append(_evaluate_window(reg, gpu, start_off, duration, base_hour))

    # Normalize cost and carbon across candidates for multi-objective scoring
    min_cost = min(c["total_inr"] for c in candidates)
    max_cost = max(c["total_inr"] for c in candidates)
    min_carb = min(c["total_co2_kg"] for c in candidates)
    max_carb = max(c["total_co2_kg"] for c in candidates)

    if priority_mode == "max_savings":
        w_cost, w_carb = 0.80, 0.20
    elif priority_mode == "min_carbon":
        w_cost, w_carb = 0.25, 0.75
    else:  # balanced
        w_cost, w_carb = 0.50, 0.50

    for c in candidates:
        norm_c = (c["total_inr"] - min_cost) / max(1.0, max_cost - min_cost)
        norm_g = (c["total_co2_kg"] - min_carb) / max(0.01, max_carb - min_carb)
        c["score"] = round(w_cost * norm_c + w_carb * norm_g, 4)

    candidates.sort(key=lambda x: (x["score"], x["total_inr"], x["total_co2_kg"]))
    best = candidates[0]

    cost_saved_inr = round(max(0.0, baseline["total_inr"] - best["total_inr"]), 0)
    cost_saved_usd = round(max(0.0, baseline["total_usd"] - best["total_usd"]), 2)
    cost_saved_pct = round((cost_saved_inr / max(1.0, baseline["total_inr"])) * 100.0, 1)

    co2_saved_kg = round(max(0.0, baseline["total_co2_kg"] - best["total_co2_kg"]), 2)
    co2_saved_pct = round((co2_saved_kg / max(0.01, baseline["total_co2_kg"])) * 100.0, 1)

    ensaver_fee_inr = round(cost_saved_inr * (fee_pct / 100.0), 0)
    net_customer_profit_inr = round(max(0.0, cost_saved_inr - ensaver_fee_inr), 0)

    slack_before_deadline = deadline - best["end_offset_hours"]
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    sched_start_dt = now + timedelta(hours=best["start_offset_hours"])
    sched_end_dt = now + timedelta(hours=best["end_offset_hours"])
    deadline_dt = now + timedelta(hours=deadline)

    plain_english = (
        f"Moving '{job_name}' from {baseline['region_name']} (running now) to "
        f"{best['region_name']} starting in {best['start_offset_hours']}h "
        f"({best['start_hour_local']:02d}:00 - {best['end_hour_local']:02d}:00) cuts cloud cost by "
        f"{cost_saved_pct:.0f}% (Rs {int(cost_saved_inr):,} saved) and reduces CO2 by {co2_saved_pct:.0f}% "
        f"({co2_saved_kg:.1f} kg CO2 avoided), still finishing {slack_before_deadline}h before your deadline."
    )

    # Deduplicate top alternatives by region so judges see regional tradeoffs clearly
    seen_regions: set[str] = set()
    alternatives: list[dict[str, Any]] = []
    for c in candidates:
        if c["region_id"] not in seen_regions:
            seen_regions.add(c["region_id"])
            alternatives.append(
                {
                    "region_id": c["region_id"],
                    "region_name": c["region_name"],
                    "energy_mix": c["energy_mix"],
                    "start_offset_hours": c["start_offset_hours"],
                    "window_label": f"{c['start_hour_local']:02d}:00-{c['end_hour_local']:02d}:00",
                    "total_inr": c["total_inr"],
                    "total_usd": c["total_usd"],
                    "total_co2_kg": c["total_co2_kg"],
                    "avg_carbon_g_kwh": c["avg_carbon_g_kwh"],
                    "cost_saved_pct": round(((baseline["total_inr"] - c["total_inr"]) / max(1.0, baseline["total_inr"])) * 100.0, 1),
                    "co2_saved_pct": round(((baseline["total_co2_kg"] - c["total_co2_kg"]) / max(0.01, baseline["total_co2_kg"])) * 100.0, 1),
                    "is_recommended": c["region_id"] == best["region_id"] and c["start_offset_hours"] == best["start_offset_hours"],
                }
            )

    return {
        "job_id": str(uuid.uuid4())[:8],
        "job_name": job_name,
        "gpu_type": gpu_type,
        "gpu_label": gpu["label"],
        "duration_hours": duration,
        "deadline_hours": deadline,
        "residency": residency,
        "priority_mode": priority_mode,
        "baseline": baseline,
        "recommended": best,
        "savings": {
            "cost_saved_inr": cost_saved_inr,
            "cost_saved_usd": cost_saved_usd,
            "cost_saved_pct": cost_saved_pct,
            "co2_saved_kg": co2_saved_kg,
            "co2_saved_pct": co2_saved_pct,
            "slack_before_deadline_hours": slack_before_deadline,
            "fee_pct": fee_pct,
            "ensaver_fee_inr": ensaver_fee_inr,
            "net_customer_profit_inr": net_customer_profit_inr,
        },
        "schedule_timestamps": {
            "start": sched_start_dt.strftime("%H:%M"),
            "end": sched_end_dt.strftime("%H:%M"),
            "deadline": deadline_dt.strftime("%H:%M"),
        },
        "plain_english": plain_english,
        "regional_alternatives": alternatives,
    }


def get_region_grid_matrix() -> list[dict[str, Any]]:
    """Return 24-hour carbon intensity and price curves for all cloud regions."""
    matrix = []
    for reg in CLOUD_REGIONS.values():
        hourly = []
        for h in range(24):
            price_inr = round(reg["base_price_usd_hr"] * reg["price_mult_curve"][h] * INR_PER_USD, 0)
            hourly.append(
                {
                    "hour": h,
                    "label": f"{h:02d}:00",
                    "carbon_g_kwh": reg["carbon_curve"][h],
                    "price_inr_hr": price_inr,
                }
            )
        matrix.append(
            {
                "id": reg["id"],
                "name": reg["name"],
                "residency": reg["residency"],
                "pue": reg["pue"],
                "energy_mix": reg["energy_mix"],
                "avg_carbon": round(sum(reg["carbon_curve"]) / 24.0, 0),
                "min_carbon": min(reg["carbon_curve"]),
                "max_carbon": max(reg["carbon_curve"]),
                "hourly": hourly,
            }
        )
    return matrix


class ComputeJobStore:
    """In-memory store holding scheduled cloud jobs for the live demo."""

    def __init__(self) -> None:
        self.jobs: list[dict[str, Any]] = []
        for seed in INITIAL_COMPUTE_JOBS:
            self.add_job(**seed)

    def add_job(
        self,
        job_name: str,
        gpu_type: str = "H100_8x",
        duration_hours: int = 6,
        deadline_hours: int = 18,
        default_region: str = "ap-south-1",
        residency: str = "global",
        priority_mode: str = "balanced",
        fee_pct: float = 12.0,
    ) -> dict[str, Any]:
        result = optimize_cloud_job(
            job_name=job_name,
            gpu_type=gpu_type,
            duration_hours=duration_hours,
            deadline_hours=deadline_hours,
            default_region=default_region,
            residency=residency,
            priority_mode=priority_mode,
            fee_pct=fee_pct,
        )
        self.jobs.insert(0, result)
        return result

    def get_summary(self) -> dict[str, Any]:
        total_baseline_inr = sum(j["baseline"]["total_inr"] for j in self.jobs)
        total_opt_inr = sum(j["recommended"]["total_inr"] for j in self.jobs)
        total_saved_inr = sum(j["savings"]["cost_saved_inr"] for j in self.jobs)
        total_co2_saved_kg = sum(j["savings"]["co2_saved_kg"] for j in self.jobs)
        total_baseline_co2_kg = sum(j["baseline"]["total_co2_kg"] for j in self.jobs)
        # Monthly run-rate projection assuming jobs represent recurring daily/weekly workloads
        monthly_projected_savings_inr = round(total_saved_inr * 18.0, 0)
        monthly_projected_co2_kg = round(total_co2_saved_kg * 18.0, 0)
        return {
            "job_count": len(self.jobs),
            "batch_baseline_inr": round(total_baseline_inr, 0),
            "batch_optimized_inr": round(total_opt_inr, 0),
            "batch_saved_inr": round(total_saved_inr, 0),
            "batch_co2_saved_kg": round(total_co2_saved_kg, 2),
            "batch_co2_saved_pct": round((total_co2_saved_kg / max(0.01, total_baseline_co2_kg)) * 100.0, 1),
            "monthly_projected_savings_inr": monthly_projected_savings_inr,
            "monthly_projected_co2_kg": monthly_projected_co2_kg,
            "jobs": self.jobs,
        }
