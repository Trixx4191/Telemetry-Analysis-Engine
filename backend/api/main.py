"""
Phase 0 API: load a session (synthetic for now, FastF1 once you have
network access) and return detected corners + the speed trace, ready
for the frontend to plot.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.adapters.synthetic import SyntheticAdapter
from backend.modules.driver_performance import (
    compute_consistency_report,
    compute_lap_driver_report,
)
from backend.modules.vehicle_balance import compute_lap_balance_report
from backend.pipeline.segmentation import segment_corners

app = FastAPI(title="Telemetry Analysis Engine", version="0.1.0-phase0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten before real deployment
    allow_methods=["*"],
    allow_headers=["*"],
)

# in-memory session store for phase 0 — replace with DuckDB/Postgres in later phases
_sessions: dict[str, object] = {}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/sessions/synthetic")
def create_synthetic_session(n_corners: int = 3, n_laps: int = 1, noise_std: float = 0.0):
    session = SyntheticAdapter().load(n_corners=n_corners, n_laps=n_laps, noise_std=noise_std)
    session_id = "synthetic-latest"
    _sessions[session_id] = session
    return {"session_id": session_id, "n_laps": len(session.laps)}


@app.get("/sessions/{session_id}/laps/{lap_number}/driver-report")
def get_driver_report(session_id: str, lap_number: int):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")
    lap = next((l for l in session.laps if l.lap_number == lap_number), None)
    if lap is None:
        raise HTTPException(404, "lap not found")

    corners = segment_corners(lap)
    metrics = compute_lap_driver_report(lap, corners)
    return {"lap_number": lap_number, "corners": [m.__dict__ for m in metrics]}


@app.get("/sessions/{session_id}/balance-report")
def get_balance_report(session_id: str, lap_number: int = 1):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")
    lap = next((l for l in session.laps if l.lap_number == lap_number), None)
    if lap is None:
        raise HTTPException(404, "lap not found")

    corners = segment_corners(lap)
    balance = compute_lap_balance_report(lap, corners)
    return {
        "lap_number": lap_number,
        "corners": [
            {
                "corner_index": b.corner_index,
                "entry": b.entry.__dict__,
                "mid": b.mid.__dict__,
                "exit": b.exit.__dict__,
                "calibration_k": b.calibration_k,
                "confidence": b.confidence,
            }
            for b in balance
        ],
    }


@app.get("/sessions/{session_id}/consistency-report")
def get_consistency_report(session_id: str):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")

    per_lap_metrics = []
    for lap in session.laps:
        corners = segment_corners(lap)
        per_lap_metrics.append(compute_lap_driver_report(lap, corners))

    consistency = compute_consistency_report(per_lap_metrics)
    return {"corners": [c.__dict__ for c in consistency]}


@app.get("/sessions/{session_id}/laps/{lap_number}/corners")
def get_corners(session_id: str, lap_number: int):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")

    lap = next((l for l in session.laps if l.lap_number == lap_number), None)
    if lap is None:
        raise HTTPException(404, "lap not found")

    corners = segment_corners(lap)
    return {
        "lap_number": lap_number,
        "lap_time": lap.lap_time,
        "data_quality": lap.data_quality.model_dump(),
        "corners": [
            {
                "corner_index": c.corner_index,
                "braking_start_idx": c.braking_start_idx,
                "turn_in_idx": c.turn_in_idx,
                "apex_idx": c.apex_idx,
                "exit_idx": c.exit_idx,
                "full_throttle_idx": c.full_throttle_idx,
                "min_speed_kmh": c.min_speed_kmh,
            }
            for c in corners
        ],
    }


@app.get("/sessions/{session_id}/laps/{lap_number}/trace")
def get_trace(session_id: str, lap_number: int):
    """Speed trace for plotting — this is what the frontend chart consumes."""
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")

    lap = next((l for l in session.laps if l.lap_number == lap_number), None)
    if lap is None:
        raise HTTPException(404, "lap not found")

    return {
        "t": [f.t for f in lap.frames],
        "distance": [f.distance for f in lap.frames],
        "speed": [f.speed for f in lap.frames],
        "throttle": [f.throttle for f in lap.frames],
        "brake": [f.brake for f in lap.frames],
        "steering_angle": [f.steering_angle for f in lap.frames],
    }
