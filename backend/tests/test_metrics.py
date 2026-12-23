"""Tests of the energy, comfort and comparison metrics."""
from __future__ import annotations

import math

import pytest

from app.simulation.metrics import compare_metrics, compute_metrics, energy_saving_percent


def make_series(
    temperatures,
    occupied,
    heater_on,
    step_energy_kwh,
    *,
    step_seconds=3600.0,
    target_reachable=None,
):
    count = len(temperatures)
    if isinstance(step_seconds, (int, float)):
        durations = [float(step_seconds)] * count
    else:
        durations = [float(value) for value in step_seconds]
    assert len(durations) == count
    if target_reachable is None:
        target_reachable = [None] * count
    starts = []
    elapsed = 0.0
    for duration in durations:
        starts.append(elapsed)
        elapsed += duration
    cumulative = []
    total = 0.0
    for energy in step_energy_kwh:
        total += energy
        cumulative.append(total)
    return {
        "time_seconds": starts,
        "step_seconds": durations,
        "indoor_temperature_c": [float(value) for value in temperatures],
        "occupied": [bool(value) for value in occupied],
        "heater_on": [bool(value) for value in heater_on],
        "heater_thermal_power_w": [1900.0 if on else 0.0 for on in heater_on],
        "step_energy_kwh": [float(value) for value in step_energy_kwh],
        "cumulative_energy_kwh": cumulative,
        "target_reachable": list(target_reachable),
    }


def test_metrics_on_known_example():
    series = make_series(
        temperatures=[19.0, 21.0, 25.0, 22.0],
        occupied=[True, True, False, True],
        heater_on=[True, True, False, True],
        step_energy_kwh=[0.5, 0.5, 0.0, 0.25],
        step_seconds=3600.0,
        target_reachable=[None, False, None, True],
    )
    metrics = compute_metrics(
        series, final_indoor_temperature_c=21.5, comfort_lower_c=20.0, comfort_upper_c=22.0
    )
    # Energy: electrical input energy is the primary metric.
    assert metrics["total_electrical_energy_kwh"] == pytest.approx(1.25)
    assert metrics["total_thermal_energy_delivered_kwh"] == pytest.approx(1900.0 * 3 * 3600.0 / 3_600_000.0)
    # Heater usage: ON in steps 0, 1 and 3 -> 3 h; two OFF->ON activations (step 0 and step 3).
    assert metrics["heater_on_seconds"] == pytest.approx(3 * 3600.0)
    assert metrics["heater_on_hours"] == pytest.approx(3.0)
    assert metrics["heater_duty_cycle_percent"] == pytest.approx(75.0)
    assert metrics["heater_activation_count"] == 2
    assert metrics["heater_activations_per_hour"] == pytest.approx(0.5)
    # Temperature statistics over all four steps (equal durations): mean(19, 21, 25, 22) = 21.75.
    assert metrics["average_indoor_temperature_c"] == pytest.approx(21.75)
    # Population standard deviation: sqrt(((-2.75)^2 + (-0.75)^2 + 3.25^2 + 0.25^2) / 4) = sqrt(4.6875).
    assert metrics["indoor_temperature_std_c"] == pytest.approx(math.sqrt(4.6875))
    assert metrics["min_indoor_temperature_c"] == 19.0
    assert metrics["max_indoor_temperature_c"] == 25.0
    assert metrics["final_indoor_temperature_c"] == 21.5
    # Comfort: only occupied steps 0 (19 -> below), 1 (21 -> in band) and 3 (22 -> in band, inclusive).
    assert metrics["occupied_seconds"] == pytest.approx(3 * 3600.0)
    assert metrics["occupied_hours"] == pytest.approx(3.0)
    assert metrics["occupied_comfort_percent"] == pytest.approx(2.0 / 3.0 * 100.0)
    assert metrics["occupied_discomfort_seconds"] == pytest.approx(3600.0)
    assert metrics["occupied_discomfort_hours"] == pytest.approx(1.0)
    assert metrics["occupied_degree_hours_below"] == pytest.approx(1.0)
    assert metrics["occupied_degree_hours_above"] == pytest.approx(0.0)
    assert metrics["max_occupied_comfort_deviation_c"] == pytest.approx(1.0)
    # The unoccupied 25 °C sample must not affect comfort, but must be flagged as unreachable step.
    assert metrics["unreachable_target_steps"] == 1


def test_overheating_and_undershoot_are_both_counted():
    series = make_series(
        temperatures=[19.0, 23.0, 21.0, 22.0],
        occupied=[True, True, True, True],
        heater_on=[False, False, False, False],
        step_energy_kwh=[0.0, 0.0, 0.0, 0.0],
        step_seconds=1800.0,  # 0.5 h steps; temperatures treated as constant over each step
    )
    metrics = compute_metrics(
        series, final_indoor_temperature_c=21.0, comfort_lower_c=20.0, comfort_upper_c=22.0
    )
    assert metrics["occupied_comfort_percent"] == pytest.approx(50.0)
    assert metrics["occupied_discomfort_hours"] == pytest.approx(1.0)
    assert metrics["occupied_degree_hours_below"] == pytest.approx(1.0 * 0.5)
    assert metrics["occupied_degree_hours_above"] == pytest.approx(1.0 * 0.5)
    assert metrics["max_occupied_comfort_deviation_c"] == pytest.approx(1.0)
    assert metrics["total_electrical_energy_kwh"] == 0.0
    assert metrics["heater_activation_count"] == 0


def test_final_partial_step_is_weighted_by_its_duration():
    series = make_series(
        temperatures=[19.0, 23.0],
        occupied=[True, True],
        heater_on=[True, True],
        step_energy_kwh=[1.0, 0.5],
        step_seconds=[3600.0, 1800.0],
    )
    metrics = compute_metrics(
        series, final_indoor_temperature_c=23.0, comfort_lower_c=20.0, comfort_upper_c=22.0
    )
    assert metrics["simulated_duration_seconds"] == pytest.approx(5400.0)
    assert metrics["heater_on_seconds"] == pytest.approx(5400.0)
    assert metrics["heater_duty_cycle_percent"] == pytest.approx(100.0)
    # Mean weighted by duration: (19*3600 + 23*1800) / 5400 = 20.3333
    assert metrics["average_indoor_temperature_c"] == pytest.approx((19.0 * 3600 + 23.0 * 1800) / 5400.0)
    # Comfort: 3600 s inside (19 -> outside, 23 -> outside)? 19 is outside and 23 is outside -> 0 %.
    assert metrics["occupied_comfort_percent"] == pytest.approx(0.0)
    assert metrics["occupied_degree_hours_below"] == pytest.approx(1.0)
    assert metrics["occupied_degree_hours_above"] == pytest.approx(0.5)


def test_compute_metrics_rejects_invalid_inputs():
    good = make_series([21.0], [True], [False], [0.0])
    with pytest.raises(ValueError):
        compute_metrics(good, final_indoor_temperature_c=21.0, comfort_lower_c=22.0, comfort_upper_c=20.0)
    empty = make_series([], [], [], [])
    with pytest.raises(ValueError):
        compute_metrics(empty, final_indoor_temperature_c=21.0, comfort_lower_c=20.0, comfort_upper_c=22.0)


def test_energy_saving_percent_formula_and_zero_division():
    assert energy_saving_percent(40.0, 30.0) == pytest.approx(25.0)
    assert energy_saving_percent(40.0, 40.0) == pytest.approx(0.0)
    assert energy_saving_percent(40.0, 50.0) == pytest.approx(-25.0)
    assert energy_saving_percent(0.0, 0.0) is None
    assert energy_saving_percent(0.0, 5.0) is None


def metrics_stub(**overrides):
    stub = {
        "total_electrical_energy_kwh": 100.0,
        "total_thermal_energy_delivered_kwh": 95.0,
        "occupied_comfort_percent": 90.0,
        "occupied_discomfort_seconds": 2880.0,
        "occupied_degree_hours_below": 0.8,
        "occupied_degree_hours_above": 0.0,
        "occupied_discomfort_hours": 0.8,
        "max_occupied_comfort_deviation_c": 0.8,
        "average_indoor_temperature_c": 20.5,
        "min_indoor_temperature_c": 18.0,
        "max_indoor_temperature_c": 22.0,
        "indoor_temperature_std_c": 1.1,
        "final_indoor_temperature_c": 21.0,
        "heater_on_hours": 20.0,
        "heater_activation_count": 2.0,
        "heater_duty_cycle_percent": 83.3,
    }
    stub.update(overrides)
    return stub


def compare(base_overrides, alt_overrides):
    return compare_metrics(
        baseline=metrics_stub(**base_overrides),
        alternative=metrics_stub(**alt_overrides),
        baseline_controller="thermostat",
        alternative_controller="occupancy_aware",
        comfort_lower_c=20.0,
        comfort_upper_c=22.0,
    )


def test_comparison_reports_comfort_degradation_as_tradeoff():
    result = compare({}, {"total_electrical_energy_kwh": 80.0, "occupied_comfort_percent": 60.0})
    energy = result["energy_comparison"]
    comfort = result["comfort_comparison"]
    summary = result["summary"]
    assert energy["outcome"] == "saving"
    assert energy["energy_difference_kwh"] == pytest.approx(20.0)
    assert energy["energy_saving_percent"] == pytest.approx(20.0)
    assert comfort["outcome"] == "degraded"
    assert comfort["comfort_difference_percentage_points"] == pytest.approx(-30.0)
    assert summary["verdict"] == "energy_saved_comfort_degraded"
    assert "trade-off" in summary["overall_statement"]
    assert "not an overall performance improvement" in summary["overall_statement"]
    assert "comfort cost" in summary["comfort_statement"]


def test_comparison_energy_saved_with_improved_comfort():
    result = compare({}, {"total_electrical_energy_kwh": 80.0, "occupied_comfort_percent": 95.0})
    assert result["energy_comparison"]["outcome"] == "saving"
    assert result["comfort_comparison"]["outcome"] == "improved"
    assert result["summary"]["verdict"] == "energy_saved_comfort_improved"
    assert "trade-off" not in result["summary"]["overall_statement"]


def test_comparison_more_energy_and_better_comfort():
    result = compare({}, {"total_electrical_energy_kwh": 110.0, "occupied_comfort_percent": 95.0})
    assert result["energy_comparison"]["outcome"] == "increase"
    assert result["energy_comparison"]["energy_saving_percent"] == pytest.approx(-10.0)
    assert "more electrical energy" in result["summary"]["energy_statement"]
    assert result["comfort_comparison"]["outcome"] == "improved"
    assert result["summary"]["verdict"] == "energy_not_saved_comfort_improved"


def test_comparison_equal_and_unchanged_outcomes():
    equal = compare({}, {})
    assert equal["energy_comparison"]["outcome"] == "equal"
    assert equal["energy_comparison"]["energy_saving_percent"] == pytest.approx(0.0)
    assert equal["comfort_comparison"]["outcome"] == "unchanged"
    assert equal["summary"]["verdict"] == "energy_not_saved_comfort_unchanged"
    tiny = compare({}, {"total_electrical_energy_kwh": 90.0, "occupied_comfort_percent": 89.99})
    assert tiny["comfort_comparison"]["outcome"] == "unchanged"
    assert tiny["summary"]["verdict"] == "energy_saved_comfort_unchanged"


def test_comparison_handles_zero_baseline_energy():
    result = compare({"total_electrical_energy_kwh": 0.0}, {"total_electrical_energy_kwh": 0.0})
    assert result["energy_comparison"]["energy_saving_percent"] is None
    assert result["energy_comparison"]["outcome"] == "not_comparable"
    assert "No relative energy saving" in result["summary"]["energy_statement"]
    assert result["summary"]["verdict"] == "energy_not_saved_comfort_unchanged"


def test_comparison_includes_secondary_metrics():
    result = compare({}, {"heater_on_hours": 12.0, "heater_activation_count": 5.0})
    other = result["other_comparisons"]
    assert other["heater_on_hours"]["difference"] == pytest.approx(-8.0)
    assert other["heater_activation_count"]["difference"] == pytest.approx(3.0)
    for key in ("indoor_temperature_std_c", "occupied_degree_hours_below", "average_indoor_temperature_c"):
        assert key in other
