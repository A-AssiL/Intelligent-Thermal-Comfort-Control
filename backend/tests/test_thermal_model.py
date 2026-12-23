"""Tests of the single-zone thermal model and its analytical reference."""
from __future__ import annotations

import math

import pytest

from app.models.thermal_room import (
    ThermalRoom,
    analytical_temperature_c,
    equilibrium_temperature_c,
    heating_time_to_target_s,
    validate_thermal_parameters,
)

R = 0.01
C = 5_000_000.0
T_INITIAL = 18.0
T_OUTDOOR = 5.0
HEATER_POWER = 2000.0
EFFICIENCY = 0.95
DELIVERED_POWER = EFFICIENCY * HEATER_POWER  # 1900 W
TAU = R * C  # 50 000 s


def make_room(**overrides) -> ThermalRoom:
    arguments = {
        "thermal_resistance_k_per_w": R,
        "thermal_capacitance_j_per_k": C,
        "initial_indoor_temperature_c": T_INITIAL,
        "internal_heat_gains_w": 0.0,
    }
    arguments.update(overrides)
    return ThermalRoom(**arguments)


# --------------------------------------------------------------------- validation
@pytest.mark.parametrize(
    "overrides",
    [
        {"thermal_resistance_k_per_w": 0.0},
        {"thermal_resistance_k_per_w": -0.01},
        {"thermal_resistance_k_per_w": float("nan")},
        {"thermal_resistance_k_per_w": float("inf")},
        {"thermal_capacitance_j_per_k": 0.0},
        {"thermal_capacitance_j_per_k": -100.0},
        {"internal_heat_gains_w": -1.0},
        {"initial_indoor_temperature_c": float("nan")},
    ],
)
def test_room_rejects_invalid_parameters(overrides):
    with pytest.raises(ValueError):
        make_room(**overrides)


def test_validate_thermal_parameters_returns_floats():
    resistance, capacitance, gains = validate_thermal_parameters(1, 2, 3)
    assert (resistance, capacitance, gains) == (1.0, 2.0, 3.0)
    with pytest.raises(ValueError):
        validate_thermal_parameters(0.0, 2.0)
    with pytest.raises(ValueError):
        validate_thermal_parameters(1.0, 0.0)
    with pytest.raises(ValueError):
        validate_thermal_parameters(1.0, 2.0, -1.0)


def test_default_time_constant_and_equilibria():
    room = make_room()
    assert room.time_constant_s == pytest.approx(50_000.0)
    assert room.equilibrium_temperature_c(T_OUTDOOR, 0.0) == pytest.approx(5.0)
    assert room.equilibrium_temperature_c(T_OUTDOOR, DELIVERED_POWER) == pytest.approx(24.0)
    assert equilibrium_temperature_c(T_OUTDOOR, R, DELIVERED_POWER, 0.0) == pytest.approx(24.0)
    # Internal gains shift the equilibrium by R * Q_int.
    assert equilibrium_temperature_c(T_OUTDOOR, R, DELIVERED_POWER, 200.0) == pytest.approx(26.0)


# ------------------------------------------------------------------------ physics
def test_heat_transfer_term_sign_and_magnitude():
    room = make_room()
    # Colder outdoors: heat flows out of the room -> negative term.
    assert room.heat_transfer_to_outdoor_w(5.0) == pytest.approx((5.0 - 18.0) / R)
    assert room.heat_transfer_to_outdoor_w(5.0) == pytest.approx(-1300.0)
    # Warmer outdoors: heat flows into the room -> positive term.
    assert room.heat_transfer_to_outdoor_w(25.0) == pytest.approx(700.0)
    assert room.heat_transfer_to_outdoor_w(18.0) == 0.0


def test_heating_raises_temperature_under_cold_weather():
    room = make_room()
    new_temperature = room.step(
        time_step_seconds=60.0, outdoor_temperature_c=T_OUTDOOR, heater_thermal_power_w=DELIVERED_POWER
    )
    expected = T_INITIAL + 60.0 / C * ((T_OUTDOOR - T_INITIAL) / R + DELIVERED_POWER)
    assert new_temperature > T_INITIAL
    assert new_temperature == pytest.approx(expected, abs=1e-12)
    assert room.indoor_temperature_c == pytest.approx(18.0072, abs=1e-12)


def test_cooling_lowers_temperature_with_heater_off():
    room = make_room()
    new_temperature = room.step(
        time_step_seconds=60.0, outdoor_temperature_c=T_OUTDOOR, heater_thermal_power_w=0.0
    )
    expected = T_INITIAL + 60.0 / C * ((T_OUTDOOR - T_INITIAL) / R)
    assert new_temperature < T_INITIAL
    assert new_temperature == pytest.approx(expected, abs=1e-12)
    assert room.indoor_temperature_c == pytest.approx(17.9844, abs=1e-12)


def test_net_power_and_derivative_are_consistent():
    room = make_room(internal_heat_gains_w=100.0)
    net = room.net_thermal_power_w(T_OUTDOOR, DELIVERED_POWER)
    assert net == pytest.approx(-1300.0 + 1900.0 + 100.0)
    assert room.temperature_derivative_k_per_s(T_OUTDOOR, DELIVERED_POWER) == pytest.approx(700.0 / C)


def test_step_uses_explicit_euler_constant_rhs():
    """Two explicit Euler steps must equal two applications of the update formula."""
    room = make_room()
    manual = T_INITIAL
    for _ in range(2):
        manual = manual + 30.0 * ((4.0 - manual) / R + 1900.0) / C
        room.step(time_step_seconds=30.0, outdoor_temperature_c=4.0, heater_thermal_power_w=1900.0)
    assert room.indoor_temperature_c == pytest.approx(manual, abs=1e-12)


def test_equilibrium_states_are_stationary():
    for power, expected in ((0.0, 5.0), (DELIVERED_POWER, 24.0)):
        room = make_room(initial_indoor_temperature_c=expected)
        for _ in range(200):
            room.step(time_step_seconds=60.0, outdoor_temperature_c=T_OUTDOOR, heater_thermal_power_w=power)
        assert room.indoor_temperature_c == pytest.approx(expected, abs=1e-9)


def test_default_system_cools_toward_outdoor_temperature_without_heating():
    room = make_room()
    for _ in range(240):
        room.step(time_step_seconds=60.0, outdoor_temperature_c=T_OUTDOOR, heater_thermal_power_w=0.0)
    assert 5.0 < room.indoor_temperature_c < T_INITIAL  # approaching 5 °C from above


def test_step_rejects_invalid_inputs():
    room = make_room()
    with pytest.raises(ValueError):
        room.step(time_step_seconds=0.0, outdoor_temperature_c=5.0, heater_thermal_power_w=0.0)
    with pytest.raises(ValueError):
        room.step(time_step_seconds=-60.0, outdoor_temperature_c=5.0, heater_thermal_power_w=0.0)
    with pytest.raises(ValueError):
        room.step(time_step_seconds=60.0, outdoor_temperature_c=5.0, heater_thermal_power_w=-1.0)
    with pytest.raises(ValueError):
        room.step(time_step_seconds=60.0, outdoor_temperature_c=float("nan"), heater_thermal_power_w=0.0)
    assert room.indoor_temperature_c == T_INITIAL  # rejected calls did not change state


# --------------------------------------------------------------------- analytical
def test_analytical_reference_after_24_hours():
    hours = 24.0 * 3600.0
    heated = analytical_temperature_c(
        initial_temperature_c=T_INITIAL,
        outdoor_temperature_c=T_OUTDOOR,
        thermal_resistance_k_per_w=R,
        thermal_capacitance_j_per_k=C,
        heater_thermal_power_w=DELIVERED_POWER,
        internal_heat_gains_w=0.0,
        elapsed_seconds=hours,
    )
    unheated = analytical_temperature_c(
        initial_temperature_c=T_INITIAL,
        outdoor_temperature_c=T_OUTDOOR,
        thermal_resistance_k_per_w=R,
        thermal_capacitance_j_per_k=C,
        heater_thermal_power_w=0.0,
        internal_heat_gains_w=0.0,
        elapsed_seconds=hours,
    )
    # 24 - 6*exp(-86400/50000) and 5 + 13*exp(-86400/50000)
    assert heated == pytest.approx(24.0 - 6.0 * math.exp(-86400.0 / TAU), abs=1e-12)
    assert unheated == pytest.approx(5.0 + 13.0 * math.exp(-86400.0 / TAU), abs=1e-12)
    assert heated == pytest.approx(22.93, abs=0.01)
    assert unheated == pytest.approx(7.31, abs=0.01)


def test_analytical_solution_limits_and_monotonicity():
    common = dict(
        initial_temperature_c=T_INITIAL,
        outdoor_temperature_c=T_OUTDOOR,
        thermal_resistance_k_per_w=R,
        thermal_capacitance_j_per_k=C,
        heater_thermal_power_w=DELIVERED_POWER,
        internal_heat_gains_w=0.0,
    )
    assert analytical_temperature_c(**common, elapsed_seconds=0.0) == pytest.approx(T_INITIAL)
    assert analytical_temperature_c(**common, elapsed_seconds=TAU) == pytest.approx(
        24.0 + (T_INITIAL - 24.0) * math.exp(-1.0)
    )
    long_time = analytical_temperature_c(**common, elapsed_seconds=100.0 * TAU)
    assert long_time == pytest.approx(24.0, abs=1e-9)
    with pytest.raises(ValueError):
        analytical_temperature_c(**common, elapsed_seconds=-1.0)
    with pytest.raises(ValueError):
        analytical_temperature_c(**{**common, "heater_thermal_power_w": -5.0}, elapsed_seconds=1.0)


def test_room_analytical_helper_matches_function():
    room = make_room()
    assert room.analytical_temperature_c(
        elapsed_seconds=3600.0, outdoor_temperature_c=T_OUTDOOR, heater_thermal_power_w=DELIVERED_POWER
    ) == pytest.approx(
        analytical_temperature_c(
            initial_temperature_c=T_INITIAL,
            outdoor_temperature_c=T_OUTDOOR,
            thermal_resistance_k_per_w=R,
            thermal_capacitance_j_per_k=C,
            heater_thermal_power_w=DELIVERED_POWER,
            internal_heat_gains_w=0.0,
            elapsed_seconds=3600.0,
        )
    )


# ---------------------------------------------------------------- heating time
def test_heating_time_to_target_inverts_analytical_solution():
    target = 21.0
    time_needed = heating_time_to_target_s(
        current_temperature_c=17.5,
        target_temperature_c=target,
        outdoor_temperature_c=T_OUTDOOR,
        thermal_resistance_k_per_w=R,
        thermal_capacitance_j_per_k=C,
        heater_thermal_power_w=DELIVERED_POWER,
        internal_heat_gains_w=0.0,
    )
    assert time_needed is not None
    assert time_needed == pytest.approx(TAU * math.log((24.0 - 17.5) / (24.0 - target)), rel=1e-12)
    reached = analytical_temperature_c(
        initial_temperature_c=17.5,
        outdoor_temperature_c=T_OUTDOOR,
        thermal_resistance_k_per_w=R,
        thermal_capacitance_j_per_k=C,
        heater_thermal_power_w=DELIVERED_POWER,
        internal_heat_gains_w=0.0,
        elapsed_seconds=time_needed,
    )
    assert reached == pytest.approx(target, abs=1e-9)


def test_heating_time_handles_unreachable_and_already_warm_targets():
    # Equilibrium with 1000 W thermal power at 5 °C is 5 + 0.01*1000 = 15 °C < 21 °C.
    unreachable = heating_time_to_target_s(
        current_temperature_c=17.5,
        target_temperature_c=21.0,
        outdoor_temperature_c=5.0,
        thermal_resistance_k_per_w=R,
        thermal_capacitance_j_per_k=C,
        heater_thermal_power_w=1000.0,
    )
    assert unreachable is None
    # Current temperature already above target -> no heating time needed.
    already_warm = heating_time_to_target_s(
        current_temperature_c=21.5,
        target_temperature_c=21.0,
        outdoor_temperature_c=5.0,
        thermal_resistance_k_per_w=R,
        thermal_capacitance_j_per_k=C,
        heater_thermal_power_w=DELIVERED_POWER,
    )
    assert already_warm == 0.0
    # Equilibrium exactly equal to target is also unreachable in finite time.
    boundary = heating_time_to_target_s(
        current_temperature_c=17.0,
        target_temperature_c=21.0,
        outdoor_temperature_c=2.0,
        thermal_resistance_k_per_w=R,
        thermal_capacitance_j_per_k=C,
        heater_thermal_power_w=DELIVERED_POWER,
    )
    assert boundary is None


def test_internal_gains_help_reach_target_faster():
    without_gains = heating_time_to_target_s(
        current_temperature_c=17.0,
        target_temperature_c=21.0,
        outdoor_temperature_c=5.0,
        thermal_resistance_k_per_w=R,
        thermal_capacitance_j_per_k=C,
        heater_thermal_power_w=DELIVERED_POWER,
        internal_heat_gains_w=0.0,
    )
    with_gains = heating_time_to_target_s(
        current_temperature_c=17.0,
        target_temperature_c=21.0,
        outdoor_temperature_c=5.0,
        thermal_resistance_k_per_w=R,
        thermal_capacitance_j_per_k=C,
        heater_thermal_power_w=DELIVERED_POWER,
        internal_heat_gains_w=300.0,
    )
    assert without_gains is not None and with_gains is not None
    assert with_gains < without_gains
