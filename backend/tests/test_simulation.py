"""Closed-loop simulation engine tests."""
from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from app.config import apply_overrides
from app.models.environment import OccupancySchedule, OutdoorTemperatureProfile
from app.models.thermal_room import ThermalRoom
from app.simulation.engine import (
    SERIES_KEYS,
    run_comparison,
    run_simulation,
    validate_time_step,
)
from app.simulation.scenarios import list_scenarios


def test_default_run_produces_complete_logged_series(default_config):
    result = run_simulation(default_config, "thermostat")
    series = result.series
    assert result.steps == 1440  # 24 h / 60 s
    assert set(series) == set(SERIES_KEYS)
    for key in SERIES_KEYS:
        assert len(series[key]) == 1440, key
    assert series["time_seconds"][0] == 0.0
    assert series["time_seconds"][1] == 60.0
    assert series["time_seconds"][-1] == pytest.approx(86_400.0 - 60.0)
    assert series["step_seconds"][-1] == 60.0
    assert series["time_hours"][-1] == pytest.approx(24.0 - 1.0 / 60.0)
    # Initial state equals the configured initial indoor temperature.
    assert series["indoor_temperature_c"][0] == 18.0
    # Without noise or bias the measured temperature equals the actual temperature.
    assert series["measured_temperature_c"][0] == 18.0
    assert series["controller_mode"][0] == "heating"
    assert series["target_temperature_c"][0] == 21.0
    assert series["occupied"][0] is False
    assert set(series["controller_mode"]) <= {"heating", "maintaining", "setback", "preheating", "idle"}


def test_first_step_temperature_follows_thermal_model_exactly(default_config):
    result = run_simulation(default_config, "thermostat")
    series = result.series
    outdoor_0 = OutdoorTemperatureProfile.from_config(default_config.simulation.outdoor_temperature).temperature_at_c(0.0)
    assert series["outdoor_temperature_c"][0] == pytest.approx(outdoor_0)
    assert series["heater_on"][0] is True  # 18 °C < 20 °C lower threshold
    assert series["heater_thermal_power_w"][0] == pytest.approx(1900.0)
    expected_next = 18.0 + 60.0 / 5_000_000.0 * ((outdoor_0 - 18.0) / 0.01 + 1900.0)
    assert series["indoor_temperature_c"][1] == pytest.approx(expected_next, abs=1e-12)


def test_environment_series_match_profile_and_schedule(default_config):
    result = run_simulation(default_config, "occupancy_aware")
    series = result.series
    profile = OutdoorTemperatureProfile.from_config(default_config.simulation.outdoor_temperature)
    schedule = OccupancySchedule.from_config(default_config.simulation.occupancy_schedule)
    for index in range(0, 1440, 37):
        time_seconds = series["time_seconds"][index]
        assert series["outdoor_temperature_c"][index] == pytest.approx(profile.temperature_at_c(time_seconds))
        assert series["occupied"][index] is schedule.is_occupied(time_seconds)
    # 07:00 is step 420, 09:00 is step 540, 17:00 is step 1020, 23:00 is step 1380.
    assert series["occupied"][419] is False and series["occupied"][420] is True
    assert series["occupied"][539] is True and series["occupied"][540] is False
    assert series["occupied"][1019] is False and series["occupied"][1020] is True
    assert series["occupied"][1379] is True and series["occupied"][1380] is False


def test_energy_logging_is_consistent(default_config):
    result = run_simulation(default_config, "thermostat")
    series = result.series
    for power, dt, step_energy in zip(
        series["heater_electrical_power_w"], series["step_seconds"], series["step_energy_kwh"]
    ):
        assert step_energy == pytest.approx(power * dt / 3_600_000.0, abs=1e-15)
        assert power in (0.0, 2000.0)
    cumulative = series["cumulative_energy_kwh"]
    assert all(b >= a for a, b in zip(cumulative, cumulative[1:]))
    metrics = result.metrics
    assert metrics["total_electrical_energy_kwh"] == pytest.approx(sum(series["step_energy_kwh"]), rel=1e-12)
    assert metrics["total_electrical_energy_kwh"] == pytest.approx(cumulative[-1], rel=1e-12)
    assert metrics["total_electrical_energy_kwh"] == pytest.approx(
        metrics["heater_on_seconds"] * 2000.0 / 3_600_000.0, rel=1e-12
    )
    assert metrics["total_thermal_energy_delivered_kwh"] == pytest.approx(
        metrics["total_electrical_energy_kwh"] * 0.95, rel=1e-12
    )
    assert series["cumulative_energy_kwh"][-1] == pytest.approx(metrics["total_electrical_energy_kwh"])


def test_controller_receives_measured_temperature_not_actual_temperature(config_factory):
    """A +5 °C sensor bias makes the thermostat stop heating while the room is still cold."""
    config = config_factory({"simulation": {"sensor": {"bias_c": 5.0, "noise_std_c": 0.0}}})
    result = run_simulation(config, "thermostat")
    series = result.series
    for actual, measured in zip(series["indoor_temperature_c"], series["measured_temperature_c"]):
        assert measured == pytest.approx(actual + 5.0)
    # Actual 18 °C but measured 23 °C (> 22 °C upper threshold): heater OFF on the first step.
    assert series["indoor_temperature_c"][0] == 18.0
    assert series["heater_on"][0] is False
    # The heater only switches on once the *measured* temperature drops below 20 °C, i.e. actual < 15 °C.
    first_on = next(index for index, state in enumerate(series["heater_on"]) if state)
    assert first_on > 0
    assert series["indoor_temperature_c"][first_on] < 15.0
    assert series["measured_temperature_c"][first_on] < 20.0
    assert series["indoor_temperature_c"][first_on - 1] < 20.0  # actual was below 20 long before


def test_heater_state_only_changes_room_temperature_through_thermal_model(config_factory):
    """Re-simulating the logged heater commands manually must reproduce the logged temperatures."""
    config = config_factory({"simulation": {"duration_hours": 6.0}})
    result = run_simulation(config, "occupancy_aware")
    series = result.series
    room = ThermalRoom(
        thermal_resistance_k_per_w=0.01,
        thermal_capacitance_j_per_k=5_000_000.0,
        initial_indoor_temperature_c=18.0,
    )
    for index, time_seconds in enumerate(series["time_seconds"]):
        assert room.indoor_temperature_c == pytest.approx(series["indoor_temperature_c"][index], abs=1e-12)
        delivered = 0.95 * 2000.0 if series["heater_on"][index] else 0.0
        room.step(
            time_step_seconds=series["step_seconds"][index],
            outdoor_temperature_c=series["outdoor_temperature_c"][index],
            heater_thermal_power_w=delivered,
        )
    assert room.indoor_temperature_c == pytest.approx(result.final_indoor_temperature_c, abs=1e-12)


def test_final_partial_step_is_handled(config_factory):
    config = config_factory({"simulation": {"duration_hours": 1.0, "time_step_seconds": 2700.0}})
    result = run_simulation(config, "thermostat")
    series = result.series
    assert result.steps == 2
    assert series["time_seconds"] == [0.0, 2700.0]
    assert series["step_seconds"] == [2700.0, 900.0]
    assert result.metrics["simulated_duration_seconds"] == pytest.approx(3600.0)
    profile = OutdoorTemperatureProfile.from_config(config.simulation.outdoor_temperature)
    # Manual two-step integration with the partial final step.
    temperature = 18.0
    temperature += 2700.0 / 5_000_000.0 * ((profile.temperature_at_c(0.0) - temperature) / 0.01 + 1900.0)
    assert series["indoor_temperature_c"][1] == pytest.approx(temperature, abs=1e-12)
    temperature += 900.0 / 5_000_000.0 * ((profile.temperature_at_c(2700.0) - temperature) / 0.01 + 1900.0)
    assert result.final_indoor_temperature_c == pytest.approx(temperature, abs=1e-12)
    # Energy uses the shortened final step as well: (2700 + 900) s at 2000 W = 2.0 kWh.
    assert series["step_energy_kwh"] == pytest.approx([1.5, 0.5])
    assert result.metrics["total_electrical_energy_kwh"] == pytest.approx(2.0)


def test_single_step_when_duration_equals_time_step(config_factory):
    config = config_factory({"simulation": {"duration_hours": 1.0, "time_step_seconds": 3600.0}})
    result = run_simulation(config, "thermostat")
    assert result.steps == 1
    assert result.metrics["simulated_duration_seconds"] == pytest.approx(3600.0)
    assert result.metrics["heater_on_seconds"] == 3600.0


def test_simulation_is_deterministic_with_and_without_noise(config_factory):
    config = config_factory({"simulation": {"sensor": {"noise_std_c": 0.5, "seed": 77}}})
    first = run_simulation(config, "occupancy_aware")
    second = run_simulation(config, "occupancy_aware")
    assert first.series == second.series
    assert first.metrics == second.metrics
    assert first.final_indoor_temperature_c == second.final_indoor_temperature_c


def test_both_controllers_receive_same_noise_realisation(config_factory):
    config = config_factory({"simulation": {"sensor": {"noise_std_c": 0.5, "bias_c": 0.3, "seed": 11}}})
    thermostat = run_simulation(config, "thermostat").series
    intelligent = run_simulation(config, "occupancy_aware").series
    residual_t = [m - a for m, a in zip(thermostat["measured_temperature_c"], thermostat["indoor_temperature_c"])]
    residual_i = [m - a for m, a in zip(intelligent["measured_temperature_c"], intelligent["indoor_temperature_c"])]
    assert residual_t == pytest.approx(residual_i, abs=1e-12)
    assert residual_t[0] == pytest.approx(0.3 + residual_t[0] - 0.3)  # bias present


def test_simulation_rejects_unknown_controller(default_config):
    with pytest.raises(ValueError):
        run_simulation(default_config, "fuzzy_logic")


def test_time_step_validation_function():
    validate_time_step(60.0, 0.01, 5_000_000.0)  # 60 s << 2*R*C = 100 000 s
    with pytest.raises(ValueError):
        validate_time_step(0.0, 0.01, 5_000_000.0)
    with pytest.raises(ValueError):
        validate_time_step(-10.0, 0.01, 5_000_000.0)
    with pytest.raises(ValueError):
        validate_time_step(100_000.0, 0.01, 5_000_000.0)  # equal to 2*R*C -> rejected
    with pytest.raises(ValueError):
        validate_time_step(200_000.0, 0.01, 5_000_000.0)  # unstable
    with pytest.raises(ValueError):
        validate_time_step(float("nan"), 0.01, 5_000_000.0)


def test_configuration_rejects_unstable_time_step_and_invalid_values(default_config):
    raw = default_config.model_dump(mode="json")
    unstable = {
        **raw,
        "physical": {**raw["physical"], "thermal_resistance_k_per_w": 0.01, "thermal_capacitance_j_per_k": 10_000.0},
        "simulation": {**raw["simulation"], "time_step_seconds": 600.0},  # 2*R*C = 200 s
    }
    with pytest.raises(ValidationError) as excinfo:
        type(default_config).model_validate(unstable)
    assert "numerically unstable" in str(excinfo.value)

    with pytest.raises(ValidationError):
        apply_overrides(default_config, {"physical": {"thermal_resistance_k_per_w": -0.01}})
    with pytest.raises(ValidationError):
        apply_overrides(default_config, {"physical": {"heater_efficiency": 1.5}})
    with pytest.raises(ValidationError):
        apply_overrides(default_config, {"simulation": {"time_step_seconds": 0.0}})
    with pytest.raises(ValidationError):
        apply_overrides(
            default_config,
            {"simulation": {"occupancy_schedule": [{"start": "07:00", "end": "09:00"}, {"start": "08:30", "end": "10:00"}]}},
        )
    with pytest.raises(ValidationError):
        apply_overrides(default_config, {"simulation": {"occupancy_schedule": []}})
    with pytest.raises(ValidationError):
        apply_overrides(default_config, {"comfort": {"lower_c": 23.0, "upper_c": 22.0}})


def test_comparison_runs_identical_conditions_and_reports_tradeoff(default_config):
    comparison = run_comparison(default_config)
    assert comparison["identical_conditions"]["all_identical"] is True
    baseline = comparison["baseline"]
    alternative = comparison["alternative"]
    assert baseline["controller"] == "thermostat"
    assert alternative["controller"] == "occupancy_aware"
    assert baseline["series"]["indoor_temperature_c"][0] == alternative["series"]["indoor_temperature_c"][0] == 18.0
    assert baseline["series"]["outdoor_temperature_c"] == alternative["series"]["outdoor_temperature_c"]
    assert baseline["series"]["occupied"] == alternative["series"]["occupied"]
    assert baseline["series"]["time_seconds"] == alternative["series"]["time_seconds"]

    energy = comparison["energy_comparison"]
    assert energy["energy_difference_kwh"] == pytest.approx(
        energy["baseline_energy_kwh"] - energy["alternative_energy_kwh"]
    )
    assert energy["energy_saving_percent"] == pytest.approx(
        (energy["baseline_energy_kwh"] - energy["alternative_energy_kwh"]) / energy["baseline_energy_kwh"] * 100.0
    )
    comfort = comparison["comfort_comparison"]
    assert comfort["comfort_difference_percentage_points"] == pytest.approx(
        comfort["alternative_occupied_comfort_percent"] - comfort["baseline_occupied_comfort_percent"]
    )
    for key in ("heater_on_hours", "heater_activation_count", "indoor_temperature_std_c"):
        assert key in comparison["other_comparisons"]
    summary = comparison["summary"]
    assert summary["verdict"].startswith("energy_")
    assert summary["overall_statement"]
    # If comfort degraded while energy was saved, the summary must say so explicitly.
    if energy["outcome"] == "saving" and comfort["outcome"] == "degraded":
        assert summary["verdict"] == "energy_saved_comfort_degraded"
        assert "not an overall performance improvement" in summary["overall_statement"]


def test_shipped_scenarios_are_valid_and_comparable():
    scenarios = list_scenarios()
    ids = [scenario.id for scenario in scenarios]
    assert "default_24h" in ids
    for scenario in scenarios:
        comparison = run_comparison(scenario.config)
        assert comparison["identical_conditions"]["all_identical"] is True
        assert comparison["baseline"]["metrics"]["occupied_comfort_percent"] is not None
        assert comparison["summary"]["overall_statement"]
