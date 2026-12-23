"""Scenario presets and helpers describing experiment conditions."""
from __future__ import annotations

from typing import Any

from ..config import ExperimentConfig, Scenario, apply_overrides, load_default_config, load_scenarios

DEFAULT_SCENARIO_ID = "default_24h"


def list_scenarios() -> list[Scenario]:
    """Return all scenario presets from ``config/scenarios.json``."""
    return load_scenarios()


def get_scenario(scenario_id: str) -> Scenario:
    """Return one scenario preset by id or raise ``ValueError``."""
    for scenario in load_scenarios():
        if scenario.id == scenario_id:
            return scenario
    known = ", ".join(item.id for item in load_scenarios())
    raise ValueError(f"Unknown scenario id {scenario_id!r}; available scenarios: {known}.")


def describe_experiment(config: ExperimentConfig) -> dict[str, Any]:
    """Key experimental conditions used to prove that both runs are comparable."""
    simulation = config.simulation
    return {
        "initial_indoor_temperature_c": config.physical.initial_indoor_temperature_c,
        "outdoor_temperature": simulation.outdoor_temperature.model_dump(mode="json"),
        "occupancy_schedule": [period.model_dump(mode="json") for period in simulation.occupancy_schedule],
        "duration_hours": simulation.duration_hours,
        "time_step_seconds": simulation.time_step_seconds,
        "sensor": simulation.sensor.model_dump(mode="json"),
        "comfort_band_c": {"lower_c": config.comfort.lower_c, "upper_c": config.comfort.upper_c},
    }


__all__ = [
    "DEFAULT_SCENARIO_ID",
    "apply_overrides",
    "describe_experiment",
    "get_scenario",
    "list_scenarios",
    "load_default_config",
]
