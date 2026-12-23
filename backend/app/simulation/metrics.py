"""Energy, comfort and temperature metrics computed from logged time series.

Conventions
-----------
* Primary energy metric = **electrical input energy** of the heater:
  ``E_el = sum(P_el[k] * u[k] * dt[k])`` converted from J to kWh.
  Delivered thermal energy is reported as a secondary quantity.
* Comfort is evaluated on the **actual** (true) indoor temperature at each
  logged step, weighted by the step duration, and only during occupied steps.
* Each logged record represents the step ``[t_k, t_k + dt_k)`` with the
  temperature, occupancy and heater command sampled at ``t_k``.
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

JOULES_PER_KWH = 3_600_000.0
SECONDS_PER_HOUR = 3_600.0


def _time_weighted_mean_std(values: Sequence[float], weights: Sequence[float]) -> tuple[float, float]:
    total_weight = sum(weights)
    if total_weight <= 0.0:
        raise ValueError("Total duration must be positive to compute statistics.")
    mean = sum(value * weight for value, weight in zip(values, weights)) / total_weight
    variance = sum(weight * (value - mean) ** 2 for value, weight in zip(values, weights)) / total_weight
    return mean, math.sqrt(max(variance, 0.0))


def energy_saving_percent(baseline_energy_kwh: float, alternative_energy_kwh: float) -> float | None:
    """Relative electrical energy saving of ``alternative`` vs ``baseline`` (%).

    Returns ``None`` when the baseline consumes no energy (division by zero).
    Positive values mean the alternative uses less energy.
    """
    if baseline_energy_kwh <= 0.0:
        return None
    return (baseline_energy_kwh - alternative_energy_kwh) / baseline_energy_kwh * 100.0


def compute_metrics(
    series: Mapping[str, Sequence[Any]],
    *,
    final_indoor_temperature_c: float,
    comfort_lower_c: float,
    comfort_upper_c: float,
) -> dict[str, Any]:
    """Compute energy, comfort, heater-usage and temperature metrics."""
    if comfort_lower_c >= comfort_upper_c:
        raise ValueError("comfort_lower_c must be strictly lower than comfort_upper_c.")
    steps = len(series["time_seconds"])
    if steps == 0:
        raise ValueError("Cannot compute metrics for an empty time series.")

    dts = [float(value) for value in series["step_seconds"]]
    temperatures = [float(value) for value in series["indoor_temperature_c"]]
    occupied = [bool(value) for value in series["occupied"]]
    heater_on = [bool(value) for value in series["heater_on"]]
    thermal_power = [float(value) for value in series["heater_thermal_power_w"]]
    step_energy = [float(value) for value in series["step_energy_kwh"]]
    unreachable_flags = [value is False for value in series["target_reachable"]]

    total_duration_s = sum(dts)
    total_electrical_kwh = sum(step_energy)
    total_thermal_kwh = sum(power * dt for power, dt in zip(thermal_power, dts)) / JOULES_PER_KWH

    # ---- heater usage ---------------------------------------------------
    heater_on_seconds = sum(dt for on, dt in zip(heater_on, dts) if on)
    heater_on_hours = heater_on_seconds / SECONDS_PER_HOUR
    activation_count = sum(
        1 for index, on in enumerate(heater_on) if on and (index == 0 or not heater_on[index - 1])
    )

    # ---- whole-run temperature statistics --------------------------------
    mean_temperature, std_temperature = _time_weighted_mean_std(temperatures, dts)

    # ---- occupied-period comfort -----------------------------------------
    occupied_seconds = sum(dt for is_occupied, dt in zip(occupied, dts) if is_occupied)
    occupied_discomfort_seconds = 0.0
    occupied_in_band_seconds = 0.0
    degree_hours_below = 0.0
    degree_hours_above = 0.0
    max_deviation = 0.0
    for temperature, is_occupied, dt in zip(temperatures, occupied, dts):
        if not is_occupied:
            continue
        below = max(0.0, comfort_lower_c - temperature)
        above = max(0.0, temperature - comfort_upper_c)
        if below > 0.0 or above > 0.0:
            occupied_discomfort_seconds += dt
            degree_hours_below += below * dt / SECONDS_PER_HOUR
            degree_hours_above += above * dt / SECONDS_PER_HOUR
            max_deviation = max(max_deviation, below, above)
        else:
            occupied_in_band_seconds += dt

    if occupied_seconds > 0.0:
        occupied_comfort_percent: float | None = occupied_in_band_seconds / occupied_seconds * 100.0
    else:  # pragma: no cover - schedules always contain an occupied period
        occupied_comfort_percent = None

    return {
        "steps": steps,
        "simulated_duration_seconds": total_duration_s,
        "final_indoor_temperature_c": float(final_indoor_temperature_c),
        "average_indoor_temperature_c": mean_temperature,
        "min_indoor_temperature_c": min(temperatures),
        "max_indoor_temperature_c": max(temperatures),
        "indoor_temperature_std_c": std_temperature,
        "total_electrical_energy_kwh": total_electrical_kwh,
        "total_thermal_energy_delivered_kwh": total_thermal_kwh,
        "heater_on_seconds": heater_on_seconds,
        "heater_on_hours": heater_on_hours,
        "heater_duty_cycle_percent": heater_on_seconds / total_duration_s * 100.0,
        "heater_activation_count": activation_count,
        "heater_activations_per_hour": activation_count / (total_duration_s / SECONDS_PER_HOUR),
        "occupied_seconds": occupied_seconds,
        "occupied_hours": occupied_seconds / SECONDS_PER_HOUR,
        "occupied_comfort_percent": occupied_comfort_percent,
        "occupied_discomfort_seconds": occupied_discomfort_seconds,
        "occupied_discomfort_hours": occupied_discomfort_seconds / SECONDS_PER_HOUR,
        "occupied_degree_hours_below": degree_hours_below,
        "occupied_degree_hours_above": degree_hours_above,
        "max_occupied_comfort_deviation_c": max_deviation,
        "comfort_lower_c": comfort_lower_c,
        "comfort_upper_c": comfort_upper_c,
        "unreachable_target_steps": sum(1 for flag in unreachable_flags if flag),
    }


def compare_metrics(
    *,
    baseline: Mapping[str, Any],
    alternative: Mapping[str, Any],
    baseline_controller: str,
    alternative_controller: str,
    comfort_lower_c: float,
    comfort_upper_c: float,
) -> dict[str, Any]:
    """Build energy, comfort and secondary comparisons plus an honest summary.

    A reduction in energy is never presented as an overall improvement unless
    occupied comfort is actually at least as good.
    """
    base_energy = float(baseline["total_electrical_energy_kwh"])
    alt_energy = float(alternative["total_electrical_energy_kwh"])
    energy_difference = base_energy - alt_energy  # positive = alternative uses less
    saving = energy_saving_percent(base_energy, alt_energy)
    if saving is None:
        energy_outcome = "not_comparable"
    elif energy_difference > 1e-12:
        energy_outcome = "saving"
    elif energy_difference < -1e-12:
        energy_outcome = "increase"
    else:
        energy_outcome = "equal"

    energy_comparison = {
        "baseline_controller": baseline_controller,
        "alternative_controller": alternative_controller,
        "baseline_energy_kwh": base_energy,
        "alternative_energy_kwh": alt_energy,
        "energy_difference_kwh": energy_difference,
        "energy_saving_percent": saving,
        "baseline_thermal_energy_kwh": float(baseline["total_thermal_energy_delivered_kwh"]),
        "alternative_thermal_energy_kwh": float(alternative["total_thermal_energy_delivered_kwh"]),
        "outcome": energy_outcome,
    }

    base_comfort = baseline["occupied_comfort_percent"]
    alt_comfort = alternative["occupied_comfort_percent"]
    if base_comfort is None or alt_comfort is None:  # pragma: no cover - defensive
        comfort_difference_pp: float | None = None
        comfort_outcome = "not_comparable"
    else:
        comfort_difference_pp = float(alt_comfort) - float(base_comfort)
        if comfort_difference_pp > 0.05:
            comfort_outcome = "improved"
        elif comfort_difference_pp < -0.05:
            comfort_outcome = "degraded"
        else:
            comfort_outcome = "unchanged"

    comfort_comparison = {
        "comfort_lower_c": comfort_lower_c,
        "comfort_upper_c": comfort_upper_c,
        "baseline_occupied_comfort_percent": base_comfort,
        "alternative_occupied_comfort_percent": alt_comfort,
        "comfort_difference_percentage_points": comfort_difference_pp,
        "baseline_discomfort_seconds": float(baseline["occupied_discomfort_seconds"]),
        "alternative_discomfort_seconds": float(alternative["occupied_discomfort_seconds"]),
        "discomfort_difference_seconds": float(alternative["occupied_discomfort_seconds"])
        - float(baseline["occupied_discomfort_seconds"]),
        "baseline_degree_hours_below": float(baseline["occupied_degree_hours_below"]),
        "alternative_degree_hours_below": float(alternative["occupied_degree_hours_below"]),
        "degree_hours_below_difference": float(alternative["occupied_degree_hours_below"])
        - float(baseline["occupied_degree_hours_below"]),
        "baseline_degree_hours_above": float(baseline["occupied_degree_hours_above"]),
        "alternative_degree_hours_above": float(alternative["occupied_degree_hours_above"]),
        "degree_hours_above_difference": float(alternative["occupied_degree_hours_above"])
        - float(baseline["occupied_degree_hours_above"]),
        "baseline_max_comfort_deviation_c": float(baseline["max_occupied_comfort_deviation_c"]),
        "alternative_max_comfort_deviation_c": float(alternative["max_occupied_comfort_deviation_c"]),
        "outcome": comfort_outcome,
    }

    secondary_keys = (
        "average_indoor_temperature_c",
        "min_indoor_temperature_c",
        "max_indoor_temperature_c",
        "indoor_temperature_std_c",
        "final_indoor_temperature_c",
        "heater_on_hours",
        "heater_activation_count",
        "heater_duty_cycle_percent",
        "occupied_discomfort_hours",
        "occupied_degree_hours_below",
        "occupied_degree_hours_above",
    )
    other_comparisons: dict[str, dict[str, float]] = {}
    for key in secondary_keys:
        base_value = float(baseline[key])
        alt_value = float(alternative[key])
        other_comparisons[key] = {
            "baseline": base_value,
            "alternative": alt_value,
            "difference": alt_value - base_value,
        }

    # ---- honest, data-driven summary text --------------------------------
    if saving is None:
        energy_statement = (
            "No relative energy saving can be computed because the conventional "
            "thermostat consumed no electrical energy in this experiment."
        )
    elif energy_outcome == "saving":
        energy_statement = (
            f"The occupancy-aware controller used {energy_difference:.3f} kWh "
            f"({saving:.1f} %) less electrical energy than the conventional thermostat."
        )
    elif energy_outcome == "increase":
        energy_statement = (
            f"The occupancy-aware controller used {abs(energy_difference):.3f} kWh "
            f"({abs(saving):.1f} %) more electrical energy than the conventional thermostat."
        )
    else:
        energy_statement = "Both controllers used the same amount of electrical energy."

    lower_text = f"{comfort_lower_c:g}"
    upper_text = f"{comfort_upper_c:g}"
    if comfort_outcome == "improved":
        comfort_statement = (
            f"Occupied comfort improved by {comfort_difference_pp:.1f} percentage points: "
            f"{alt_comfort:.1f} % of occupied time was inside the {lower_text}-{upper_text} °C band "
            f"versus {base_comfort:.1f} % for the conventional thermostat."
        )
        verdict = f"energy_{'saved' if energy_outcome == 'saving' else 'not_saved'}_comfort_improved"
    elif comfort_outcome == "degraded":
        comfort_statement = (
            f"Occupied comfort degraded by {abs(comfort_difference_pp):.1f} percentage points: "
            f"{alt_comfort:.1f} % of occupied time was inside the {lower_text}-{upper_text} °C band "
            f"versus {base_comfort:.1f} % for the conventional thermostat. "
            "The energy difference therefore comes at a comfort cost."
        )
        verdict = f"energy_{'saved' if energy_outcome == 'saving' else 'not_saved'}_comfort_degraded"
    elif comfort_outcome == "unchanged":
        comfort_statement = (
            f"Occupied comfort was essentially unchanged ({alt_comfort:.1f} % vs {base_comfort:.1f} % "
            f"of occupied time inside the {lower_text}-{upper_text} °C band)."
        )
        verdict = f"energy_{'saved' if energy_outcome == 'saving' else 'not_saved'}_comfort_unchanged"
    else:  # pragma: no cover - defensive
        comfort_statement = "Occupied comfort could not be compared because no occupied time was simulated."
        verdict = "not_comparable"

    overall_statement = f"{energy_statement} {comfort_statement}"
    if comfort_outcome == "degraded" and energy_outcome == "saving":
        overall_statement += (
            " This is a trade-off: lower energy consumption is not an overall performance "
            "improvement because occupied comfort became worse."
        )

    return {
        "energy_comparison": energy_comparison,
        "comfort_comparison": comfort_comparison,
        "other_comparisons": other_comparisons,
        "summary": {
            "verdict": verdict,
            "energy_statement": energy_statement,
            "comfort_statement": comfort_statement,
            "overall_statement": overall_statement,
            "notes": [
                "Primary energy metric: electrical input energy of the heater (kWh).",
                f"Comfort is evaluated on the actual indoor temperature during occupied periods only "
                f"({lower_text}-{upper_text} °C band).",
                "The comparison is only valid because both controllers ran on identical plant, weather, "
                "occupancy, duration, time step and sensor settings.",
                "Lower energy consumption alone is not reported as an overall improvement.",
            ],
        },
    }
