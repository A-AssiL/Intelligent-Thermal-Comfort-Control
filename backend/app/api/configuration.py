"""Configuration and health endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import __version__
from ..config import ExperimentConfig, load_default_config
from ..controllers import CONTROLLER_DISPLAY_NAMES, CONTROLLER_IDS
from ..schemas import HealthResponse, ScenarioListResponse
from ..simulation.scenarios import DEFAULT_SCENARIO_ID, list_scenarios

router = APIRouter(prefix="/api", tags=["configuration"])


@router.get("/health", response_model=HealthResponse, summary="Check backend availability")
def health() -> HealthResponse:
    """Liveness probe used by the dashboard to show the backend status."""
    try:
        scenario_count = len(list_scenarios())
    except (ValueError, OSError):
        scenario_count = 0
    return HealthResponse(
        status="ok",
        service="Intelligent Thermal Comfort Control API",
        version=__version__,
        controllers=[
            {"id": controller_id, "name": CONTROLLER_DISPLAY_NAMES[controller_id]}
            for controller_id in CONTROLLER_IDS
        ],
        scenario_count=scenario_count,
        default_scenario_id=DEFAULT_SCENARIO_ID,
    )


@router.get("/config", response_model=ExperimentConfig, summary="Return the default configuration")
def default_configuration() -> ExperimentConfig:
    """Return the validated content of ``config/default.json``."""
    return load_default_config()


@router.get("/scenarios", response_model=ScenarioListResponse, summary="Return available scenario presets")
def scenarios() -> ScenarioListResponse:
    """Return all scenario presets (default values merged with their overrides)."""
    try:
        presets = list_scenarios()
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=500, detail=f"Scenario configuration error: {exc}") from exc
    return ScenarioListResponse(scenarios=presets)
