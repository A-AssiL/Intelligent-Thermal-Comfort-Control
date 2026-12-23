"""Strategy 1 - conventional thermostat with hysteresis (baseline controller).

Fixed comfort setpoint and two thresholds:
    * T_measured < lower_threshold  -> heater ON
    * T_measured > upper_threshold  -> heater OFF
    * otherwise                     -> retain the previous heater state

The controller uses the same fixed target regardless of occupancy, which makes
it a clear baseline for comparison.
"""
from __future__ import annotations

from ..config import ThermostatConfig
from .base_controller import BaseController, ControlDecision, ControlInput, OperatingMode


class ConventionalThermostat(BaseController):
    """Two-threshold ON/OFF thermostat with state memory (hysteresis)."""

    controller_id = "thermostat"
    display_name = "Conventional thermostat with hysteresis"

    def __init__(self, config: ThermostatConfig, minimum_switch_interval_s: float = 300.0) -> None:
        super().__init__(minimum_switch_interval_s)
        self._config = config
        self._previous_heater_on = False

    @property
    def config(self) -> ThermostatConfig:
        return self._config

    @property
    def configuration(self) -> dict[str, float]:
        return self._config.model_dump()

    @property
    def target_temperature_c(self) -> float:
        return self._config.setpoint_c

    def _reset_state(self) -> None:
        self._previous_heater_on = False

    def decide(self, inputs: ControlInput) -> ControlDecision:
        measured = inputs.measured_temperature_c
        lower = self._config.lower_threshold_c
        upper = self._config.upper_threshold_c
        setpoint = self._config.setpoint_c

        if measured < lower:
            heater_on = True
            mode = OperatingMode.HEATING
            reason = (
                f"Measured {measured:.2f} °C is below the lower threshold {lower:.2f} °C: "
                "heating switched ON."
            )
        elif measured > upper:
            heater_on = False
            mode = OperatingMode.IDLE
            reason = (
                f"Measured {measured:.2f} °C is above the upper threshold {upper:.2f} °C: "
                "heating switched OFF."
            )
        else:
            heater_on = self._previous_heater_on
            mode = OperatingMode.MAINTAINING if heater_on else OperatingMode.IDLE
            state_text = "ON" if heater_on else "OFF"
            reason = (
                f"Measured {measured:.2f} °C is inside the hysteresis band "
                f"[{lower:.2f}, {upper:.2f}] °C: previous heater state ({state_text}) retained."
            )
        
        wanted_on = heater_on
        heater_on = self._limit_switching(wanted_on, inputs.time_seconds)
        if heater_on != wanted_on:
            mode = OperatingMode.MAINTAINING if heater_on else OperatingMode.IDLE
            reason = "Change delayed by the minimum switching interval."
        self._previous_heater_on = heater_on
        decision = ControlDecision(
            heater_on=heater_on,
            target_temperature_c=setpoint,
            mode=mode,
            reason=reason,
        )
        return self._record(decision)
