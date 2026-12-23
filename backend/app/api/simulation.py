"""Simulation, comparison, validation and robustness endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi import HTTPException
from fastapi.responses import FileResponse
import json
from pathlib import Path

from ..config import ExperimentConfig, load_default_config
from ..schemas import (
    ComparisonResponse,
    ExperimentRequest,
    RobustnessResponse,
    SimulationRequest,
    SimulationResponse,
    ValidationResponse,
)
from ..simulation.engine import run_comparison, run_simulation
from ..validation.model_validation import run_model_validation
from ..validation.robustness import run_robustness_experiments

router = APIRouter(prefix="/api", tags=["simulation"])
PROJECT_ROOT = Path(__file__).resolve().parents[3]
RECOVERY_SUMMARY_PATH = PROJECT_ROOT / "data" / "results" / "recovery_test.json"
RECOVERY_CSV_PATH = PROJECT_ROOT / "data" / "results" / "recovery_test.csv"
RECOVERY_PLOT_PATH = PROJECT_ROOT / "reports" / "recovery_test.png"


def _resolve_config(config: ExperimentConfig | None) -> ExperimentConfig:
    return config if config is not None else load_default_config()


@router.post("/simulate", response_model=SimulationResponse, summary="Run a closed-loop simulation")
def simulate(request: SimulationRequest) -> dict:
    """Run the selected controller on the supplied configuration (or the defaults)."""
    config = _resolve_config(request.config)
    return run_simulation(config, request.controller).to_dict()


@router.post("/compare", response_model=ComparisonResponse, summary="Run both controllers and compare")
def compare(request: ExperimentRequest | None = None) -> dict:
    """Run both controllers under identical conditions and return series, metrics and summary."""
    config = _resolve_config(request.config if request is not None else None)
    return run_comparison(config)


@router.post("/validate", response_model=ValidationResponse, summary="Run physical model validation")
def validate(request: ExperimentRequest | None = None) -> dict:
    """Run physical checks, analytical comparison and time-step sensitivity analysis."""
    config = _resolve_config(request.config if request is not None else None)
    return run_model_validation(config)


@router.post("/robustness", response_model=RobustnessResponse, summary="Run robustness experiments")
def robustness(request: ExperimentRequest | None = None) -> dict:
    """Run sensor-noise robustness and heating-power limitation experiments for both controllers."""
    config = _resolve_config(request.config if request is not None else None)
    return run_robustness_experiments(config)


@router.get("/recovery", summary="Return the saved power-limit recovery experiment")
def recovery() -> dict:
    if not RECOVERY_SUMMARY_PATH.is_file():
        raise HTTPException(
            status_code=404,
            detail="Recovery results are unavailable. Run scripts/recovery_test.py.",
        )
    try:
        return json.loads(RECOVERY_SUMMARY_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Recovery summary could not be loaded.") from exc


@router.get("/recovery/csv", summary="Download the recovery experiment CSV")
def recovery_csv() -> FileResponse:
    if not RECOVERY_CSV_PATH.is_file():
        raise HTTPException(status_code=404, detail="Recovery CSV is unavailable.")
    return FileResponse(RECOVERY_CSV_PATH, media_type="text/csv", filename="recovery_test.csv")


@router.get("/recovery/plot", summary="Open the recovery experiment plot")
def recovery_plot() -> FileResponse:
    if not RECOVERY_PLOT_PATH.is_file():
        raise HTTPException(status_code=404, detail="Recovery plot is unavailable.")
    return FileResponse(RECOVERY_PLOT_PATH, media_type="image/png", filename="recovery_test.png")
