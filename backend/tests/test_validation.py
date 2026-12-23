"""Tests of model validation, time-step sensitivity and robustness experiments."""
from __future__ import annotations

import math

import pytest

from app.models.thermal_room import analytical_temperature_c
from app.simulation.engine import run_simulation
from app.validation import (
    run_analytical_comparison,
    run_heater_power_robustness,
    run_model_validation,
    run_physical_checks,
    run_robustness_experiments,
    run_sensor_noise_robustness,
    run_time_step_sensitivity,
)


# ------------------------------------------------------------ physical validation
def test_physical_checks_all_pass_for_default_parameters(default_config):
    checks = run_physical_checks(default_config.physical)
    assert len(checks) == 7
    assert {check["id"] for check in checks} == {
        "parameter_validation",
        "heat_transfer_direction",
        "heating_raises_temperature",
        "cooling_lowers_temperature",
        "equilibrium_heater_off",
        "equilibrium_heater_on",
        "time_constant_response",
    }
    for check in checks:
        assert check["passed"] is True, f"{check['id']}: {check['detail']}"
        assert check["detail"]
    by_id = {check["id"]: check for check in checks}
    assert "5.0000 °C" in by_id["equilibrium_heater_off"]["detail"]
    assert "24.0000 °C" in by_id["equilibrium_heater_on"]["detail"]
    assert "50000.0 s" in by_id["time_constant_response"]["detail"]


def test_physical_checks_fail_honestly_without_heating_power(config_factory):
    config = config_factory({"physical": {"heater_power_w": 0.0}})
    checks = {check["id"]: check for check in run_physical_checks(config.physical)}
    assert checks["heating_raises_temperature"]["passed"] is False
    assert checks["equilibrium_heater_on"]["passed"] is True  # with 0 W the equilibrium equals the OFF case


# ------------------------------------------------------------------- analytical
def test_analytical_comparison_reference_values(default_config):
    comparison = run_analytical_comparison(default_config.physical)
    assert comparison["time_step_seconds"] == 60.0
    assert comparison["duration_hours"] == 24.0
    assert comparison["reference_outdoor_temperature_c"] == 5.0
    assert comparison["time_constant_s"] == pytest.approx(50_000.0)
    assert comparison["equilibrium_heater_off_c"] == pytest.approx(5.0)
    assert comparison["equilibrium_heater_on_c"] == pytest.approx(24.0)
    cases = {case["case"]: case for case in comparison["cases"]}
    assert set(cases) == {"heater_on", "heater_off"}
    on, off = cases["heater_on"], cases["heater_off"]
    # Published reference values: ~22.93 °C (heating), ~7.31 °C (no heating) after 24 h.
    assert on["analytical_final_temperature_c"] == pytest.approx(22.93, abs=0.01)
    assert off["analytical_final_temperature_c"] == pytest.approx(7.31, abs=0.01)
    assert on["numerical_final_temperature_c"] > on["analytical_final_temperature_c"]
    assert off["numerical_final_temperature_c"] < off["analytical_final_temperature_c"]
    for case in cases.values():
        assert 0.0 < case["absolute_error_c"] < 0.05
        assert case["absolute_error_c"] == pytest.approx(
            abs(case["numerical_final_temperature_c"] - case["analytical_final_temperature_c"])
        )
        assert case["relative_error_percent"] == pytest.approx(
            case["absolute_error_c"] / abs(case["analytical_final_temperature_c"]) * 100.0
        )
        assert case["within_tolerance"] is True
        assert case["passed"] is True
    assert comparison["passed"] is True


# ---------------------------------------------------------- time-step sensitivity
def test_time_step_sensitivity_shows_decreasing_error(default_config):
    sensitivity = run_time_step_sensitivity(default_config.physical)
    assert [entry["time_step_seconds"] for entry in sensitivity["steps"]] == [60.0, 30.0, 10.0]
    assert all(entry["stable"] for entry in sensitivity["steps"])
    for case in ("heater_on", "heater_off"):
        errors = [entry["cases"][case]["absolute_error_c"] for entry in sensitivity["steps"]]
        assert errors[0] > errors[1] > errors[2] > 0.0
        # Halving the step roughly halves the error; reducing 60 -> 10 s cuts it by about 6x.
        assert errors[0] / errors[2] == pytest.approx(6.0, rel=0.05)
        assert all(entry["cases"][case]["within_tolerance"] for entry in sensitivity["steps"])
    assert sensitivity["errors_decrease_as_step_shrinks"] is True
    assert sensitivity["all_within_tolerance"] is True
    assert sensitivity["passed"] is True


def test_time_step_sensitivity_handles_unstable_steps(default_config):
    from app.config import PhysicalConfig

    # R*C = 0.001 * 1e4 = 10 s -> Forward Euler is stable only for dt < 2*R*C = 20 s.
    # Of the tested steps (60, 30, 10 s) only 10 s is stable; the others are refused.
    raw = default_config.physical.model_dump()
    physical = PhysicalConfig(
        **{**raw, "thermal_resistance_k_per_w": 0.001, "thermal_capacitance_j_per_k": 10_000.0}
    )
    sensitivity = run_time_step_sensitivity(physical)
    stability = {entry["time_step_seconds"]: entry["stable"] for entry in sensitivity["steps"]}
    assert stability == {60.0: False, 30.0: False, 10.0: True}
    unstable_notes = sensitivity["steps"][0]["cases"]["heater_on"]
    assert unstable_notes["numerical_final_temperature_c"] is None
    assert unstable_notes["within_tolerance"] is False
    assert "unstable" in unstable_notes["note"].lower()
    assert sensitivity["errors_decrease_as_step_shrinks"] is None
    assert sensitivity["all_within_tolerance"] is False
    assert sensitivity["passed"] is False


# --------------------------------------------------------------- full validation
def test_full_validation_passes_with_default_parameters():
    report = run_model_validation()
    assert report["status"] == "passed"
    assert report["summary_counts"] == {
        "physical_checks_passed": 7,
        "physical_checks_total": 7,
        "analytical_cases_passed": 2,
        "analytical_cases_total": 2,
        "time_step_sensitivity_passed": True,
    }
    assert report["analytical_comparison"]["passed"] is True
    assert report["time_step_sensitivity"]["passed"] is True


def test_analytical_comparison_fails_honestly_when_time_step_is_too_coarse(config_factory):
    # tau = 0.01 * 5e5 = 5000 s, dt = 600 s (stable since 600 < 2*tau = 10 000 s) over 1 h.
    # With only 6 steps, the first-order Euler error (~0.13 K / 0.29 K) exceeds the 0.05 K tolerance.
    config = config_factory({"physical": {"thermal_capacitance_j_per_k": 500_000.0}})
    comparison = run_analytical_comparison(config.physical, time_step_seconds=600.0, duration_hours=1.0)
    assert comparison["passed"] is False
    assert len(comparison["cases"]) == 2
    assert all(case["passed"] is False and case["within_tolerance"] is False for case in comparison["cases"])
    assert all(case["absolute_error_c"] > comparison["tolerance_c"] for case in comparison["cases"])
    # Coarse steps are also visible as larger errors than the default 60 s step over the same hour.
    finer = run_analytical_comparison(config.physical, time_step_seconds=60.0, duration_hours=1.0)
    for coarse_case, fine_case in zip(comparison["cases"], finer["cases"]):
        assert coarse_case["absolute_error_c"] > fine_case["absolute_error_c"]


def test_full_validation_fails_honestly_when_a_physical_check_fails(config_factory):
    # A zero-power heater cannot raise the room temperature: the physical check must fail.
    config = config_factory({"physical": {"heater_power_w": 0.0}})
    report = run_model_validation(config)
    assert report["status"] == "failed"
    failed = [check["id"] for check in report["physical_checks"] if not check["passed"]]
    assert failed == ["heating_raises_temperature"]
    assert report["summary_counts"]["physical_checks_passed"] == 6
    assert report["summary_counts"]["physical_checks_total"] == 7
    # The remaining checks are still executed and reported.
    assert report["summary_counts"]["analytical_cases_passed"] == 2
    assert report["summary_counts"]["time_step_sensitivity_passed"] is True


def test_validation_uses_supplied_physical_parameters(config_factory):
    config = config_factory({"physical": {"thermal_resistance_k_per_w": 0.02}})
    report = run_model_validation(config)
    assert report["status"] == "passed"
    comparison = report["analytical_comparison"]
    assert comparison["equilibrium_heater_off_c"] == pytest.approx(5.0)
    assert comparison["equilibrium_heater_on_c"] == pytest.approx(43.0)
    expected_on = analytical_temperature_c(
        initial_temperature_c=18.0,
        outdoor_temperature_c=5.0,
        thermal_resistance_k_per_w=0.02,
        thermal_capacitance_j_per_k=5_000_000.0,
        heater_thermal_power_w=1900.0,
        internal_heat_gains_w=0.0,
        elapsed_seconds=86_400.0,
    )
    cases = {case["case"]: case for case in comparison["cases"]}
    assert cases["heater_on"]["analytical_final_temperature_c"] == pytest.approx(expected_on, rel=1e-12)
    assert report["physical"]["thermal_resistance_k_per_w"] == 0.02


# -------------------------------------------------------------------- robustness
def test_sensor_noise_robustness_structure_and_values():
    report = run_sensor_noise_robustness()
    assert [level["noise_std_c"] for level in report["levels"]] == [0.0, 0.2, 0.5]
    assert {level["seed"] for level in report["levels"]} == {42}
    assert report["seed"] == 42
    for level in report["levels"]:
        assert set(level["controllers"]) == {"thermostat", "occupancy_aware"}
        for controller in level["controllers"].values():
            assert 0.0 <= controller["occupied_comfort_percent"] <= 100.0
            assert controller["heater_activation_count"] >= 0
            assert controller["total_electrical_energy_kwh"] >= 0.0
        for change in level["change_vs_no_noise"].values():
            assert set(change) == {
                "switching_delta",
                "comfort_delta_percentage_points",
                "energy_delta_kwh",
                "heater_on_hours_delta",
            }
    # The noise-free level must match the ordinary simulation exactly.
    base = run_simulation().metrics
    noise_free = report["levels"][0]["controllers"]["occupancy_aware"]
    assert noise_free["total_electrical_energy_kwh"] == pytest.approx(base["total_electrical_energy_kwh"])
    assert noise_free["heater_activation_count"] == base["heater_activation_count"]
    assert report["levels"][0]["change_vs_no_noise"]["occupancy_aware"]["switching_delta"] == 0.0
    # Large noise causes noticeably more heater switching for the thermostat.
    thermostat_levels = {level["id"]: level["controllers"]["thermostat"] for level in report["levels"]}
    assert thermostat_levels["large"]["heater_activation_count"] > thermostat_levels["none"]["heater_activation_count"]
    assert report["levels"][2]["change_vs_no_noise"]["thermostat"]["switching_delta"] > 0.0


def test_sensor_noise_robustness_is_reproducible():
    first = run_sensor_noise_robustness()
    second = run_sensor_noise_robustness()
    assert first == second


def test_heater_power_robustness_structure_limits_and_unreachable_targets():
    report = run_heater_power_robustness()
    assert report["nominal_heater_power_w"] == 2000.0
    assert report["all_power_limits_respected"] is True
    powers = [level["heater_power_w"] for level in report["levels"]]
    assert powers == pytest.approx([2000.0, 1500.0, 1000.0, 700.0])
    expected_equilibria = [24.0, 19.25, 14.5, 11.65]
    for level, expected_equilibrium in zip(report["levels"], expected_equilibria):
        assert level["equilibrium_temperature_at_mean_outdoor_c"] == pytest.approx(expected_equilibrium)
        limit = level["heater_power_w"]
        assert level["max_electrical_power_w"] == pytest.approx(limit)
        assert level["max_thermal_power_w"] == pytest.approx(0.95 * limit)
        for controller_id, metrics in level["controllers"].items():
            # The virtual heater never exceeds the configured limit and the plant uses it.
            assert metrics["power_limit_respected"] is True
            assert metrics["max_observed_electrical_power_w"] == pytest.approx(limit)
            assert metrics["max_observed_thermal_power_w"] == pytest.approx(0.95 * limit)
            # Energy = limited power * ON time (rounding tolerance for the 35 % level).
            assert metrics["total_electrical_energy_kwh"] == pytest.approx(
                metrics["heater_on_hours"] * limit / 1000.0, rel=1e-6, abs=1e-6
            )
    nominal, reduced_75, reduced_50, reduced_35 = report["levels"]
    assert nominal["comfort_lower_reachable_at_mean_outdoor"] is True
    assert nominal["occupied_setpoint_reachable_at_mean_outdoor"] is True
    for level in (reduced_75, reduced_50, reduced_35):
        assert level["comfort_lower_reachable_at_mean_outdoor"] is False
        assert level["occupied_setpoint_reachable_at_mean_outdoor"] is False
        # The occupancy-aware controller flags the target as unreachable during unoccupied steps.
        assert level["controllers"]["occupancy_aware"]["unreachable_target_steps"] > 0
        assert level["controllers"]["thermostat"]["unreachable_target_steps"] == 0
    # Comfort degrades honestly when the heater is undersized.
    assert nominal["controllers"]["occupancy_aware"]["occupied_comfort_percent"] > 0.0
    assert reduced_35["controllers"]["occupancy_aware"]["occupied_comfort_percent"] == 0.0
    assert reduced_35["controllers"]["thermostat"]["occupied_comfort_percent"] == 0.0
    assert (
        nominal["controllers"]["thermostat"]["occupied_comfort_percent"]
        >= reduced_75["controllers"]["thermostat"]["occupied_comfort_percent"]
    )
    # At 700 W the room can never get warmer than its 18 °C initial temperature in this weather.
    assert reduced_35["controllers"]["occupancy_aware"]["max_indoor_temperature_c"] == pytest.approx(18.0)
    assert reduced_35["controllers"]["thermostat"]["max_indoor_temperature_c"] == pytest.approx(18.0)


def test_full_robustness_suite_structure():
    report = run_robustness_experiments()
    assert set(report) == {"config", "sensor_noise", "power_limitation"}
    assert report["power_limitation"]["all_power_limits_respected"] is True
    assert len(report["sensor_noise"]["levels"]) == 3
    assert len(report["power_limitation"]["levels"]) == 4
