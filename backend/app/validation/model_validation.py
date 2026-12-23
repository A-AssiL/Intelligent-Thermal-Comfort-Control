"""Physical model validation, analytical comparison and time-step sensitivity.

Validation always uses the published reference conditions:

* constant outdoor temperature of 5 °C,
* 24 h duration,
* open-loop heater (constantly ON or constantly OFF), so no controller is involved.

The physical parameters are taken from the submitted configuration (the default
configuration when none is supplied), so the analytical reference is always
computed from the same parameters - expected values are never hardcoded into
the simulation engine.
"""
from __future__ import annotations

import math
from typing import Any

from ..config import ExperimentConfig, PhysicalConfig, load_default_config
from ..models.heater import VirtualHeater
from ..models.thermal_room import (
    ThermalRoom,
    analytical_temperature_c,
    equilibrium_temperature_c,
    validate_thermal_parameters,
)
from ..simulation.engine import validate_time_step

VALIDATION_OUTDOOR_TEMPERATURE_C = 5.0
VALIDATION_DURATION_HOURS = 24.0
VALIDATION_TIME_STEP_SECONDS = 60.0
TIME_STEP_LEVELS_S: tuple[float, ...] = (60.0, 30.0, 10.0)
ANALYTICAL_TOLERANCE_C = 0.05

_HEATER_CASES: tuple[tuple[str, bool], ...] = (("heater_on", True), ("heater_off", False))


def _require_physical(physical: PhysicalConfig | None) -> PhysicalConfig:
    return physical if physical is not None else load_default_config().physical


def _delivered_power_w(physical: PhysicalConfig, heater_on: bool) -> float:
    if not heater_on:
        return 0.0
    return physical.heater_efficiency * physical.heater_power_w


def _integrate_open_loop(
    physical: PhysicalConfig,
    *,
    outdoor_temperature_c: float,
    heater_on: bool,
    time_step_seconds: float,
    duration_hours: float,
) -> float:
    """Forward Euler integration with a fixed heater state; returns final temperature."""
    validate_time_step(
        time_step_seconds,
        physical.thermal_resistance_k_per_w,
        physical.thermal_capacitance_j_per_k,
    )
    room = ThermalRoom(
        thermal_resistance_k_per_w=physical.thermal_resistance_k_per_w,
        thermal_capacitance_j_per_k=physical.thermal_capacitance_j_per_k,
        initial_indoor_temperature_c=physical.initial_indoor_temperature_c,
        internal_heat_gains_w=physical.internal_heat_gains_w,
    )
    delivered_power = _delivered_power_w(physical, heater_on)
    duration_s = duration_hours * 3600.0
    number_of_steps = int(math.ceil(duration_s / time_step_seconds - 1e-9))
    simulated = 0.0
    for _ in range(number_of_steps):
        step_seconds = min(time_step_seconds, duration_s - simulated)
        if step_seconds <= 1e-9:
            break
        room.step(
            time_step_seconds=step_seconds,
            outdoor_temperature_c=outdoor_temperature_c,
            heater_thermal_power_w=delivered_power,
        )
        simulated += step_seconds
    return room.indoor_temperature_c


def _analytical_final(
    physical: PhysicalConfig, *, outdoor_temperature_c: float, heater_on: bool, duration_hours: float
) -> float:
    return analytical_temperature_c(
        initial_temperature_c=physical.initial_indoor_temperature_c,
        outdoor_temperature_c=outdoor_temperature_c,
        thermal_resistance_k_per_w=physical.thermal_resistance_k_per_w,
        thermal_capacitance_j_per_k=physical.thermal_capacitance_j_per_k,
        heater_thermal_power_w=_delivered_power_w(physical, heater_on),
        internal_heat_gains_w=physical.internal_heat_gains_w,
        elapsed_seconds=duration_hours * 3600.0,
    )


def _expect_value_error(factory: Any) -> bool:
    try:
        factory()
    except ValueError:
        return True
    return False


def run_physical_checks(physical: PhysicalConfig | None = None) -> list[dict[str, Any]]:
    """Executable physical sanity checks of the model and its components."""
    p = _require_physical(physical)
    r = p.thermal_resistance_k_per_w
    c = p.thermal_capacitance_j_per_k
    tau = r * c
    initial = p.initial_indoor_temperature_c
    delivered = p.heater_efficiency * p.heater_power_w
    outdoor_reference = VALIDATION_OUTDOOR_TEMPERATURE_C

    checks: list[dict[str, Any]] = []

    # 1. parameter validation -------------------------------------------------
    invalid_inputs_rejected = all(
        [
            _expect_value_error(lambda: ThermalRoom(thermal_resistance_k_per_w=0.0, thermal_capacitance_j_per_k=c, initial_indoor_temperature_c=initial)),
            _expect_value_error(lambda: ThermalRoom(thermal_resistance_k_per_w=0.01, thermal_capacitance_j_per_k=-1.0, initial_indoor_temperature_c=initial)),
            _expect_value_error(lambda: ThermalRoom(thermal_resistance_k_per_w=r, thermal_capacitance_j_per_k=c, initial_indoor_temperature_c=initial, internal_heat_gains_w=-5.0)),
            _expect_value_error(lambda: VirtualHeater(rated_power_w=-10.0, efficiency=0.95)),
            _expect_value_error(lambda: VirtualHeater(rated_power_w=2000.0, efficiency=0.0)),
            _expect_value_error(lambda: VirtualHeater(rated_power_w=2000.0, efficiency=1.2)),
            _expect_value_error(lambda: VirtualHeater(rated_power_w=2000.0, efficiency=0.95, power_limit_w=2500.0)),
            _expect_value_error(lambda: validate_time_step(0.0, r, c)),
            _expect_value_error(lambda: validate_time_step(2.0 * tau, r, c)),
            _expect_value_error(lambda: validate_thermal_parameters(-0.01, c)),
        ]
    )
    checks.append(
        {
            "id": "parameter_validation",
            "name": "Invalid physical parameters and time steps are rejected",
            "passed": invalid_inputs_rejected,
            "detail": (
                "R <= 0, C <= 0, Q_int < 0, eta outside (0, 1], P_h < 0, power limit > rated power, "
                "dt <= 0 and dt >= 2*R*C all raised ValueError."
                if invalid_inputs_rejected
                else "At least one invalid parameter was accepted."
            ),
        }
    )

    # 2. heat-transfer direction ---------------------------------------------
    room = ThermalRoom(
        thermal_resistance_k_per_w=r,
        thermal_capacitance_j_per_k=c,
        initial_indoor_temperature_c=initial,
        internal_heat_gains_w=p.internal_heat_gains_w,
    )
    cold_outdoor = initial - 10.0
    warm_outdoor = initial + 10.0
    q_cold = room.heat_transfer_to_outdoor_w(cold_outdoor)
    q_warm = room.heat_transfer_to_outdoor_w(warm_outdoor)
    expected_q_cold = (cold_outdoor - initial) / r
    direction_ok = (
        q_cold < 0.0
        and q_warm > 0.0
        and math.isclose(q_cold, expected_q_cold, rel_tol=1e-12, abs_tol=1e-12)
        and math.isclose(q_warm, -expected_q_cold, rel_tol=1e-12, abs_tol=1e-12)
    )
    checks.append(
        {
            "id": "heat_transfer_direction",
            "name": "Envelope heat transfer has the correct sign",
            "passed": direction_ok,
            "detail": (
                f"Q_out = (T_o - T_i)/R = {q_cold:.1f} W when T_o is 10 K below T_i (negative = heat loss) "
                f"and {q_warm:.1f} W when T_o is 10 K above T_i."
            ),
        }
    )

    # 3. heating raises the temperature --------------------------------------
    heating_room = ThermalRoom(
        thermal_resistance_k_per_w=r,
        thermal_capacitance_j_per_k=c,
        initial_indoor_temperature_c=initial,
        internal_heat_gains_w=p.internal_heat_gains_w,
    )
    heating_room.step(time_step_seconds=60.0, outdoor_temperature_c=initial, heater_thermal_power_w=delivered)
    heating_delta = heating_room.indoor_temperature_c - initial
    expected_heating_delta = 60.0 * (delivered + p.internal_heat_gains_w) / c
    heating_ok = delivered > 0.0 and heating_delta > 0.0 and math.isclose(
        heating_delta, expected_heating_delta, rel_tol=1e-9, abs_tol=1e-12
    )
    checks.append(
        {
            "id": "heating_raises_temperature",
            "name": "Heating raises the indoor temperature",
            "passed": heating_ok,
            "detail": (
                f"With T_o = T_i and Q_h = eta*P_h = {delivered:.1f} W, one 60 s step raised T_i by "
                f"{heating_delta:.6f} K (expected dt*Q_h/C = {expected_heating_delta:.6f} K)."
            ),
        }
    )

    # 4. cooling lowers the temperature --------------------------------------
    cooling_room = ThermalRoom(
        thermal_resistance_k_per_w=r,
        thermal_capacitance_j_per_k=c,
        initial_indoor_temperature_c=initial,
        internal_heat_gains_w=p.internal_heat_gains_w,
    )
    cooling_room.step(time_step_seconds=60.0, outdoor_temperature_c=initial - 10.0, heater_thermal_power_w=0.0)
    cooling_delta = cooling_room.indoor_temperature_c - initial
    expected_cooling_delta = 60.0 * ((-10.0) / r + p.internal_heat_gains_w) / c
    cooling_ok = cooling_delta < 0.0 and math.isclose(
        cooling_delta, expected_cooling_delta, rel_tol=1e-9, abs_tol=1e-12
    )
    checks.append(
        {
            "id": "cooling_lowers_temperature",
            "name": "Heater OFF with colder outdoors lowers the indoor temperature",
            "passed": cooling_ok,
            "detail": (
                f"With Q_h = 0 and T_o = T_i - 10 K, one 60 s step changed T_i by {cooling_delta:.6f} K "
                f"(expected {expected_cooling_delta:.6f} K)."
            ),
        }
    )

    # 5. equilibrium with heater OFF -----------------------------------------
    eq_off = equilibrium_temperature_c(outdoor_reference, r, 0.0, p.internal_heat_gains_w)
    eq_off_expected = outdoor_reference + r * p.internal_heat_gains_w
    hold_room = ThermalRoom(
        thermal_resistance_k_per_w=r,
        thermal_capacitance_j_per_k=c,
        initial_indoor_temperature_c=eq_off,
        internal_heat_gains_w=p.internal_heat_gains_w,
    )
    for _ in range(60):
        hold_room.step(
            time_step_seconds=60.0, outdoor_temperature_c=outdoor_reference, heater_thermal_power_w=0.0
        )
    eq_off_hold_error = abs(hold_room.indoor_temperature_c - eq_off)
    eq_off_ok = math.isclose(eq_off, eq_off_expected, rel_tol=1e-12, abs_tol=1e-12) and eq_off_hold_error < 1e-9
    checks.append(
        {
            "id": "equilibrium_heater_off",
            "name": "Equilibrium temperature with heater OFF",
            "passed": eq_off_ok,
            "detail": (
                f"T_eq(OFF) = T_o + R*Q_int = {eq_off:.4f} °C at T_o = {outdoor_reference:.1f} °C; "
                f"a room initialised at T_eq drifted {eq_off_hold_error:.2e} K over 60 steps."
            ),
        }
    )

    # 6. equilibrium with heater ON ------------------------------------------
    eq_on = equilibrium_temperature_c(outdoor_reference, r, delivered, p.internal_heat_gains_w)
    eq_on_expected = outdoor_reference + r * (delivered + p.internal_heat_gains_w)
    hold_room_on = ThermalRoom(
        thermal_resistance_k_per_w=r,
        thermal_capacitance_j_per_k=c,
        initial_indoor_temperature_c=eq_on,
        internal_heat_gains_w=p.internal_heat_gains_w,
    )
    for _ in range(60):
        hold_room_on.step(
            time_step_seconds=60.0, outdoor_temperature_c=outdoor_reference, heater_thermal_power_w=delivered
        )
    eq_on_hold_error = abs(hold_room_on.indoor_temperature_c - eq_on)
    eq_on_ok = math.isclose(eq_on, eq_on_expected, rel_tol=1e-12, abs_tol=1e-12) and eq_on_hold_error < 1e-9
    checks.append(
        {
            "id": "equilibrium_heater_on",
            "name": "Equilibrium temperature with heater ON",
            "passed": eq_on_ok,
            "detail": (
                f"T_eq(ON) = T_o + R*(eta*P_h + Q_int) = {eq_on:.4f} °C at T_o = {outdoor_reference:.1f} °C; "
                f"a room initialised at T_eq drifted {eq_on_hold_error:.2e} K over 60 steps."
            ),
        }
    )

    # 7. time constant ---------------------------------------------------------
    t_eq_for_tau = equilibrium_temperature_c(outdoor_reference, r, delivered, p.internal_heat_gains_w)
    t_at_tau = analytical_temperature_c(
        initial_temperature_c=initial,
        outdoor_temperature_c=outdoor_reference,
        thermal_resistance_k_per_w=r,
        thermal_capacitance_j_per_k=c,
        heater_thermal_power_w=delivered,
        internal_heat_gains_w=p.internal_heat_gains_w,
        elapsed_seconds=tau,
    )
    ratio = (t_at_tau - t_eq_for_tau) / (initial - t_eq_for_tau) if initial != t_eq_for_tau else math.exp(-1.0)
    tau_ok = math.isclose(tau, r * c, rel_tol=1e-12) and math.isclose(ratio, math.exp(-1.0), rel_tol=1e-9)
    checks.append(
        {
            "id": "time_constant_response",
            "name": "Thermal time constant and 63.2 % step response",
            "passed": tau_ok,
            "detail": (
                f"tau = R*C = {tau:.1f} s; the analytical solution keeps {ratio * 100:.2f} % of the initial "
                "deviation from equilibrium after one time constant (e^-1 = 36.79 %)."
            ),
        }
    )

    return checks


def run_analytical_comparison(
    physical: PhysicalConfig | None = None,
    *,
    time_step_seconds: float = VALIDATION_TIME_STEP_SECONDS,
    duration_hours: float = VALIDATION_DURATION_HOURS,
) -> dict[str, Any]:
    """Compare Forward Euler integration with the exact analytical solution."""
    p = _require_physical(physical)
    outdoor = VALIDATION_OUTDOOR_TEMPERATURE_C
    cases: list[dict[str, Any]] = []
    for label, heater_on in _HEATER_CASES:
        analytical = _analytical_final(
            p, outdoor_temperature_c=outdoor, heater_on=heater_on, duration_hours=duration_hours
        )
        numerical: float | None
        note: str | None = None
        try:
            numerical = _integrate_open_loop(
                p,
                outdoor_temperature_c=outdoor,
                heater_on=heater_on,
                time_step_seconds=time_step_seconds,
                duration_hours=duration_hours,
            )
        except ValueError as exc:
            numerical = None
            note = str(exc)
        if numerical is None:
            absolute_error = None
            relative_error = None
            within_tolerance = False
        else:
            absolute_error = abs(numerical - analytical)
            relative_error = absolute_error / abs(analytical) * 100.0 if analytical != 0.0 else None
            within_tolerance = absolute_error <= ANALYTICAL_TOLERANCE_C
        cases.append(
            {
                "case": label,
                "heater_on": heater_on,
                "delivered_thermal_power_w": _delivered_power_w(p, heater_on),
                "analytical_final_temperature_c": analytical,
                "numerical_final_temperature_c": numerical,
                "absolute_error_c": absolute_error,
                "relative_error_percent": relative_error,
                "within_tolerance": within_tolerance,
                "passed": bool(within_tolerance),
                "note": note,
            }
        )
    return {
        "reference_outdoor_temperature_c": outdoor,
        "duration_hours": duration_hours,
        "time_step_seconds": time_step_seconds,
        "tolerance_c": ANALYTICAL_TOLERANCE_C,
        "initial_indoor_temperature_c": p.initial_indoor_temperature_c,
        "equilibrium_heater_off_c": equilibrium_temperature_c(outdoor, p.thermal_resistance_k_per_w, 0.0, p.internal_heat_gains_w),
        "equilibrium_heater_on_c": equilibrium_temperature_c(
            outdoor, p.thermal_resistance_k_per_w, _delivered_power_w(p, True), p.internal_heat_gains_w
        ),
        "time_constant_s": p.thermal_resistance_k_per_w * p.thermal_capacitance_j_per_k,
        "cases": cases,
        "passed": all(case["passed"] for case in cases),
    }


def run_time_step_sensitivity(
    physical: PhysicalConfig | None = None,
    *,
    time_steps: tuple[float, ...] = TIME_STEP_LEVELS_S,
    duration_hours: float = VALIDATION_DURATION_HOURS,
) -> dict[str, Any]:
    """Integrate the same open-loop cases with several time steps and compare errors."""
    p = _require_physical(physical)
    outdoor = VALIDATION_OUTDOOR_TEMPERATURE_C
    steps: list[dict[str, Any]] = []
    for time_step in time_steps:
        entry: dict[str, Any] = {"time_step_seconds": float(time_step), "stable": True, "cases": {}}
        for label, heater_on in _HEATER_CASES:
            analytical = _analytical_final(
                p, outdoor_temperature_c=outdoor, heater_on=heater_on, duration_hours=duration_hours
            )
            try:
                numerical = _integrate_open_loop(
                    p,
                    outdoor_temperature_c=outdoor,
                    heater_on=heater_on,
                    time_step_seconds=time_step,
                    duration_hours=duration_hours,
                )
            except ValueError as exc:
                entry["stable"] = False
                entry["cases"][label] = {
                    "numerical_final_temperature_c": None,
                    "analytical_final_temperature_c": analytical,
                    "absolute_error_c": None,
                    "relative_error_percent": None,
                    "within_tolerance": False,
                    "note": str(exc),
                }
                continue
            absolute_error = abs(numerical - analytical)
            entry["cases"][label] = {
                "numerical_final_temperature_c": numerical,
                "analytical_final_temperature_c": analytical,
                "absolute_error_c": absolute_error,
                "relative_error_percent": absolute_error / abs(analytical) * 100.0 if analytical != 0.0 else None,
                "within_tolerance": absolute_error <= ANALYTICAL_TOLERANCE_C,
                "note": None,
            }
        steps.append(entry)

    stable_steps = [entry for entry in steps if entry["stable"]]
    convergence: dict[str, bool | None] = {}
    for label, _ in _HEATER_CASES:
        errors = [entry["cases"][label]["absolute_error_c"] for entry in stable_steps]
        if len(errors) >= 2:
            convergence[label] = all(first > second for first, second in zip(errors, errors[1:]))
        else:
            convergence[label] = None

    errors_decrease: bool | None
    if convergence["heater_on"] is None or convergence["heater_off"] is None:
        errors_decrease = None
    else:
        errors_decrease = bool(convergence["heater_on"] and convergence["heater_off"])

    all_within_tolerance = all(
        case["within_tolerance"] for entry in steps for case in entry["cases"].values()
    )
    passed = bool(steps) and all_within_tolerance and bool(errors_decrease)
    return {
        "reference_outdoor_temperature_c": outdoor,
        "duration_hours": duration_hours,
        "tolerance_c": ANALYTICAL_TOLERANCE_C,
        "steps": steps,
        "errors_decrease_as_step_shrinks": errors_decrease,
        "convergence_by_case": convergence,
        "all_within_tolerance": all_within_tolerance,
        "passed": passed,
    }


def run_model_validation(config: ExperimentConfig | None = None) -> dict[str, Any]:
    """Run all model validation experiments and return a structured report."""
    cfg = config if config is not None else load_default_config()
    physical = cfg.physical
    physical_checks = run_physical_checks(physical)
    analytical = run_analytical_comparison(physical)
    sensitivity = run_time_step_sensitivity(physical)

    physical_passed = sum(1 for check in physical_checks if check["passed"])
    analytical_passed = sum(1 for case in analytical["cases"] if case["passed"])
    all_passed = (
        physical_passed == len(physical_checks) and analytical["passed"] and sensitivity["passed"]
    )
    return {
        "status": "passed" if all_passed else "failed",
        "reference_conditions": {
            "outdoor_profile": "constant",
            "outdoor_temperature_c": VALIDATION_OUTDOOR_TEMPERATURE_C,
            "duration_hours": VALIDATION_DURATION_HOURS,
            "time_step_seconds": VALIDATION_TIME_STEP_SECONDS,
            "time_step_levels_seconds": list(TIME_STEP_LEVELS_S),
            "analytical_tolerance_c": ANALYTICAL_TOLERANCE_C,
        },
        "physical": physical.model_dump(mode="json"),
        "physical_checks": physical_checks,
        "analytical_comparison": analytical,
        "time_step_sensitivity": sensitivity,
        "summary_counts": {
            "physical_checks_passed": physical_passed,
            "physical_checks_total": len(physical_checks),
            "analytical_cases_passed": analytical_passed,
            "analytical_cases_total": len(analytical["cases"]),
            "time_step_sensitivity_passed": bool(sensitivity["passed"]),
        },
    }
