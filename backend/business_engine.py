"""Unified Ensaver business model, 4-step flywheel, and M&V proof engine."""

from __future__ import annotations

from typing import Any


FOUR_STEP_FLYWHEEL = [
    {
        "step": 1,
        "name": "Measure Usage",
        "sites_desc": "Ingest smart-meter & sub-meter telemetry (compressor, chiller, lighting, peak load) every 15 mins.",
        "compute_desc": "Track GPU/CPU job runtime, regional spot pricing, PUE, and real-time grid carbon intensity.",
    },
    {
        "step": 2,
        "name": "Find Waste",
        "sites_desc": "Detect degraded compressors, night vampire loads, and expensive peak-tariff overlaps automatically.",
        "compute_desc": "Spot non-urgent AI/batch jobs running in coal-heavy regions or high-cost peak windows.",
    },
    {
        "step": 3,
        "name": "Shift or Fix It",
        "sites_desc": "Alert facility owners in plain English with exact rupee impact so maintenance fixes the root cause.",
        "compute_desc": "Auto-move flexible jobs to cheaper, greener regions & off-peak hours before the deadline.",
    },
    {
        "step": 4,
        "name": "Prove the Savings",
        "sites_desc": "Weather- & occupancy-normalized M&V ledger proves exact Rs and CO2 saved on the monthly bill.",
        "compute_desc": "Job-by-job counterfactual audit proves exact cloud Rs saved & gCO2 avoided vs default region.",
    },
]


def compute_business_economics(
    sites_monthly_savings_inr: float,
    compute_monthly_savings_inr: float,
    sites_pricing_mode: str = "gain_share",  # "flat_saas" | "gain_share"
    sites_flat_fee_inr: float = 5500.0,
    sites_share_pct: float = 18.0,
    compute_subscription_inr: float = 12000.0,
    compute_share_pct: float = 12.0,
    num_buildings: int = 1,
    total_sites_customers: int = 40,
    total_compute_customers: int = 25,
) -> dict[str, Any]:
    """
    Calculate per-customer ROI ("Customers pay because we save them more than we charge")
    and Ensaver SaaS + Gain-Share ARR projections.
    """
    gross_sites_save = max(0.0, sites_monthly_savings_inr) * max(1, num_buildings)
    gross_compute_save = max(0.0, compute_monthly_savings_inr)

    if sites_pricing_mode == "flat_saas":
        sites_fee = sites_flat_fee_inr * max(1, num_buildings)
    else:
        sites_fee = gross_sites_save * (sites_share_pct / 100.0)

    compute_fee = compute_subscription_inr + (gross_compute_save * (compute_share_pct / 100.0))

    # Ensure sensible guardrails for display if gross savings = 0
    total_gross_savings = gross_sites_save + gross_compute_save
    total_ensaver_fee = sites_fee + compute_fee
    net_customer_profit = total_gross_savings - total_ensaver_fee
    roi_multiple = round(total_gross_savings / max(1.0, total_ensaver_fee), 1)

    # Startup scale projection (ARR)
    avg_sites_rev_per_cust = sites_fee / max(1, num_buildings)
    avg_compute_rev_per_cust = compute_fee
    monthly_platform_mrr = (total_sites_customers * avg_sites_rev_per_cust) + (
        total_compute_customers * avg_compute_rev_per_cust
    )
    annual_arr_inr = round(monthly_platform_mrr * 12.0, 0)

    return {
        "flywheel": FOUR_STEP_FLYWHEEL,
        "customer_roi": {
            "gross_sites_savings_inr": round(gross_sites_save, 0),
            "gross_compute_savings_inr": round(gross_compute_save, 0),
            "total_gross_savings_inr": round(total_gross_savings, 0),
            "sites_fee_inr": round(sites_fee, 0),
            "compute_fee_inr": round(compute_fee, 0),
            "total_ensaver_fee_inr": round(total_ensaver_fee, 0),
            "net_customer_kept_inr": round(net_customer_profit, 0),
            "customer_keeps_pct": round(
                (max(0.0, net_customer_profit) / max(1.0, total_gross_savings)) * 100.0, 1
            ),
            "roi_multiple": roi_multiple,
        },
        "startup_scale": {
            "total_sites_customers": total_sites_customers,
            "total_compute_customers": total_compute_customers,
            "mrr_inr": round(monthly_platform_mrr, 0),
            "arr_inr": annual_arr_inr,
            "arr_crores": round(annual_arr_inr / 10_000_000.0, 2),
        },
    }
