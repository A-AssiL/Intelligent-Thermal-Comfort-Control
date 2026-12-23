"""Strategy 2 - occupancy-aware intelligent controller (transparent rules).

Behaviour
---------
1. Occupied: hysteresis control around ``occupied_setpoint_c`` with half-band
   ``occupied_hysteresis_band_c``.
2. Unoccupied: hysteresis control around ``setback_setpoint_c`` with half-band
   ``unoccupied_hysteresis_band_c`` (``setback`` mode).
3. Preheating: while unoccupied and inside the preheat window
   (``seconds_until_next_occupied <= preheat_lead_time_minutes * 60``) the
   controller estimates with the analytical thermal model how long full-power
   heating would need to raise the measured temperature to the occupied
   setpoint (current outdoor temperature held constant). As soon as that
   estimated time is at least the time remaining until occupancy - or the
   target is unreachable under maximum heating - the controller latches into
   ``preheating`` mode and applies the occupied hysteresis until the occupied
   period starts.

The controller never writes the room temperature; it only issues an ON/OFF
command to the heater.
"""
from __future__ import annotations

from ..config import OccupancyAwareConfig
from ..models.thermal_room import heating_time_to_target_s
from .base_controller import BaseController, ControlDecision, ControlInput, OperatingMode


class OccupancyAwareController(BaseController):
    """Rule-based controller using occupancy, setback and thermal preheating."""

    controller_id = "occupancy_aware"
    display_name = "Occupancy-aware intelligent controller"

    def __init__(
        self,
        config: OccupancyAwareConfig,
        minimum_switch_interval_s: float = 300.0,
    ) -> None:
        super().__init__(minimum_switch_interval_s)
        self._config = config
        self._previous_heater_on = False
        self._preheating_active = False

    @property
    def config(self) -> OccupancyAwareConfig:
        return self._config

    @property
    def configuration(self) -> dict[str, float]:
        return self._config.model_dump()

    @property
    def target_temperature_c(self) -> float:
        if self._decision is not None:
            return self._decision.target_temperature_c
        return self._config.occupied_setpoint_c

    @property
    def preheating_active(self) -> bool:
        """True while the latched preheating phase is active."""
        return self._preheating_active

    def _reset_state(self) -> None:
        self._previous_heater_on = False
        self._preheating_active = False

    # ------------------------------------------------------------- helpers
    def _hysteresis(self, measured: float, lower: float, upper: float) -> tuple[bool, str]:
        if measured < lower:
            return True, f"below lower threshold {lower:.2f} °C"
        if measured > upper:
            return False, f"above upper threshold {upper:.2f} °C"
        state_text = "ON" if self._previous_heater_on else "OFF"
        return self._previous_heater_on, f"inside hysteresis band [{lower:.2f}, {upper:.2f}] °C, previous state ({state_text}) retained"

    # -------------------------------------------------------------- decide
    def decide(self, inputs: ControlInput) -> ControlDecision:
        cfg = self._config
        measured = inputs.measured_temperature_c

        occupied_lower = cfg.occupied_setpoint_c - cfg.occupied_hysteresis_band_c
        occupied_upper = cfg.occupied_setpoint_c + cfg.occupied_hysteresis_band_c
        setback_lower = cfg.setback_setpoint_c - cfg.unoccupied_hysteresis_band_c
        setback_upper = cfg.setback_setpoint_c + cfg.unoccupied_hysteresis_band_c

        # ---- preheating estimation (only meaningful while unoccupied) ----
        estimated_time_s: float | None = None
        target_reachable: bool | None = None
        remaining = inputs.seconds_until_next_occupied
        if not inputs.occupied and remaining is not None and remaining > 0.0:
            estimated_time_s = heating_time_to_target_s(
                current_temperature_c=measured,
                target_temperature_c=cfg.occupied_setpoint_c,
                outdoor_temperature_c=inputs.outdoor_temperature_c,
                thermal_resistance_k_per_w=inputs.thermal_resistance_k_per_w,
                thermal_capacitance_j_per_k=inputs.thermal_capacitance_j_per_k,
                heater_thermal_power_w=inputs.max_heater_thermal_power_w,
                internal_heat_gains_w=inputs.internal_heat_gains_w,
            )
            target_reachable = estimated_time_s is not None
            lead_time_s = cfg.preheat_lead_time_minutes * 60.0
            if not self._preheating_active and remaining <= lead_time_s:
                # Start when full heating is required now, or when the target
                # cannot be reached at all under maximum heating.
                if estimated_time_s is None or estimated_time_s >= remaining:
                    self._preheating_active = True

        if inputs.occupied:
            # Occupancy has started: the preheat phase hands over to normal
            # occupied control with the retained heater state.
            self._preheating_active = False

        # ---- control law ------------------------------------------------
        if inputs.occupied or self._preheating_active:
            in_preheat_phase = self._preheating_active and not inputs.occupied
            heater_on, why = self._hysteresis(measured, occupied_lower, occupied_upper)
            setpoint = cfg.occupied_setpoint_c
            if in_preheat_phase:
                mode = OperatingMode.PREHEATING
                prefix = (
                    f"Preheating toward {setpoint:.2f} °C before occupancy "
                    f"(return in {remaining / 60.0:.0f} min): "
                    if remaining is not None
                    else f"Preheating toward {setpoint:.2f} °C: "
                )
            else:
                mode = (
                    OperatingMode.HEATING
                    if (heater_on and measured < occupied_lower)
                    else (OperatingMode.MAINTAINING if heater_on else OperatingMode.IDLE)
                )
                prefix = f"Occupied comfort target {setpoint:.2f} °C: "
            reason = prefix + why + "."
        else:
            heater_on, why = self._hysteresis(measured, setback_lower, setback_upper)
            setpoint = cfg.setback_setpoint_c
            mode = OperatingMode.SETBACK
            reason = f"Unoccupied setback target {setpoint:.2f} °C: " + why + "."


        wanted_on = heater_on
        heater_on = self._limit_switching(wanted_on, inputs.time_seconds)
        if heater_on != wanted_on:
            if mode not in (OperatingMode.SETBACK, OperatingMode.PREHEATING):
                mode = OperatingMode.MAINTAINING if heater_on else OperatingMode.IDLE
            reason = "Change delayed by the minimum switching interval."
        self._previous_heater_on = heater_on
        decision = ControlDecision(
            heater_on=heater_on,
            target_temperature_c=setpoint,
            mode=mode,
            reason=reason,
            preheat_target_reachable=target_reachable,
            estimated_heating_time_s=estimated_time_s,
        )
        return self._record(decision)
