"""Shared controller interface.

The simulation engine only ever talks to controllers through this interface.
Both strategies receive the exact same ``ControlInput`` (measured temperature,
time, occupancy, outdoor temperature and plant limits) and return a
``ControlDecision`` containing a binary heater command.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import ClassVar


class OperatingMode(str, Enum):
    """Human-readable operating mode of a controller."""

    HEATING = "heating"
    MAINTAINING = "maintaining"
    SETBACK = "setback"
    PREHEATING = "preheating"
    IDLE = "idle"


@dataclass(frozen=True)
class ControlInput:
    """Everything a controller is allowed to know at one time step.

    No future outdoor temperature, no true room temperature and no future
    occupancy state is provided - only the explicitly scheduled next occupied
    start (``seconds_until_next_occupied``).
    """

    time_seconds: float
    measured_temperature_c: float
    outdoor_temperature_c: float
    occupied: bool
    seconds_until_next_occupied: float | None
    max_heater_thermal_power_w: float
    thermal_resistance_k_per_w: float
    thermal_capacitance_j_per_k: float
    internal_heat_gains_w: float


@dataclass(frozen=True)
class ControlDecision:
    """Result of one controller evaluation."""

    heater_on: bool
    target_temperature_c: float
    mode: OperatingMode
    reason: str
    preheat_target_reachable: bool | None = None
    estimated_heating_time_s: float | None = None


class BaseController(ABC):
    """Abstract base class for all heating controllers."""

    controller_id: ClassVar[str] = ""
    display_name: ClassVar[str] = ""
    _applied_on: bool = False
    _last_switch_s: float | None = None

    def __init__(self, minimum_switch_interval_s: float = 300.0) -> None:
        if (
            isinstance(minimum_switch_interval_s, bool)
            or not isinstance(minimum_switch_interval_s, (int, float))
            or minimum_switch_interval_s < 0
        ):
            raise ValueError("minimum_switch_interval_s must be non-negative.")
        self._minimum_switch_interval_s = float(minimum_switch_interval_s)
        self._decision: ControlDecision | None = None

    def _limit_switching(self, wanted_on: bool, now_s: float) -> bool:
        """Block a change that comes too soon after the previous one."""
        if wanted_on != self._applied_on:
            too_soon = (
                self._last_switch_s is not None
                and now_s - self._last_switch_s < self._minimum_switch_interval_s
            )
            if not too_soon:
                self._applied_on = wanted_on
                self._last_switch_s = now_s
        return self._applied_on

    # ----------------------------------------------------------- properties
    @property
    def name(self) -> str:
        """Display name of the controller."""
        return self.display_name

    @property
    def last_decision(self) -> ControlDecision | None:
        return self._decision

    @property
    def heater_command(self) -> bool:
        """Current binary heater command (OFF before the first decision)."""
        return self._decision.heater_on if self._decision is not None else False

    @property
    def operating_mode(self) -> OperatingMode | None:
        """Current operating mode (``None`` before the first decision)."""
        return self._decision.mode if self._decision is not None else None

    @property
    @abstractmethod
    def target_temperature_c(self) -> float:
        """Currently active target temperature (°C)."""

    @property
    @abstractmethod
    def configuration(self) -> dict[str, float]:
        """Controller parameters as a plain dictionary."""

    # -------------------------------------------------------------- actions
    def reset(self) -> None:
        """Clear all memory (controller state) before a new simulation."""
        self._decision = None
        self._reset_state()
        self._applied_on = False
        self._last_switch_s = None


    def _reset_state(self) -> None:
        """Hook for subclasses that keep internal state."""

    @abstractmethod
    def decide(self, inputs: ControlInput) -> ControlDecision:
        """Evaluate the current conditions and return a heater command."""

    def _record(self, decision: ControlDecision) -> ControlDecision:
        self._decision = decision
        return decision
