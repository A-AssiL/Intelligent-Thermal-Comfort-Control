"""Tests of the sensor, heater, outdoor profile and occupancy schedule."""
from __future__ import annotations

import math
import statistics

import pytest

from app.models.environment import OccupancySchedule, OutdoorTemperatureProfile, format_clock, parse_clock_minutes
from app.models.heater import HeaterStepEnergy, VirtualHeater
from app.models.sensor import TemperatureSensor


# ------------------------------------------------------------------------ sensor
def test_sensor_with_zero_noise_returns_actual_plus_bias():
    sensor = TemperatureSensor(noise_std_c=0.0, bias_c=0.0, seed=1)
    assert sensor.measure(20.0) == 20.0
    biased = TemperatureSensor(noise_std_c=0.0, bias_c=-1.25, seed=1)
    assert biased.measure(20.0) == pytest.approx(18.75)


def test_sensor_noise_is_reproducible_with_seed():
    first = TemperatureSensor(noise_std_c=0.4, bias_c=0.1, seed=123)
    second = TemperatureSensor(noise_std_c=0.4, bias_c=0.1, seed=123)
    different_seed = TemperatureSensor(noise_std_c=0.4, bias_c=0.1, seed=124)
    first_samples = [first.measure(20.0) for _ in range(20)]
    second_samples = [second.measure(20.0) for _ in range(20)]
    other_samples = [different_seed.measure(20.0) for _ in range(20)]
    assert first_samples == second_samples
    assert first_samples != other_samples


def test_sensor_uses_common_random_numbers_across_noise_levels():
    """The same seed and step consume the same standard-normal draw for any sigma."""
    unit = TemperatureSensor(noise_std_c=1.0, bias_c=0.0, seed=9)
    half = TemperatureSensor(noise_std_c=0.5, bias_c=0.0, seed=9)
    zero = TemperatureSensor(noise_std_c=0.0, bias_c=0.0, seed=9)
    for actual in (18.0, 19.5, 21.2, 17.9):
        z = unit.measure(actual) - actual
        assert half.measure(actual) - actual == pytest.approx(0.5 * z, abs=1e-12)
        assert zero.measure(actual) == actual


def test_sensor_noise_statistics_are_plausible():
    sensor = TemperatureSensor(noise_std_c=0.3, bias_c=0.0, seed=2024)
    samples = [sensor.measure(20.0) - 20.0 for _ in range(4000)]
    assert statistics.fmean(samples) == pytest.approx(0.0, abs=0.02)
    assert statistics.pstdev(samples) == pytest.approx(0.3, abs=0.02)


def test_sensor_rejects_invalid_configuration_and_inputs():
    with pytest.raises(ValueError):
        TemperatureSensor(noise_std_c=-0.1)
    with pytest.raises(ValueError):
        TemperatureSensor(bias_c=float("nan"))
    with pytest.raises(ValueError):
        TemperatureSensor(seed=1.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        TemperatureSensor().measure(float("nan"))


# ------------------------------------------------------------------------ heater
def test_heater_delivers_efficiency_times_power_when_on():
    heater = VirtualHeater(rated_power_w=2000.0, efficiency=0.95)
    assert heater.commanded_on is False
    assert heater.electrical_power_w == 0.0
    assert heater.delivered_thermal_power_w == 0.0
    heater.apply_command(True)
    assert heater.commanded_on is True
    assert heater.electrical_power_w == 2000.0
    assert heater.delivered_thermal_power_w == pytest.approx(1900.0)
    heater.apply_command(False)
    assert heater.electrical_power_w == 0.0
    assert heater.delivered_thermal_power_w == 0.0


def test_heater_enforces_power_limit():
    heater = VirtualHeater(rated_power_w=2000.0, efficiency=0.95, power_limit_w=1200.0)
    heater.apply_command(True)
    assert heater.max_electrical_power_w == 1200.0
    assert heater.max_thermal_power_w == pytest.approx(1140.0)
    assert heater.electrical_power_w == 1200.0
    assert heater.delivered_thermal_power_w == pytest.approx(1140.0)
    assert heater.electrical_power_w <= heater.power_limit_w


def test_heater_step_energy():
    heater = VirtualHeater(rated_power_w=2000.0, efficiency=0.95)
    heater.apply_command(True)
    energy = heater.energy_for_step(60.0)
    assert isinstance(energy, HeaterStepEnergy)
    assert energy.electrical_energy_j == pytest.approx(120_000.0)
    assert energy.thermal_energy_j == pytest.approx(114_000.0)
    assert energy.electrical_energy_kwh == pytest.approx(120_000.0 / 3_600_000.0)
    heater.apply_command(False)
    assert heater.energy_for_step(60.0).electrical_energy_j == 0.0


def test_heater_rejects_invalid_configuration_and_commands():
    with pytest.raises(ValueError):
        VirtualHeater(rated_power_w=-1.0, efficiency=0.95)
    with pytest.raises(ValueError):
        VirtualHeater(rated_power_w=2000.0, efficiency=0.0)
    with pytest.raises(ValueError):
        VirtualHeater(rated_power_w=2000.0, efficiency=1.2)
    with pytest.raises(ValueError):
        VirtualHeater(rated_power_w=2000.0, efficiency=0.95, power_limit_w=2100.0)
    with pytest.raises(ValueError):
        VirtualHeater(rated_power_w=2000.0, efficiency=0.95, power_limit_w=-5.0)
    heater = VirtualHeater(rated_power_w=2000.0, efficiency=0.95)
    with pytest.raises(ValueError):
        heater.apply_command(1)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        heater.energy_for_step(0.0)


# -------------------------------------------------------------- outdoor profile
def test_constant_outdoor_profile():
    profile = OutdoorTemperatureProfile(
        profile="constant",
        constant_temperature_c=5.0,
        mean_temperature_c=99.0,
        amplitude_c=10.0,
        peak_hour=15.0,
    )
    assert profile.mean_temperature_c == 5.0
    assert [profile.temperature_at_c(hours * 3600.0) for hours in (0, 6, 12, 18, 30)] == [5.0] * 5


def test_daily_sine_profile_is_deterministic_and_periodic():
    profile = OutdoorTemperatureProfile(
        profile="daily_sine",
        constant_temperature_c=0.0,
        mean_temperature_c=5.0,
        amplitude_c=3.0,
        peak_hour=15.0,
    )
    assert profile.mean_temperature_c == 5.0
    assert profile.temperature_at_c(15 * 3600.0) == pytest.approx(8.0)  # peak at 15:00
    assert profile.temperature_at_c(3 * 3600.0) == pytest.approx(2.0)  # minimum 12 h later
    assert profile.temperature_at_c(0.0) == pytest.approx(5.0 + 3.0 * math.cos(-2.0 * math.pi * 15.0 / 24.0))
    # 24 h periodic, including second day.
    assert profile.temperature_at_c(5 * 3600.0) == pytest.approx(profile.temperature_at_c(29 * 3600.0))
    assert profile.temperature_at_c(1234.0) == profile.temperature_at_c(1234.0)


def test_outdoor_profile_rejects_invalid_arguments():
    valid = dict(
        profile="daily_sine",
        constant_temperature_c=5.0,
        mean_temperature_c=5.0,
        amplitude_c=3.0,
        peak_hour=15.0,
    )
    with pytest.raises(ValueError):
        OutdoorTemperatureProfile(**{**valid, "profile": "ramp"})  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        OutdoorTemperatureProfile(**{**valid, "amplitude_c": -1.0})
    with pytest.raises(ValueError):
        OutdoorTemperatureProfile(**{**valid, "peak_hour": 25.0})
    with pytest.raises(ValueError):
        OutdoorTemperatureProfile(**{**valid, "mean_temperature_c": float("nan")})
    with pytest.raises(ValueError):
        OutdoorTemperatureProfile(**valid).temperature_at_c(-1.0)


# ---------------------------------------------------------------------- schedule
def test_clock_parsing_and_formatting():
    assert parse_clock_minutes("07:00") == 420
    assert parse_clock_minutes("23:59") == 1439
    assert format_clock(7 * 3600.0) == "07:00"
    assert format_clock(23.5 * 3600.0) == "23:30"
    assert format_clock(24.0 * 3600.0) == "00:00"
    for invalid in ("7:00", "24:00", "12:60", "noon", "", None):
        with pytest.raises(ValueError):
            parse_clock_minutes(invalid)  # type: ignore[arg-type]


def test_default_schedule_occupancy_boundaries():
    schedule = OccupancySchedule([("07:00", "09:00"), ("17:00", "23:00")])
    assert schedule.is_occupied(7 * 3600.0) is True  # start is inclusive
    assert schedule.is_occupied(8 * 3600.0 + 59 * 60.0) is True
    assert schedule.is_occupied(9 * 3600.0) is False  # end is exclusive
    assert schedule.is_occupied(16.999 * 3600.0) is False
    assert schedule.is_occupied(17 * 3600.0) is True
    assert schedule.is_occupied(22 * 3600.0 + 59 * 60.0) is True
    assert schedule.is_occupied(23 * 3600.0) is False
    assert schedule.is_occupied(0.0) is False
    # Second day repeats the same pattern.
    assert schedule.is_occupied(24 * 3600.0 + 7.5 * 3600.0) is True
    assert schedule.occupied_seconds_per_day() == 8 * 3600.0


def test_seconds_until_next_occupied():
    schedule = OccupancySchedule([("07:00", "09:00"), ("17:00", "23:00")])
    assert schedule.seconds_until_next_occupied(0.0) == 7 * 3600.0
    assert schedule.seconds_until_next_occupied(8 * 3600.0) == 0.0  # currently occupied
    assert schedule.seconds_until_next_occupied(9 * 3600.0) == 8 * 3600.0
    assert schedule.seconds_until_next_occupied(23 * 3600.0) == 8 * 3600.0
    assert schedule.seconds_until_next_occupied(23.5 * 3600.0) == 7.5 * 3600.0
    assert schedule.seconds_until_next_occupied(24 * 3600.0 + 16 * 3600.0) == 3600.0


def test_schedule_wrapping_past_midnight():
    schedule = OccupancySchedule([("23:00", "07:00")])
    assert schedule.is_occupied(23.5 * 3600.0) is True
    assert schedule.is_occupied(0.0) is True
    assert schedule.is_occupied(6.999 * 3600.0) is True
    assert schedule.is_occupied(7.0 * 3600.0) is False
    assert schedule.is_occupied(12 * 3600.0) is False
    assert schedule.seconds_until_next_occupied(12 * 3600.0) == pytest.approx(11 * 3600.0)
    assert schedule.seconds_until_next_occupied(7 * 3600.0) == pytest.approx(16 * 3600.0)
    assert schedule.occupied_seconds_per_day() == 8 * 3600.0


def test_schedule_merges_adjacent_periods():
    schedule = OccupancySchedule([("07:00", "09:00"), ("09:00", "12:00")])
    assert schedule.segments == ((7 * 3600, 12 * 3600),)
    assert schedule.seconds_until_next_occupied(9 * 3600.0) == 0.0  # still occupied, not a new return


def test_schedule_rejects_invalid_periods():
    with pytest.raises(ValueError):
        OccupancySchedule([])
    with pytest.raises(ValueError):
        OccupancySchedule([("07:00", "09:00"), ("08:30", "10:00")])  # overlap
    with pytest.raises(ValueError):
        OccupancySchedule([("23:00", "07:00"), ("06:00", "08:00")])  # overlap across midnight
    with pytest.raises(ValueError):
        OccupancySchedule([("07:00", "07:00")])  # zero length
    with pytest.raises(ValueError):
        OccupancySchedule([("7am", "09:00")])
    with pytest.raises(ValueError):
        OccupancySchedule([("07:00", "09:00")]).is_occupied(-1.0)
