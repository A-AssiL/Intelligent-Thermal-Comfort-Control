"""Robustness experiments: sensor noise and heating-power limitation.

Both experiments run *both* controllers under identical conditions so the
effect of the disturbance can be compared fairly. Sensor noise is varied with a
fixed random seed (common random numbers); power limitation reduces the rated
heater power of the plant and lets the virtual heater enforce the limit.
"""
from __future__ import annotations

from typing import Any

from ..config import ExperimentConfig, apply_overrides, load_default_config
from ..models.environment import OutdoorTemperatureProfile
from ..models.thermal_room import equilibrium_temperature_c
from ..simulation.engine import run_simulation

CONTROLLER_IDS: tuple[str, ...] = ("thermostat", "occupancy_aware")

#: (level id, display label, standard deviation in °C)
NOISE_LEVELS: tuple[tuple[str, str, float], ...] = (
    ("none", "No sensor noise", 0.0),
    ("small", "Small noise (sigma = 0.2 °C)", 0.2),
    ("large", "Large noise (sigma = 0.5 °C)", 0.5),
)

#: (level id, display label, fraction of the configured nominal heater power)
POWER_LEVELS: tuple[tuple[str, str, float], ...] = (
    ("nominal", "Nominal power (100 %)", 1.0),
    ("reduced_75", "Reduced power (75 %)", 0.75),
    ("reduced_50", "Reduced power (50 %)", 0.5),
    ("reduced_35", "Severely limited (35 %)", 0.35),
)

_METRIC_KEYS: tuple[str, ...] = (
    "total_electrical_energy_kwh",
    "occupied_comfort_percent",
    "occupied_discomfort_seconds",
    "occupied_degree_hours_below",
    "occupied_degree_hours_above",
    "max_occupied_comfort_deviation_c",
    "heater_on_hours",
    "heater_activation_count",
    "indoor_temperature_std_c",
    "min_indoor_temperature_c",
    "max_indoor_temperature_c",
    "final_indoor_temperature_c",
    "unreachable_target_steps",
)


def _metric_subset(metrics: dict[str, Any]) -> dict[str, Any]:
    return {key: metrics[key] for key in _METRIC_KEYS}


def run_sensor_noise_robustness(config: ExperimentConfig | None = None) -> dict[str, Any]:
    """Run both controllers with no, small and large sensor noise."""
    base = config if config is not None else load_default_config()
    seed = base.simulation.sensor.seed
    bias = base.simulation.sensor.bias_c

    levels: list[dict[str, Any]] = []
    for level_id, label, noise_std in NOISE_LEVELS:
        cfg = apply_overrides(
            base,
            {"simulation": {"sensor": {"noise_std_c": noise_std, "bias_c": bias, "seed": seed}}},
        )
        controllers: dict[str, dict[str, Any]] = {}
        for controller_id in CONTROLLER_IDS:
            result = run_simulation(cfg, controller_id)
            controllers[controller_id] = _metric_subset(result.metrics)
        levels.append(
            {
                "id": level_id,
                "label": label,
                "noise_std_c": noise_std,
                "bias_c": bias,
                "seed": seed,
                "controllers": controllers,
            }
        )

    # Changes relative to the noise-free run with the same controller.
    noise_free = levels[0]["controllers"]
    for entry in levels:
        changes: dict[str, dict[str, float]] = {}
        for controller_id in CONTROLLER_IDS:
            current = entry["controllers"][controller_id]
            reference = noise_free[controller_id]
            comfort_delta = None
            if current["occupied_comfort_percent"] is not None and reference["occupied_comfort_percent"] is not None:
                comfort_delta = current["occupied_comfort_percent"] - reference["occupied_comfort_percent"]
            changes[controller_id] = {
                "switching_delta": float(current["heater_activation_count"] - reference["heater_activation_count"]),
                "comfort_delta_percentage_points": comfort_delta,
                "energy_delta_kwh": current["total_electrical_energy_kwh"] - reference["total_electrical_energy_kwh"],
                "heater_on_hours_delta": current["heater_on_hours"] - reference["heater_on_hours"],
            }
        entry["change_vs_no_noise"] = changes

    return {
        "seed": seed,
        "bias_c": bias,
        "noise_levels_c": [level[2] for level in NOISE_LEVELS],
        "levels": levels,
        "note": (
            "Sensor noise affects only the measured temperature seen by the controllers. "
            "Occupied comfort is always evaluated on the actual indoor temperature."
        ),
    }


def run_heater_power_robustness(config: ExperimentConfig | None = None) -> dict[str, Any]:
    """Run both controllers with the maximum heater power reduced step by step."""
    base = config if config is not None else load_default_config()
    nominal_power = base.physical.heater_power_w
    efficiency = base.physical.heater_efficiency
    resistance = base.physical.thermal_resistance_k_per_w
    gains = base.physical.internal_heat_gains_w
    mean_outdoor = OutdoorTemperatureProfile.from_config(base.simulation.outdoor_temperature).mean_temperature_c
    comfort_lower = base.comfort.lower_c
    occupied_setpoint = base.controllers.occupancy_aware.occupied_setpoint_c

    levels: list[dict[str, Any]] = []
    for level_id, label, fraction in POWER_LEVELS:
        limited_power = round(nominal_power * fraction, 6)
        cfg = apply_overrides(base, {"physical": {"heater_power_w": limited_power}})
        max_electrical = limited_power
        max_thermal = efficiency * limited_power
        equilibrium = equilibrium_temperature_c(mean_outdoor, resistance, max_thermal, gains)
        controllers: dict[str, dict[str, Any]] = {}
        for controller_id in CONTROLLER_IDS:
            result = run_simulation(cfg, controller_id)
            metrics = _metric_subset(result.metrics)
            max_observed_electrical = max(result.series["heater_electrical_power_w"])
            max_observed_thermal = max(result.series["heater_thermal_power_w"])
            metrics["max_observed_electrical_power_w"] = max_observed_electrical
            metrics["max_observed_thermal_power_w"] = max_observed_thermal
            metrics["power_limit_respected"] = bool(
                max_observed_electrical <= max_electrical + 1e-6
                and max_observed_thermal <= max_thermal + 1e-6
            )
            controllers[controller_id] = metrics
        levels.append(
            {
                "id": level_id,
                "label": label,
                "power_fraction": fraction,
                "heater_power_w": limited_power,
                "max_electrical_power_w": max_electrical,
                "max_thermal_power_w": max_thermal,
                "mean_outdoor_temperature_c": mean_outdoor,
                "equilibrium_temperature_at_mean_outdoor_c": equilibrium,
                "comfort_lower_c": comfort_lower,
                "occupied_setpoint_c": occupied_setpoint,
                "comfort_lower_reachable_at_mean_outdoor": bool(equilibrium >= comfort_lower),
                "occupied_setpoint_reachable_at_mean_outdoor": bool(equilibrium >= occupied_setpoint),
                "controllers": controllers,
            }
        )

    all_limits_respected = all(
        controller["power_limit_respected"]
        for level in levels
        for controller in level["controllers"].values()
    )
    return {
        "nominal_heater_power_w": nominal_power,
        "heater_efficiency": efficiency,
        "mean_outdoor_temperature_c": mean_outdoor,
        "levels": levels,
        "all_power_limits_respected": all_limits_respected,
        "note": (
            "The reduced heater power is applied to the physical plant (virtual heater), so the "
            "closed-loop simulation uses the limited power. The occupancy-aware controller uses the "
            "same limit in its preheating estimate and flags the occupied target as unreachable when "
            "the maximum-heating equilibrium temperature is not above it."
        ),
    }


def run_robustness_experiments(config: ExperimentConfig | None = None) -> dict[str, Any]:
    """Run the full robustness suite (sensor noise + heating-power limitation)."""
    cfg = config if config is not None else load_default_config()
    return {
        "config": cfg.model_dump(mode="json"),
        "sensor_noise": run_sensor_noise_robustness(cfg),
        "power_limitation": run_heater_power_robustness(cfg),
    }
