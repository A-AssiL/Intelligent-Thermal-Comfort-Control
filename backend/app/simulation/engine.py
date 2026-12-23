"""Closed-loop simulation engine.

At every time step k (time ``t_k = k * dt``) the engine executes exactly:

1. current simulation time ``t_k``
2. outdoor temperature from the deterministic profile at ``t_k``
3. occupancy state and time until the next occupied start at ``t_k``
4. actual room temperature from the thermal model
5. sensor measurement of the actual temperature
6. controller evaluation (measured temperature, occupancy, plant limits)
7. binary heater command received from the controller
8. command applied to the virtual heater
9. thermal input (delivered heater power + envelope exchange + internal gains)
10. Forward Euler update of the room temperature
11. electrical / thermal energy of the step
12. logging of all relevant variables
13. clock advance to ``t_{k+1}``

The final step is shortened automatically when the duration is not an exact
multiple of the time step.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from collections.abc import Callable
from typing import Any

from ..config import ExperimentConfig, load_default_config
from ..controllers import (
    CONTROLLER_DISPLAY_NAMES,
    CONTROLLER_IDS,
    ControlInput,
    create_controller,
)
from ..models import (
    OccupancySchedule,
    OutdoorTemperatureProfile,
    TemperatureSensor,
    ThermalRoom,
    VirtualHeater,
)
from .metrics import compare_metrics, compute_metrics
from .scenarios import describe_experiment

SERIES_KEYS: tuple[str, ...] = (
    "time_seconds",
    "time_hours",
    "step_seconds",
    "indoor_temperature_c",
    "measured_temperature_c",
    "outdoor_temperature_c",
    "target_temperature_c",
    "occupied",
    "heater_on",
    "heater_electrical_power_w",
    "heater_thermal_power_w",
    "step_energy_kwh",
    "cumulative_energy_kwh",
    "controller_mode",
    "target_reachable",
)


@dataclass(frozen=True)
class SimulationResult:
    """Result of one closed-loop simulation run."""

    controller_id: str
    controller_name: str
    config: ExperimentConfig
    series: dict[str, list[Any]]
    metrics: dict[str, Any]
    final_indoor_temperature_c: float
    steps: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "controller": self.controller_id,
            "controller_name": self.controller_name,
            "controller_parameters": self._controller_parameters(),
            "config": self.config.model_dump(mode="json"),
            "series": self.series,
            "metrics": self.metrics,
            "final_indoor_temperature_c": self.final_indoor_temperature_c,
            "steps": self.steps,
        }

    def _controller_parameters(self) -> dict[str, float]:
        if self.controller_id == "thermostat":
            return self.config.controllers.thermostat.model_dump()
        return self.config.controllers.occupancy_aware.model_dump()


def validate_time_step(
    time_step_seconds: float,
    thermal_resistance_k_per_w: float,
    thermal_capacitance_j_per_k: float,
) -> None:
    """Validate dt for Forward Euler stability of the linear thermal model.

    Explicit Euler is stable for ``dt < 2 * R * C``; equality is rejected.
    """
    for name, value in (
        ("time_step_seconds", time_step_seconds),
        ("thermal_resistance_k_per_w", thermal_resistance_k_per_w),
        ("thermal_capacitance_j_per_k", thermal_capacitance_j_per_k),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError(f"{name} must be a finite number.")
    if time_step_seconds <= 0.0:
        raise ValueError("time_step_seconds must be strictly positive.")
    if thermal_resistance_k_per_w <= 0.0 or thermal_capacitance_j_per_k <= 0.0:
        raise ValueError("R and C must be strictly positive.")
    tau = thermal_resistance_k_per_w * thermal_capacitance_j_per_k
    if time_step_seconds >= 2.0 * tau:
        raise ValueError(
            f"time_step_seconds={time_step_seconds:g} s is numerically unstable for R*C={tau:g} s "
            "(Forward Euler requires dt < 2*R*C)."
        )


def run_simulation(
    config: ExperimentConfig | None = None,
    controller_id: str = "occupancy_aware",
    heater_power_limit_w: Callable[[float], float] | None = None,
) -> SimulationResult:
    """Run one closed-loop simulation of ``controller_id`` on ``config``."""
    cfg = config if config is not None else load_default_config()
    if controller_id not in CONTROLLER_IDS:
        raise ValueError(
            f"Unknown controller id {controller_id!r}; expected one of {CONTROLLER_IDS}."
        )

    physical = cfg.physical
    simulation = cfg.simulation
    duration_s = simulation.duration_hours * 3600.0
    dt = simulation.time_step_seconds
    validate_time_step(
        dt, physical.thermal_resistance_k_per_w, physical.thermal_capacitance_j_per_k
    )
    if dt > duration_s + 1e-9:
        raise ValueError("time_step_seconds must not exceed the total simulation duration.")
    if duration_s <= 0.0:
        raise ValueError("Simulation duration must be positive.")

    room = ThermalRoom(
        thermal_resistance_k_per_w=physical.thermal_resistance_k_per_w,
        thermal_capacitance_j_per_k=physical.thermal_capacitance_j_per_k,
        initial_indoor_temperature_c=physical.initial_indoor_temperature_c,
        internal_heat_gains_w=physical.internal_heat_gains_w,
    )
    sensor = TemperatureSensor(
        noise_std_c=simulation.sensor.noise_std_c,
        bias_c=simulation.sensor.bias_c,
        seed=simulation.sensor.seed,
    )
    heater = VirtualHeater(
        rated_power_w=physical.heater_power_w,
        efficiency=physical.heater_efficiency,
        power_limit_w=physical.heater_power_w,
    )
    outdoor_profile = OutdoorTemperatureProfile.from_config(simulation.outdoor_temperature)
    schedule = OccupancySchedule.from_config(simulation.occupancy_schedule)
    controller = create_controller(controller_id, cfg)

    # Number of steps including a possible shortened final step.
    number_of_steps = int(math.ceil(duration_s / dt - 1e-9))
    series: dict[str, list[Any]] = {key: [] for key in SERIES_KEYS}
    cumulative_electrical_j = 0.0
    current_time = 0.0
    simulated_s = 0.0

    for _ in range(number_of_steps):
        step_seconds = min(dt, duration_s - simulated_s)
        if step_seconds <= 1e-9:
            break

        # 1-3: time, outdoor temperature, occupancy
        time_seconds = current_time
        if heater_power_limit_w is not None:
            heater.set_power_limit(heater_power_limit_w(time_seconds))
        outdoor_temperature = outdoor_profile.temperature_at_c(time_seconds)
        occupied = schedule.is_occupied(time_seconds)
        seconds_until_next_occupied = schedule.seconds_until_next_occupied(time_seconds)

        # 4-5: actual temperature and sensor measurement (controller only sees the latter)
        actual_temperature = room.indoor_temperature_c
        measured_temperature = sensor.measure(actual_temperature)

        # 6-7: controller evaluation and heater command
        control_input = ControlInput(
            time_seconds=time_seconds,
            measured_temperature_c=measured_temperature,
            outdoor_temperature_c=outdoor_temperature,
            occupied=occupied,
            seconds_until_next_occupied=seconds_until_next_occupied,
            max_heater_thermal_power_w=heater.max_thermal_power_w,
            thermal_resistance_k_per_w=room.thermal_resistance_k_per_w,
            thermal_capacitance_j_per_k=room.thermal_capacitance_j_per_k,
            internal_heat_gains_w=room.internal_heat_gains_w,
        )
        decision = controller.decide(control_input)

        # 8-9: apply command through the virtual heater and compute the thermal input
        heater.apply_command(decision.heater_on)
        electrical_power = heater.electrical_power_w
        thermal_power = heater.delivered_thermal_power_w

        # 10: update the room temperature through the physical model only
        room.step(
            time_step_seconds=step_seconds,
            outdoor_temperature_c=outdoor_temperature,
            heater_thermal_power_w=thermal_power,
        )

        # 11: energy consumed during this step
        energy = heater.energy_for_step(step_seconds)
        cumulative_electrical_j += energy.electrical_energy_j

        # 12: record the step (state at the start of the step + applied command)
        series["time_seconds"].append(time_seconds)
        series["time_hours"].append(time_seconds / 3600.0)
        series["step_seconds"].append(step_seconds)
        series["indoor_temperature_c"].append(actual_temperature)
        series["measured_temperature_c"].append(measured_temperature)
        series["outdoor_temperature_c"].append(outdoor_temperature)
        series["target_temperature_c"].append(decision.target_temperature_c)
        series["occupied"].append(occupied)
        series["heater_on"].append(decision.heater_on)
        series["heater_electrical_power_w"].append(electrical_power)
        series["heater_thermal_power_w"].append(thermal_power)
        series["step_energy_kwh"].append(energy.electrical_energy_kwh)
        series["cumulative_energy_kwh"].append(cumulative_electrical_j / 3_600_000.0)
        series["controller_mode"].append(decision.mode.value)
        series["target_reachable"].append(decision.preheat_target_reachable)

        # 13: advance the simulation clock
        current_time += step_seconds
        simulated_s += step_seconds

    metrics = compute_metrics(
        series,
        final_indoor_temperature_c=room.indoor_temperature_c,
        comfort_lower_c=cfg.comfort.lower_c,
        comfort_upper_c=cfg.comfort.upper_c,
    )
    metrics["controller"] = controller_id
    metrics["controller_name"] = CONTROLLER_DISPLAY_NAMES[controller_id]

    return SimulationResult(
        controller_id=controller_id,
        controller_name=CONTROLLER_DISPLAY_NAMES[controller_id],
        config=cfg,
        series=series,
        metrics=metrics,
        final_indoor_temperature_c=room.indoor_temperature_c,
        steps=len(series["time_seconds"]),
    )


def run_comparison(config: ExperimentConfig | None = None) -> dict[str, Any]:
    """Run the conventional thermostat and the occupancy-aware controller on identical conditions."""
    cfg = config if config is not None else load_default_config()
    baseline = run_simulation(cfg, "thermostat")
    alternative = run_simulation(cfg, "occupancy_aware")
    comparison = compare_metrics(
        baseline=baseline.metrics,
        alternative=alternative.metrics,
        baseline_controller=baseline.controller_id,
        alternative_controller=alternative.controller_id,
        comfort_lower_c=cfg.comfort.lower_c,
        comfort_upper_c=cfg.comfort.upper_c,
    )
    return {
        "config": cfg.model_dump(mode="json"),
        "conditions": describe_experiment(cfg),
        "identical_conditions": _verify_identical_conditions(baseline, alternative),
        "baseline": baseline.to_dict(),
        "alternative": alternative.to_dict(),
        "energy_comparison": comparison["energy_comparison"],
        "comfort_comparison": comparison["comfort_comparison"],
        "other_comparisons": comparison["other_comparisons"],
        "summary": comparison["summary"],
    }


def _verify_identical_conditions(baseline: SimulationResult, alternative: SimulationResult) -> dict[str, Any]:
    """Check that both runs actually saw identical environment and initial conditions."""
    checks = {
        "same_initial_indoor_temperature": baseline.series["indoor_temperature_c"][0]
        == alternative.series["indoor_temperature_c"][0],
        "same_outdoor_temperature_series": baseline.series["outdoor_temperature_c"]
        == alternative.series["outdoor_temperature_c"],
        "same_occupancy_series": baseline.series["occupied"] == alternative.series["occupied"],
        "same_time_grid": baseline.series["time_seconds"] == alternative.series["time_seconds"],
        "same_step_durations": baseline.series["step_seconds"] == alternative.series["step_seconds"],
    }
    return {"all_identical": all(checks.values()), "checks": checks}
