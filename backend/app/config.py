"""Configuration schema, JSON loading and override helpers.

All physical and controller parameters live in ``config/*.json``. This module
validates them with Pydantic and rejects physically or numerically invalid
combinations before a simulation is allowed to start.
"""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .models.environment import OccupancySchedule, parse_clock_minutes

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
DEFAULT_CONFIG_PATH = CONFIG_DIR / "default.json"
SCENARIOS_PATH = CONFIG_DIR / "scenarios.json"


class PhysicalConfig(BaseModel):
    """Physical parameters of the single-zone thermal plant."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    initial_indoor_temperature_c: float = Field(
        ge=-20.0, le=50.0, description="Indoor air temperature at t = 0 (°C)."
    )
    thermal_resistance_k_per_w: float = Field(
        gt=0.0, le=10.0, description="Thermal resistance R between room and outdoor air (K/W)."
    )
    thermal_capacitance_j_per_k: float = Field(
        ge=1.0e4, le=1.0e9, description="Lumped thermal capacitance C of the room (J/K)."
    )
    heater_power_w: float = Field(
        ge=0.0, le=20000.0, description="Maximum electrical heating power P_h (W)."
    )
    heater_efficiency: float = Field(
        gt=0.0, le=1.0, description="Heating efficiency eta (dimensionless, 0 < eta <= 1)."
    )
    internal_heat_gains_w: float = Field(
        ge=0.0, le=5000.0, description="Constant internal heat gains Q_int (W)."
    )


class OutdoorTemperatureConfig(BaseModel):
    """Outdoor temperature profile configuration."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    profile: Literal["constant", "daily_sine"] = Field(
        description="'constant' or 'daily_sine' (periodic 24 h cosine)."
    )
    constant_temperature_c: float = Field(
        ge=-50.0, le=50.0, description="Outdoor temperature used when profile = 'constant' (°C)."
    )
    mean_temperature_c: float = Field(
        ge=-50.0, le=50.0, description="Daily mean outdoor temperature when profile = 'daily_sine' (°C)."
    )
    amplitude_c: float = Field(
        ge=0.0, le=30.0, description="Half peak-to-peak amplitude of the daily sine (°C)."
    )
    peak_hour: float = Field(
        ge=0.0, le=24.0, description="Clock hour at which the daily sine peaks (h)."
    )


class OccupancyPeriod(BaseModel):
    """One occupied interval inside a 24 h day."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    start: str = Field(description="Start time, 24-hour HH:MM.")
    end: str = Field(description="End time, 24-hour HH:MM. If end <= start the period wraps past midnight.")

    @field_validator("start", "end")
    @classmethod
    def _validate_clock(cls, value: str) -> str:
        minutes = parse_clock_minutes(value)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"


class SensorConfig(BaseModel):
    """Temperature sensor configuration."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    noise_std_c: float = Field(ge=0.0, le=5.0, description="Standard deviation of Gaussian sensor noise sigma (°C); 0 disables noise.")
    bias_c: float = Field(ge=-5.0, le=5.0, description="Constant sensor bias b (°C).")
    seed: int = Field(ge=0, le=2_147_483_647, description="Random seed for reproducible noise sequences.")


class SimulationConfig(BaseModel):
    """Time discretisation, environment and sensor settings."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    duration_hours: float = Field(ge=1.0, le=168.0, description="Simulated duration (h).")
    time_step_seconds: float = Field(ge=1.0, le=3600.0, description="Simulation time step dt (s).")
    outdoor_temperature: OutdoorTemperatureConfig
    occupancy_schedule: list[OccupancyPeriod] = Field(
        min_length=1, description="Daily repeating occupied periods (at least one)."
    )
    sensor: SensorConfig

    @field_validator("occupancy_schedule")
    @classmethod
    def _validate_schedule(cls, periods: list[OccupancyPeriod]) -> list[OccupancyPeriod]:
        try:
            OccupancySchedule([(period.start, period.end) for period in periods])
        except ValueError as exc:
            raise ValueError(f"Invalid occupancy schedule: {exc}") from exc
        return periods


class ComfortConfig(BaseModel):
    """Occupied comfort band used for evaluation (never for control)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    lower_c: float = Field(ge=5.0, le=35.0, description="Lower occupied comfort limit (°C).")
    upper_c: float = Field(ge=5.0, le=35.0, description="Upper occupied comfort limit (°C).")

    @model_validator(mode="after")
    def _check_band(self) -> "ComfortConfig":
        if self.lower_c >= self.upper_c:
            raise ValueError("comfort.lower_c must be strictly lower than comfort.upper_c.")
        return self


class ThermostatConfig(BaseModel):
    """Parameters of the conventional thermostat with hysteresis."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    setpoint_c: float = Field(ge=5.0, le=35.0, description="Fixed comfort setpoint (°C).")
    lower_threshold_c: float = Field(ge=5.0, le=35.0, description="Lower switching threshold; heating turns ON below it (°C).")
    upper_threshold_c: float = Field(ge=5.0, le=35.0, description="Upper switching threshold; heating turns OFF above it (°C).")

    @model_validator(mode="after")
    def _check_thresholds(self) -> "ThermostatConfig":
        if not (self.lower_threshold_c < self.setpoint_c < self.upper_threshold_c):
            raise ValueError(
                "thermostat thresholds must satisfy lower_threshold_c < setpoint_c < upper_threshold_c."
            )
        return self


class OccupancyAwareConfig(BaseModel):
    """Parameters of the occupancy-aware intelligent controller."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    occupied_setpoint_c: float = Field(ge=5.0, le=35.0, description="Comfort target while occupied (°C).")
    setback_setpoint_c: float = Field(ge=5.0, le=35.0, description="Reduced target while unoccupied (°C).")
    occupied_hysteresis_band_c: float = Field(ge=0.05, le=5.0, description="Half-width of the hysteresis band around the occupied setpoint (°C).")
    unoccupied_hysteresis_band_c: float = Field(ge=0.05, le=5.0, description="Half-width of the hysteresis band around the setback setpoint (°C).")
    preheat_lead_time_minutes: float = Field(ge=0.0, le=720.0, description="Earliest time before occupancy at which preheating may start (min).")

    @model_validator(mode="after")
    def _check_setpoints(self) -> "OccupancyAwareConfig":
        if self.setback_setpoint_c > self.occupied_setpoint_c:
            raise ValueError("setback_setpoint_c must not exceed occupied_setpoint_c.")
        return self


class ControllersConfig(BaseModel):
    """Both controller configurations."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    minimum_switch_interval_s: float = Field(
        ge=0.0,
        le=3600.0,
        description="Minimum time between heater switching changes for both controllers (s).",
    )
    thermostat: ThermostatConfig
    occupancy_aware: OccupancyAwareConfig


class ExperimentConfig(BaseModel):
    """Complete, validated configuration of one experiment."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    physical: PhysicalConfig
    simulation: SimulationConfig
    comfort: ComfortConfig
    controllers: ControllersConfig

    @model_validator(mode="after")
    def _check_numerical_setup(self) -> "ExperimentConfig":
        tau = self.physical.thermal_resistance_k_per_w * self.physical.thermal_capacitance_j_per_k
        time_step = self.simulation.time_step_seconds
        if time_step >= 2.0 * tau:
            raise ValueError(
                f"time_step_seconds={time_step:g} s is numerically unstable for R*C={tau:g} s "
                "(Forward Euler requires time_step_seconds < 2*R*C)."
            )
        duration_s = self.simulation.duration_hours * 3600.0
        if time_step > duration_s:
            raise ValueError("time_step_seconds must not exceed the total simulation duration.")
        return self


class Scenario(BaseModel):
    """A named, fully validated scenario preset."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    name: str
    description: str
    config: ExperimentConfig


class _ScenarioFileEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = ""
    overrides: dict[str, Any] = Field(default_factory=dict)


def _read_json(path: Path) -> Any:
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def deep_merge(base: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge ``overrides`` into a deep copy of ``base``."""
    merged = deepcopy(base)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def load_default_config() -> ExperimentConfig:
    """Load and validate ``config/default.json``."""
    return ExperimentConfig.model_validate(_read_json(DEFAULT_CONFIG_PATH))


def apply_overrides(config: ExperimentConfig, overrides: dict[str, Any]) -> ExperimentConfig:
    """Return a new validated config with nested ``overrides`` applied."""
    merged = deep_merge(config.model_dump(mode="json"), overrides)
    return ExperimentConfig.model_validate(merged)


def load_scenarios() -> list[Scenario]:
    """Load scenario presets from ``config/scenarios.json`` on top of the default config."""
    default_raw = _read_json(DEFAULT_CONFIG_PATH)
    raw = _read_json(SCENARIOS_PATH)
    entries = raw.get("scenarios") if isinstance(raw, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ValueError("config/scenarios.json must contain a non-empty 'scenarios' list.")
    scenarios: list[Scenario] = []
    seen: set[str] = set()
    for item in entries:
        entry = _ScenarioFileEntry.model_validate(item)
        if entry.id in seen:
            raise ValueError(f"Duplicate scenario id in config/scenarios.json: {entry.id}")
        seen.add(entry.id)
        scenario_config = ExperimentConfig.model_validate(deep_merge(default_raw, entry.overrides))
        scenarios.append(
            Scenario(
                id=entry.id,
                name=entry.name,
                description=entry.description,
                config=scenario_config,
            )
        )
    return scenarios
