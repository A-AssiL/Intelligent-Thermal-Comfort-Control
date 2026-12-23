"""Pydantic request and response models for the HTTP API."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .config import ExperimentConfig, PhysicalConfig, Scenario

ControllerId = Literal["thermostat", "occupancy_aware"]


# --------------------------------------------------------------------------- requests
class SimulationRequest(BaseModel):
    """Request body for ``POST /api/simulate``."""

    model_config = ConfigDict(extra="forbid")

    controller: ControllerId = Field(default="occupancy_aware", description="Controller to simulate.")
    config: ExperimentConfig | None = Field(
        default=None, description="Complete experiment configuration; the default configuration is used when omitted."
    )


class ExperimentRequest(BaseModel):
    """Request body for compare / validate / robustness endpoints."""

    model_config = ConfigDict(extra="forbid")

    config: ExperimentConfig | None = Field(
        default=None, description="Complete experiment configuration; the default configuration is used when omitted."
    )


# -------------------------------------------------------------------------- responses
class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    controllers: list[dict[str, str]]
    scenario_count: int
    default_scenario_id: str


class ScenarioListResponse(BaseModel):
    scenarios: list[Scenario]


class MetricsModel(BaseModel):
    controller: str
    controller_name: str
    steps: int
    simulated_duration_seconds: float
    final_indoor_temperature_c: float
    average_indoor_temperature_c: float
    min_indoor_temperature_c: float
    max_indoor_temperature_c: float
    indoor_temperature_std_c: float
    total_electrical_energy_kwh: float
    total_thermal_energy_delivered_kwh: float
    heater_on_seconds: float
    heater_on_hours: float
    heater_duty_cycle_percent: float
    heater_activation_count: int
    heater_activations_per_hour: float
    occupied_seconds: float
    occupied_hours: float
    occupied_comfort_percent: float | None
    occupied_discomfort_seconds: float
    occupied_discomfort_hours: float
    occupied_degree_hours_below: float
    occupied_degree_hours_above: float
    max_occupied_comfort_deviation_c: float
    comfort_lower_c: float
    comfort_upper_c: float
    unreachable_target_steps: int


class SimulationResponse(BaseModel):
    controller: str
    controller_name: str
    controller_parameters: dict[str, float]
    config: ExperimentConfig
    series: dict[str, list[Any]]
    metrics: MetricsModel
    final_indoor_temperature_c: float
    steps: int


class EnergyComparisonModel(BaseModel):
    baseline_controller: str
    alternative_controller: str
    baseline_energy_kwh: float
    alternative_energy_kwh: float
    energy_difference_kwh: float
    energy_saving_percent: float | None
    baseline_thermal_energy_kwh: float
    alternative_thermal_energy_kwh: float
    outcome: Literal["saving", "increase", "equal", "not_comparable"]


class ComfortComparisonModel(BaseModel):
    comfort_lower_c: float
    comfort_upper_c: float
    baseline_occupied_comfort_percent: float | None
    alternative_occupied_comfort_percent: float | None
    comfort_difference_percentage_points: float | None
    baseline_discomfort_seconds: float
    alternative_discomfort_seconds: float
    discomfort_difference_seconds: float
    baseline_degree_hours_below: float
    alternative_degree_hours_below: float
    degree_hours_below_difference: float
    baseline_degree_hours_above: float
    alternative_degree_hours_above: float
    degree_hours_above_difference: float
    baseline_max_comfort_deviation_c: float
    alternative_max_comfort_deviation_c: float
    outcome: Literal["improved", "degraded", "unchanged", "not_comparable"]


class MetricComparisonModel(BaseModel):
    baseline: float
    alternative: float
    difference: float


class SummaryModel(BaseModel):
    verdict: str
    energy_statement: str
    comfort_statement: str
    overall_statement: str
    notes: list[str]


class ComparisonResponse(BaseModel):
    config: ExperimentConfig
    conditions: dict[str, Any]
    identical_conditions: dict[str, Any]
    baseline: SimulationResponse
    alternative: SimulationResponse
    energy_comparison: EnergyComparisonModel
    comfort_comparison: ComfortComparisonModel
    other_comparisons: dict[str, MetricComparisonModel]
    summary: SummaryModel


class PhysicalCheckModel(BaseModel):
    id: str
    name: str
    passed: bool
    detail: str


class AnalyticalCaseModel(BaseModel):
    case: str
    heater_on: bool
    delivered_thermal_power_w: float
    analytical_final_temperature_c: float
    numerical_final_temperature_c: float | None
    absolute_error_c: float | None
    relative_error_percent: float | None
    within_tolerance: bool
    passed: bool
    note: str | None


class AnalyticalComparisonModel(BaseModel):
    reference_outdoor_temperature_c: float
    duration_hours: float
    time_step_seconds: float
    tolerance_c: float
    initial_indoor_temperature_c: float
    equilibrium_heater_off_c: float
    equilibrium_heater_on_c: float
    time_constant_s: float
    cases: list[AnalyticalCaseModel]
    passed: bool


class TimeStepCaseModel(BaseModel):
    numerical_final_temperature_c: float | None
    analytical_final_temperature_c: float
    absolute_error_c: float | None
    relative_error_percent: float | None
    within_tolerance: bool
    note: str | None


class TimeStepEntryModel(BaseModel):
    time_step_seconds: float
    stable: bool
    cases: dict[str, TimeStepCaseModel]


class TimeStepSensitivityModel(BaseModel):
    reference_outdoor_temperature_c: float
    duration_hours: float
    tolerance_c: float
    steps: list[TimeStepEntryModel]
    errors_decrease_as_step_shrinks: bool | None
    convergence_by_case: dict[str, bool | None]
    all_within_tolerance: bool
    passed: bool


class ValidationSummaryCountsModel(BaseModel):
    physical_checks_passed: int
    physical_checks_total: int
    analytical_cases_passed: int
    analytical_cases_total: int
    time_step_sensitivity_passed: bool


class ValidationResponse(BaseModel):
    status: Literal["passed", "failed"]
    reference_conditions: dict[str, Any]
    physical: PhysicalConfig
    physical_checks: list[PhysicalCheckModel]
    analytical_comparison: AnalyticalComparisonModel
    time_step_sensitivity: TimeStepSensitivityModel
    summary_counts: ValidationSummaryCountsModel


class RobustnessControllerMetricsModel(BaseModel):
    total_electrical_energy_kwh: float
    occupied_comfort_percent: float | None
    occupied_discomfort_seconds: float
    occupied_degree_hours_below: float
    occupied_degree_hours_above: float
    max_occupied_comfort_deviation_c: float
    heater_on_hours: float
    heater_activation_count: int
    indoor_temperature_std_c: float
    min_indoor_temperature_c: float
    max_indoor_temperature_c: float
    final_indoor_temperature_c: float
    unreachable_target_steps: int
    max_observed_electrical_power_w: float | None = None
    max_observed_thermal_power_w: float | None = None
    power_limit_respected: bool | None = None


class NoiseChangeModel(BaseModel):
    switching_delta: float
    comfort_delta_percentage_points: float | None
    energy_delta_kwh: float
    heater_on_hours_delta: float


class NoiseLevelModel(BaseModel):
    id: str
    label: str
    noise_std_c: float
    bias_c: float
    seed: int
    controllers: dict[str, RobustnessControllerMetricsModel]
    change_vs_no_noise: dict[str, NoiseChangeModel]


class SensorNoiseRobustnessModel(BaseModel):
    seed: int
    bias_c: float
    noise_levels_c: list[float]
    levels: list[NoiseLevelModel]
    note: str


class PowerLevelModel(BaseModel):
    id: str
    label: str
    power_fraction: float
    heater_power_w: float
    max_electrical_power_w: float
    max_thermal_power_w: float
    mean_outdoor_temperature_c: float
    equilibrium_temperature_at_mean_outdoor_c: float
    comfort_lower_c: float
    occupied_setpoint_c: float
    comfort_lower_reachable_at_mean_outdoor: bool
    occupied_setpoint_reachable_at_mean_outdoor: bool
    controllers: dict[str, RobustnessControllerMetricsModel]


class PowerLimitationRobustnessModel(BaseModel):
    nominal_heater_power_w: float
    heater_efficiency: float
    mean_outdoor_temperature_c: float
    levels: list[PowerLevelModel]
    all_power_limits_respected: bool
    note: str


class RobustnessResponse(BaseModel):
    config: ExperimentConfig
    sensor_noise: SensorNoiseRobustnessModel
    power_limitation: PowerLimitationRobustnessModel
