"""Pure-Python REST API and static frontend server for Ensaver."""

from __future__ import annotations

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .business_engine import compute_business_economics
from .compute_engine import ComputeJobStore, get_region_grid_matrix, optimize_cloud_job
from .sample_data import BUILDING_PROFILES, CLOUD_REGIONS, GPU_PROFILES
from .sites_engine import analyze_building, parse_telemetry_csv

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
SAMPLE_CSV_DIR = ROOT_DIR / "sample_csv"


class AppState:
    """Shared in-memory state for the demo session."""

    def __init__(self) -> None:
        self.compute_store = ComputeJobStore()
        self.custom_csv_rows: list[dict[str, Any]] | None = None
        self.custom_site_name: str | None = None


STATE = AppState()


class EnsaverHandler(BaseHTTPRequestHandler):
    """HTTP handler serving static UI files and JSON REST endpoints."""

    server_version = "Ensaver/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        # Keep console output crisp and readable during live pitch
        pass

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def _serve_file(self, file_path: Path) -> None:
        if not file_path.exists() or not file_path.is_file():
            self._send_json(404, {"error": "File not found"})
            return
        mime, _ = mimetypes.guess_type(str(file_path))
        if file_path.suffix == ".csv":
            mime = "text/csv; charset=utf-8"
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            self._send_json(200, {"status": "ok", "product": "Ensaver"})
            return

        if path == "/api/overview":
            site_analysis = analyze_building("cold_storage")
            compute_summary = self.server.state.compute_store.get_summary()
            economics = compute_business_economics(
                sites_monthly_savings_inr=site_analysis["summary"]["potential_monthly_savings_inr"],
                compute_monthly_savings_inr=compute_summary["monthly_projected_savings_inr"],
            )
            self._send_json(
                200,
                {
                    "profiles": list(BUILDING_PROFILES.values()),
                    "regions": list(CLOUD_REGIONS.values()),
                    "gpus": GPU_PROFILES,
                    "default_site": site_analysis,
                    "compute": compute_summary,
                    "region_matrix": get_region_grid_matrix(),
                    "business": economics,
                },
            )
            return

        if path == "/api/compute/state":
            self._send_json(
                200,
                {
                    "compute": self.server.state.compute_store.get_summary(),
                    "region_matrix": get_region_grid_matrix(),
                },
            )
            return

        if path.startswith("/sample_csv/"):
            rel = path.replace("/sample_csv/", "", 1)
            safe_path = (SAMPLE_CSV_DIR / rel).resolve()
            if SAMPLE_CSV_DIR.resolve() in safe_path.parents:
                self._serve_file(safe_path)
                return

        if path == "/" or path == "/index.html":
            self._serve_file(FRONTEND_DIR / "index.html")
            return

        safe_frontend = (FRONTEND_DIR / path.lstrip("/")).resolve()
        if FRONTEND_DIR.resolve() in safe_frontend.parents:
            self._serve_file(safe_frontend)
            return

        self._send_json(404, {"error": f"Unknown route: {path}"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json(400, {"error": f"Invalid JSON body: {exc}"})
            return

        try:
            if path == "/api/sites/analyze":
                site_id = body.get("site_id", "cold_storage")
                applied_fixes = body.get("applied_fixes", [])
                stress = float(body.get("compressor_stress_pct", 0.0))
                use_custom = bool(body.get("use_custom_csv", False))

                custom_rows = self.server.state.custom_csv_rows if use_custom else None
                custom_name = self.server.state.custom_site_name if use_custom else None
                result = analyze_building(
                    site_id=site_id,
                    custom_rows=custom_rows,
                    applied_fixes=applied_fixes,
                    compressor_stress_pct=stress,
                    custom_site_name=custom_name,
                )
                self._send_json(200, result)
                return

            if path == "/api/sites/upload-csv":
                csv_text = body.get("csv_text", "")
                site_name = body.get("site_name") or "Uploaded Facility Meter CSV"
                rows = parse_telemetry_csv(csv_text)
                self.server.state.custom_csv_rows = rows
                self.server.state.custom_site_name = site_name
                result = analyze_building(
                    site_id="cold_storage",
                    custom_rows=rows,
                    applied_fixes=body.get("applied_fixes", []),
                    custom_site_name=site_name,
                )
                self._send_json(200, result)
                return

            if path == "/api/compute/schedule":
                action = body.get("action", "preview")
                kwargs = {
                    "job_name": (body.get("job_name") or "Custom AI Workload").strip(),
                    "gpu_type": body.get("gpu_type", "H100_8x"),
                    "duration_hours": int(body.get("duration_hours", 6)),
                    "deadline_hours": int(body.get("deadline_hours", 18)),
                    "default_region": body.get("default_region", "ap-south-1"),
                    "residency": body.get("residency", "global"),
                    "priority_mode": body.get("priority_mode", "balanced"),
                    "fee_pct": float(body.get("fee_pct", 12.0)),
                }
                if action == "submit":
                    job = self.server.state.compute_store.add_job(**kwargs)
                    self._send_json(
                        200,
                        {
                            "job": job,
                            "compute": self.server.state.compute_store.get_summary(),
                        },
                    )
                else:
                    preview = optimize_cloud_job(**kwargs)
                    self._send_json(200, {"job": preview})
                return

            if path == "/api/compute/reset":
                self.server.state.compute_store = ComputeJobStore()
                self._send_json(
                    200,
                    {"compute": self.server.state.compute_store.get_summary()},
                )
                return

            if path == "/api/business/simulate":
                econ = compute_business_economics(
                    sites_monthly_savings_inr=float(body.get("sites_monthly_savings_inr", 64000)),
                    compute_monthly_savings_inr=float(body.get("compute_monthly_savings_inr", 140000)),
                    sites_pricing_mode=body.get("sites_pricing_mode", "gain_share"),
                    sites_flat_fee_inr=float(body.get("sites_flat_fee_inr", 5500)),
                    sites_share_pct=float(body.get("sites_share_pct", 18.0)),
                    compute_subscription_inr=float(body.get("compute_subscription_inr", 12000)),
                    compute_share_pct=float(body.get("compute_share_pct", 12.0)),
                    num_buildings=int(body.get("num_buildings", 1)),
                    total_sites_customers=int(body.get("total_sites_customers", 40)),
                    total_compute_customers=int(body.get("total_compute_customers", 25)),
                )
                self._send_json(200, econ)
                return

            self._send_json(404, {"error": f"Unknown route: {path}"})
        except ValueError as ve:
            self._send_json(400, {"error": str(ve)})
        except Exception as exc:
            self._send_json(500, {"error": f"Server error: {exc}"})


class EnsaverHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying shared Ensaver state."""

    def __init__(self, server_address: tuple[str, int], handler_cls: type[EnsaverHandler]) -> None:
        self.state = AppState()
        super().__init__(server_address, handler_cls)


def run_server(host: str = "127.0.0.1", port: int = 8765) -> EnsaverHTTPServer:
    """Create and return the configured HTTP server instance."""
    return EnsaverHTTPServer((host, port), EnsaverHandler)
