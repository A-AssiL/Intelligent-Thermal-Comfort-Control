"""Tests of the conventional thermostat and the occupancy-aware controller."""
from __future__ import annotations

import math
from dataclasses import replace

import pytest

from app.config import OccupancyAwareConfig, ThermostatConfig
from app.controllers import (
    BaseController,
    ControlInput,
    ConventionalThermostat,
    OccupancyAwareController,
    OperatingMode,
    create_controller,
)

BASE_INPUT = ControlInput(
    time_seconds=0.0,
    measured_temperature_c=20.0,
    outdoor_temperature_c=5.0,
    occupied=False,
    seconds_until_next_occupied=3600.0,
    max_heater_thermal_power_w=1900.0,
    thermal_resistance_k_per_w=0.01,
    thermal_capacitance_j_per_k=5_000_000.0,
    internal_heat_gains_w=0.0,
)


def inp(**changes) -> ControlInput:
    return replace(BASE_INPUT, **changes)


def expected_heating_time(measured: float, *, target: float = 21.0, outdoor: float = 5.0, max_thermal: float = 1900.0) -> float | None:
    equilibrium = outdoor + 0.01 * max_thermal
    if measured >= target:
        return 0.0
    if equilibrium <= target:
        return None
    return 50_000.0 * math.log((equilibrium - measured) / (equilibrium - target))


@pytest.fixture
def thermostat(default_config) -> ConventionalThermostat:
    return ConventionalThermostat(default_config.controllers.thermostat, 0.0)


@pytest.fixture
def intelligent(default_config) -> OccupancyAwareController:
    return OccupancyAwareController(default_config.controllers.occupancy_aware, 0.0)


# ============================================================ shared interface
def test_both_controllers_implement_the_shared_interface(thermostat, intelligent):
    for controller in (thermostat, intelligent):
        assert isinstance(controller, BaseController)
        assert controller.name
        assert isinstance(controller.configuration, dict) and controller.configuration
        # Before the first decision.
        assert controller.heater_command is False
        assert controller.operating_mode is None
        assert controller.last_decision is None
        decision = controller.decide(inp(occupied=True, seconds_until_next_occupied=0.0, measured_temperature_c=19.0))
        assert controller.last_decision is decision
        assert controller.heater_command is decision.heater_on
        assert controller.operating_mode is decision.mode
        assert controller.target_temperature_c == decision.target_temperature_c


def test_create_controller_from_configuration(default_config):
    assert isinstance(create_controller("thermostat", default_config), ConventionalThermostat)
    assert isinstance(create_controller("occupancy_aware", default_config), OccupancyAwareController)
    with pytest.raises(ValueError):
        create_controller("pid", default_config)


def test_controller_configuration_is_exposed(thermostat, intelligent):
    assert thermostat.configuration == {
        "setpoint_c": 21.0,
        "lower_threshold_c": 20.0,
        "upper_threshold_c": 22.0,
    }
    assert intelligent.configuration["occupied_setpoint_c"] == 21.0
    assert intelligent.configuration["setback_setpoint_c"] == 17.0
    assert thermostat.target_temperature_c == 21.0


# ================================================================== thermostat
def test_thermostat_switches_on_below_lower_and_off_above_upper(thermostat):
    on = thermostat.decide(inp(measured_temperature_c=19.5))
    assert on.heater_on is True
    assert on.mode is OperatingMode.HEATING
    assert on.target_temperature_c == 21.0
    off = thermostat.decide(inp(measured_temperature_c=22.5))
    assert off.heater_on is False
    assert off.mode is OperatingMode.IDLE
    assert off.target_temperature_c == 21.0


def test_thermostat_hysteresis_sequence(thermostat):
    """ON below 20, retained across the band, OFF above 22, retained OFF back down."""
    sequence = [19.5, 20.5, 21.5, 22.5, 21.5, 20.5, 19.5]
    decisions = [thermostat.decide(inp(measured_temperature_c=temp)) for temp in sequence]
    assert [d.heater_on for d in decisions] == [True, True, True, False, False, False, True]
    assert [d.mode for d in decisions] == [
        OperatingMode.HEATING,
        OperatingMode.MAINTAINING,
        OperatingMode.MAINTAINING,
        OperatingMode.IDLE,
        OperatingMode.IDLE,
        OperatingMode.IDLE,
        OperatingMode.HEATING,
    ]


def test_thermostat_thresholds_are_inclusive_for_retention(thermostat):
    thermostat.decide(inp(measured_temperature_c=19.0))  # ON
    at_lower = thermostat.decide(inp(measured_temperature_c=20.0))  # exactly lower: retain ON
    assert at_lower.heater_on is True
    at_upper = thermostat.decide(inp(measured_temperature_c=22.0))  # exactly upper: retain ON
    assert at_upper.heater_on is True
    above_upper = thermostat.decide(inp(measured_temperature_c=22.0001))
    assert above_upper.heater_on is False
    at_upper_off = thermostat.decide(inp(measured_temperature_c=22.0))  # exactly upper: retain OFF
    assert at_upper_off.heater_on is False
    at_lower_off = thermostat.decide(inp(measured_temperature_c=20.0))  # exactly lower: retain OFF
    assert at_lower_off.heater_on is False
    below_lower = thermostat.decide(inp(measured_temperature_c=19.9999))
    assert below_lower.heater_on is True


def test_thermostat_samples_inside_band_do_not_cause_chattering(thermostat):
    """Once ON, temperatures anywhere in [20, 22] keep the heater ON (memory)."""
    thermostat.decide(inp(measured_temperature_c=19.0))
    for sample in (20.01, 20.5, 21.0, 21.5, 21.99):
        decision = thermostat.decide(inp(measured_temperature_c=sample))
        assert decision.heater_on is True
        assert decision.mode is OperatingMode.MAINTAINING


def test_thermostat_ignores_occupancy_and_keeps_fixed_target(thermostat):
    occupied = thermostat.decide(inp(measured_temperature_c=19.0, occupied=True, seconds_until_next_occupied=0.0))
    unoccupied = thermostat.decide(inp(measured_temperature_c=19.0, occupied=False, seconds_until_next_occupied=7200.0))
    assert occupied.heater_on is unoccupied.heater_on is True
    assert occupied.target_temperature_c == unoccupied.target_temperature_c == 21.0
    assert occupied.mode is unoccupied.mode is OperatingMode.HEATING


def test_thermostat_reset_clears_memory(thermostat):
    thermostat.decide(inp(measured_temperature_c=19.0))  # ON
    thermostat.reset()
    assert thermostat.last_decision is None
    assert thermostat.heater_command is False
    decision = thermostat.decide(inp(measured_temperature_c=21.0))  # in band, memory cleared -> OFF
    assert decision.heater_on is False


def test_thermostat_configuration_validation():
    with pytest.raises(ValueError):
        ThermostatConfig(setpoint_c=21.0, lower_threshold_c=22.0, upper_threshold_c=20.0)
    with pytest.raises(ValueError):
        ThermostatConfig(setpoint_c=23.0, lower_threshold_c=20.0, upper_threshold_c=22.0)
    with pytest.raises(ValueError):
        ThermostatConfig(setpoint_c=21.0, lower_threshold_c=21.0, upper_threshold_c=22.0)


# =========================================================== occupancy-aware
def test_occupied_hysteresis_and_modes(intelligent):
    assert intelligent.config.preheat_lead_time_minutes == 360.0
    first = intelligent.decide(inp(measured_temperature_c=19.9, occupied=True, seconds_until_next_occupied=0.0))
    assert first.heater_on is True
    assert first.mode is OperatingMode.HEATING
    assert first.target_temperature_c == 21.0
    holding = intelligent.decide(inp(measured_temperature_c=21.0, occupied=True, seconds_until_next_occupied=0.0))
    assert holding.heater_on is True and holding.mode is OperatingMode.MAINTAINING
    at_upper = intelligent.decide(inp(measured_temperature_c=22.0, occupied=True, seconds_until_next_occupied=0.0))
    assert at_upper.heater_on is True  # upper threshold is not exceeded
    releasing = intelligent.decide(inp(measured_temperature_c=22.1, occupied=True, seconds_until_next_occupied=0.0))
    assert releasing.heater_on is False and releasing.mode is OperatingMode.IDLE
    idle = intelligent.decide(inp(measured_temperature_c=21.0, occupied=True, seconds_until_next_occupied=0.0))
    assert idle.heater_on is False and idle.mode is OperatingMode.IDLE
    restart = intelligent.decide(inp(measured_temperature_c=19.9, occupied=True, seconds_until_next_occupied=0.0))
    assert restart.heater_on is True and restart.mode is OperatingMode.HEATING


def test_unoccupied_setback_hysteresis(intelligent):
    far_from_occupancy = dict(occupied=False, seconds_until_next_occupied=8 * 3600.0)  # outside 6 h window
    warm = intelligent.decide(inp(measured_temperature_c=17.6, **far_from_occupancy))
    assert warm.heater_on is False
    assert warm.mode is OperatingMode.SETBACK
    assert warm.target_temperature_c == 17.0
    inside = intelligent.decide(inp(measured_temperature_c=17.0, **far_from_occupancy))
    assert inside.heater_on is False  # memory OFF inside band
    cold = intelligent.decide(inp(measured_temperature_c=16.4, **far_from_occupancy))
    assert cold.heater_on is True and cold.mode is OperatingMode.SETBACK
    assert cold.target_temperature_c == 17.0
    inside_on = intelligent.decide(inp(measured_temperature_c=17.0, **far_from_occupancy))
    assert inside_on.heater_on is True  # memory ON inside band
    recovered = intelligent.decide(inp(measured_temperature_c=17.6, **far_from_occupancy))
    assert recovered.heater_on is False and recovered.mode is OperatingMode.SETBACK


def test_preheating_starts_inside_window_when_estimated_time_requires_it(intelligent):
    measured = 17.5
    remaining = 3600.0
    decision = intelligent.decide(
        inp(measured_temperature_c=measured, occupied=False, seconds_until_next_occupied=remaining)
    )
    estimate = expected_heating_time(measured)
    assert estimate is not None and estimate > 10 * 3600.0  # ~10.7 h to reach 21 °C
    assert decision.mode is OperatingMode.PREHEATING
    assert decision.heater_on is True  # 17.5 °C is below the occupied lower threshold 20 °C
    assert decision.target_temperature_c == 21.0
    assert decision.preheat_target_reachable is True
    assert decision.estimated_heating_time_s == pytest.approx(estimate, rel=1e-12)
    assert intelligent.preheating_active is True


def test_no_preheat_outside_lead_time_window(intelligent):
    decision = intelligent.decide(
        inp(measured_temperature_c=18.0, occupied=False, seconds_until_next_occupied=7 * 3600.0)
    )
    assert decision.mode is OperatingMode.SETBACK
    assert decision.target_temperature_c == 17.0
    assert decision.heater_on is False
    assert decision.preheat_target_reachable is True
    assert intelligent.preheating_active is False


def test_preheat_waits_until_heating_is_actually_needed(intelligent):
    measured = 20.9
    estimate = expected_heating_time(measured)
    assert estimate == pytest.approx(50_000.0 * math.log((24.0 - 20.9) / 3.0))
    # 60 min remain: the room would reach 21 °C by itself long before occupancy -> no preheat.
    early = intelligent.decide(
        inp(measured_temperature_c=measured, occupied=False, seconds_until_next_occupied=3600.0)
    )
    assert early.mode is OperatingMode.SETBACK
    assert early.estimated_heating_time_s == pytest.approx(estimate)
    assert intelligent.preheating_active is False
    # 20 min remain (inside the 6 h window): full heating is now required -> preheat starts.
    late = intelligent.decide(
        inp(measured_temperature_c=measured, occupied=False, seconds_until_next_occupied=1200.0)
    )
    assert late.mode is OperatingMode.PREHEATING
    assert late.target_temperature_c == 21.0
    assert late.preheat_target_reachable is True
    assert intelligent.preheating_active is True
    # 20.9 °C lies inside the occupied band and the previous state was OFF -> heater stays OFF.
    assert late.heater_on is False


def test_preheat_latches_until_occupancy_starts(intelligent):
    intelligent.decide(inp(measured_temperature_c=17.5, occupied=False, seconds_until_next_occupied=3600.0))
    assert intelligent.preheating_active is True
    latched = intelligent.decide(
        inp(measured_temperature_c=21.0, occupied=False, seconds_until_next_occupied=3000.0)
    )
    assert latched.mode is OperatingMode.PREHEATING
    assert latched.target_temperature_c == 21.0
    assert latched.estimated_heating_time_s == 0.0
    assert intelligent.preheating_active is True
    occupied = intelligent.decide(inp(measured_temperature_c=21.0, occupied=True, seconds_until_next_occupied=0.0))
    assert intelligent.preheating_active is False
    # The heater was ON before occupancy began and 21 °C is inside the band -> hysteresis keeps it ON.
    assert occupied.mode is OperatingMode.MAINTAINING
    assert occupied.heater_on is True
    assert occupied.target_temperature_c == 21.0
    assert intelligent.decide(
        inp(measured_temperature_c=22.1, occupied=True, seconds_until_next_occupied=0.0)
    ).heater_on is False
    setback = intelligent.decide(
        inp(measured_temperature_c=21.0, occupied=False, seconds_until_next_occupied=7 * 3600.0)
    )
    assert setback.mode is OperatingMode.SETBACK
    assert setback.heater_on is False


def test_unreachable_preheat_target_is_flagged_and_preheat_starts(intelligent):
    # 1000 W thermal power at 5 °C gives an equilibrium of 15 °C < 21 °C target.
    decision = intelligent.decide(
        inp(
            measured_temperature_c=18.0,
            occupied=False,
            seconds_until_next_occupied=3600.0,
            max_heater_thermal_power_w=1000.0,
        )
    )
    assert decision.preheat_target_reachable is False
    assert decision.estimated_heating_time_s is None
    assert decision.mode is OperatingMode.PREHEATING
    assert decision.heater_on is True
    assert decision.target_temperature_c == 21.0


def test_preheat_estimate_uses_the_maximum_heater_power_from_the_inputs():
    config = OccupancyAwareConfig(
        occupied_setpoint_c=21.0,
        setback_setpoint_c=17.0,
        occupied_hysteresis_band_c=1.0,
        unoccupied_hysteresis_band_c=0.5,
        preheat_lead_time_minutes=360.0,
    )
    strong_power = OccupancyAwareController(config).decide(
        inp(measured_temperature_c=17.5, occupied=False, seconds_until_next_occupied=120.0, max_heater_thermal_power_w=1900.0)
    )
    weak_power = OccupancyAwareController(config).decide(
        inp(measured_temperature_c=17.5, occupied=False, seconds_until_next_occupied=120.0, max_heater_thermal_power_w=1000.0)
    )
    assert strong_power.estimated_heating_time_s == pytest.approx(expected_heating_time(17.5, max_thermal=1900.0))
    assert weak_power.estimated_heating_time_s is None
    assert weak_power.preheat_target_reachable is False


def test_no_future_occupancy_means_no_preheating(intelligent):
    decision = intelligent.decide(
        inp(measured_temperature_c=17.0, occupied=False, seconds_until_next_occupied=None)
    )
    assert decision.mode is OperatingMode.SETBACK
    assert decision.preheat_target_reachable is None
    assert decision.estimated_heating_time_s is None
    assert intelligent.preheating_active is False


def test_occupancy_aware_reset_clears_latch(intelligent):
    intelligent.decide(inp(measured_temperature_c=17.5, occupied=False, seconds_until_next_occupied=60.0))
    assert intelligent.preheating_active is True
    intelligent.reset()
    assert intelligent.preheating_active is False
    assert intelligent.last_decision is None
    decision = intelligent.decide(inp(measured_temperature_c=21.0, occupied=False, seconds_until_next_occupied=3600.0))
    assert decision.mode is OperatingMode.SETBACK


def test_occupancy_aware_configuration_validation():
    with pytest.raises(ValueError):
        OccupancyAwareConfig(
            occupied_setpoint_c=18.0,
            setback_setpoint_c=19.0,
            occupied_hysteresis_band_c=1.0,
            unoccupied_hysteresis_band_c=0.5,
            preheat_lead_time_minutes=60.0,
        )
    with pytest.raises(ValueError):
        OccupancyAwareConfig(
            occupied_setpoint_c=21.0,
            setback_setpoint_c=17.0,
            occupied_hysteresis_band_c=0.0,
            unoccupied_hysteresis_band_c=0.5,
            preheat_lead_time_minutes=60.0,
        )




def test_thermostat_minimum_switching_interval(thermostat):
    thermostat = ConventionalThermostat(
        thermostat.config,
        minimum_switch_interval_s=300.0,
    )

    def step(time_s, temp_c):
        return thermostat.decide(
            inp(time_seconds=time_s, measured_temperature_c=temp_c)
        ).heater_on

    assert step(0, 19.5) is True     # switches ON
    assert step(60, 22.5) is True    # too soon to switch OFF
    assert step(299, 22.5) is True   # still too soon
    assert step(300, 22.5) is False  # 5 minutes passed


def test_occupancy_aware_minimum_switching_interval(intelligent):
    intelligent = OccupancyAwareController(
        intelligent.config,
        minimum_switch_interval_s=300.0,
    )

    def step(time_s, temp_c):
        return intelligent.decide(
            inp(
                time_seconds=time_s,
                measured_temperature_c=temp_c,
                occupied=True,
                seconds_until_next_occupied=0.0,
            )
        ).heater_on

    assert step(0, 19.5) is True
    assert step(60, 22.5) is True
    assert step(299, 22.5) is True
    assert step(300, 22.5) is False


def test_minimum_switching_interval_is_validated_and_shared(default_config):
    assert default_config.controllers.minimum_switch_interval_s == 300.0
    thermostat = create_controller("thermostat", default_config)
    intelligent = create_controller("occupancy_aware", default_config)
    assert thermostat._minimum_switch_interval_s == 300.0
    assert intelligent._minimum_switch_interval_s == 300.0

    from app.config import ControllersConfig

    with pytest.raises(ValueError):
        ControllersConfig(
            minimum_switch_interval_s=-1.0,
            thermostat=default_config.controllers.thermostat,
            occupancy_aware=default_config.controllers.occupancy_aware,
        )