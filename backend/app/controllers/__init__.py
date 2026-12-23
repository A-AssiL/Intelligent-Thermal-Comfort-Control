"""Heating controllers and shared interface."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .base_controller import BaseController, ControlDecision, ControlInput, OperatingMode
from .occupancy_aware import OccupancyAwareController
from .thermostat import ConventionalThermostat

if TYPE_CHECKING:
    from ..config import ExperimentConfig

CONTROLLER_IDS: tuple[str, ...] = ("thermostat", "occupancy_aware")
CONTROLLER_DISPLAY_NAMES: dict[str, str] = {
    ConventionalThermostat.controller_id: ConventionalThermostat.display_name,
    OccupancyAwareController.controller_id: OccupancyAwareController.display_name,
}


def create_controller(controller_id: str, config: "ExperimentConfig") -> BaseController:
    """Instantiate a controller by id using the matching part of ``config``."""
    minimum_switch_interval_s = config.controllers.minimum_switch_interval_s
    if controller_id == ConventionalThermostat.controller_id:
        return ConventionalThermostat(
            config.controllers.thermostat,
            minimum_switch_interval_s,
        )
    if controller_id == OccupancyAwareController.controller_id:
        return OccupancyAwareController(
            config.controllers.occupancy_aware,
            minimum_switch_interval_s,
        )
    raise ValueError(
        f"Unknown controller id {controller_id!r}; expected one of {CONTROLLER_IDS}."
    )


__all__ = [
    "BaseController",
    "CONTROLLER_DISPLAY_NAMES",
    "CONTROLLER_IDS",
    "ControlDecision",
    "ControlInput",
    "ConventionalThermostat",
    "OccupancyAwareController",
    "OperatingMode",
    "create_controller",
]
