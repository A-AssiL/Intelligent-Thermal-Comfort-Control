"""Single-zone lumped-capacitance thermal model (physical plant only).

Governing ODE (SI units: K, W, J, s)::

    C * dT_i/dt = (T_o - T_i) / R + Q_h + Q_int

where ``Q_h`` is the thermal power delivered by the heater (already multiplied
by the heating efficiency) and ``Q_int`` is a constant internal heat gain.

Forward Euler update::

    T_i[k+1] = T_i[k] + dt / C * [(T_o[k] - T_i[k]) / R + Q_h[k] + Q_int]

The room contains no controller logic: its temperature only changes through
``ThermalRoom.step`` (numerical integration) or the analytical reference
functions below.
"""
from __future__ import annotations

import math


def _require_finite(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{name} must be a finite number.")
    return float(value)


def validate_thermal_parameters(
    thermal_resistance_k_per_w: float,
    thermal_capacitance_j_per_k: float,
    internal_heat_gains_w: float = 0.0,
) -> tuple[float, float, float]:
    """Validate room parameters and return them as floats."""
    resistance = _require_finite("thermal_resistance_k_per_w", thermal_resistance_k_per_w)
    capacitance = _require_finite("thermal_capacitance_j_per_k", thermal_capacitance_j_per_k)
    gains = _require_finite("internal_heat_gains_w", internal_heat_gains_w)
    if resistance <= 0.0:
        raise ValueError("Thermal resistance R must be strictly positive (K/W).")
    if capacitance <= 0.0:
        raise ValueError("Thermal capacitance C must be strictly positive (J/K).")
    if gains < 0.0:
        raise ValueError("Internal heat gains Q_int must be non-negative (W).")
    return resistance, capacitance, gains


def equilibrium_temperature_c(
    outdoor_temperature_c: float,
    thermal_resistance_k_per_w: float,
    heater_thermal_power_w: float,
    internal_heat_gains_w: float = 0.0,
) -> float:
    """Steady-state indoor temperature for constant inputs: ``T_o + R*(Q_h + Q_int)``."""
    outdoor = _require_finite("outdoor_temperature_c", outdoor_temperature_c)
    resistance = _require_finite("thermal_resistance_k_per_w", thermal_resistance_k_per_w)
    heater_power = _require_finite("heater_thermal_power_w", heater_thermal_power_w)
    gains = _require_finite("internal_heat_gains_w", internal_heat_gains_w)
    if resistance <= 0.0:
        raise ValueError("Thermal resistance R must be strictly positive (K/W).")
    if heater_power < 0.0:
        raise ValueError("heater_thermal_power_w must be non-negative (W).")
    if gains < 0.0:
        raise ValueError("internal_heat_gains_w must be non-negative (W).")
    return outdoor + resistance * (heater_power + gains)


def analytical_temperature_c(
    *,
    initial_temperature_c: float,
    outdoor_temperature_c: float,
    thermal_resistance_k_per_w: float,
    thermal_capacitance_j_per_k: float,
    heater_thermal_power_w: float,
    internal_heat_gains_w: float = 0.0,
    elapsed_seconds: float,
) -> float:
    """Exact solution for constant inputs and a fixed heater state.

    ``tau = R*C``, ``T_eq = T_o + R*(Q_h + Q_int)`` and
    ``T(t) = T_eq + (T(0) - T_eq) * exp(-t / tau)``.
    """
    resistance, capacitance, gains = validate_thermal_parameters(
        thermal_resistance_k_per_w, thermal_capacitance_j_per_k, internal_heat_gains_w
    )
    initial = _require_finite("initial_temperature_c", initial_temperature_c)
    elapsed = _require_finite("elapsed_seconds", elapsed_seconds)
    if elapsed < 0.0:
        raise ValueError("elapsed_seconds must be non-negative.")
    heater_power = _require_finite("heater_thermal_power_w", heater_thermal_power_w)
    if heater_power < 0.0:
        raise ValueError("heater_thermal_power_w must be non-negative (W).")
    tau = resistance * capacitance
    equilibrium = equilibrium_temperature_c(
        outdoor_temperature_c, resistance, heater_power, gains
    )
    return equilibrium + (initial - equilibrium) * math.exp(-elapsed / tau)


def heating_time_to_target_s(
    *,
    current_temperature_c: float,
    target_temperature_c: float,
    outdoor_temperature_c: float,
    thermal_resistance_k_per_w: float,
    thermal_capacitance_j_per_k: float,
    heater_thermal_power_w: float,
    internal_heat_gains_w: float = 0.0,
) -> float | None:
    """Time needed to reach ``target`` under constant full heating.

    Uses the analytical model with the *current* outdoor temperature held
    constant. Returns ``0.0`` when the current temperature is already at or
    above the target, and ``None`` when the target is unreachable because the
    maximum-heating equilibrium temperature is not above the target.
    """
    current = _require_finite("current_temperature_c", current_temperature_c)
    target = _require_finite("target_temperature_c", target_temperature_c)
    resistance = _require_finite("thermal_resistance_k_per_w", thermal_resistance_k_per_w)
    capacitance = _require_finite("thermal_capacitance_j_per_k", thermal_capacitance_j_per_k)
    if resistance <= 0.0 or capacitance <= 0.0:
        raise ValueError("R and C must be strictly positive to estimate heating time.")
    heater_power = _require_finite("heater_thermal_power_w", heater_thermal_power_w)
    if heater_power < 0.0:
        raise ValueError("heater_thermal_power_w must be non-negative (W).")
    equilibrium = equilibrium_temperature_c(
        outdoor_temperature_c, resistance, heater_power, internal_heat_gains_w
    )
    if current >= target:
        return 0.0
    if equilibrium <= target:
        return None
    tau = resistance * capacitance
    return tau * math.log((equilibrium - current) / (equilibrium - target))


class ThermalRoom:
    """Lumped thermal capacitance room exchanging heat with the outdoors."""

    def __init__(
        self,
        *,
        thermal_resistance_k_per_w: float,
        thermal_capacitance_j_per_k: float,
        initial_indoor_temperature_c: float,
        internal_heat_gains_w: float = 0.0,
    ) -> None:
        resistance, capacitance, gains = validate_thermal_parameters(
            thermal_resistance_k_per_w, thermal_capacitance_j_per_k, internal_heat_gains_w
        )
        initial = _require_finite("initial_indoor_temperature_c", initial_indoor_temperature_c)
        self._resistance = resistance
        self._capacitance = capacitance
        self._internal_gains = gains
        self._indoor_temperature_c = initial

    # ------------------------------------------------------------------ state
    @property
    def indoor_temperature_c(self) -> float:
        """Actual (true) indoor temperature (°C)."""
        return self._indoor_temperature_c

    @property
    def thermal_resistance_k_per_w(self) -> float:
        return self._resistance

    @property
    def thermal_capacitance_j_per_k(self) -> float:
        return self._capacitance

    @property
    def internal_heat_gains_w(self) -> float:
        return self._internal_gains

    @property
    def time_constant_s(self) -> float:
        """Thermal time constant ``tau = R*C`` (s)."""
        return self._resistance * self._capacitance

    # ------------------------------------------------------------- physics
    def heat_transfer_to_outdoor_w(self, outdoor_temperature_c: float) -> float:
        """Heat flow from the room to the outdoors: ``(T_o - T_i) / R``.

        Negative when the room is warmer than the outdoors (heat loss),
        positive when the outdoors is warmer (heat gain).
        """
        outdoor = _require_finite("outdoor_temperature_c", outdoor_temperature_c)
        return (outdoor - self._indoor_temperature_c) / self._resistance

    def net_thermal_power_w(
        self, outdoor_temperature_c: float, heater_thermal_power_w: float
    ) -> float:
        """Net thermal power entering the room air node (W)."""
        heater_power = _require_finite("heater_thermal_power_w", heater_thermal_power_w)
        if heater_power < 0.0:
            raise ValueError("heater_thermal_power_w must be non-negative (W).")
        return (
            self.heat_transfer_to_outdoor_w(outdoor_temperature_c)
            + heater_power
            + self._internal_gains
        )

    def temperature_derivative_k_per_s(
        self, outdoor_temperature_c: float, heater_thermal_power_w: float
    ) -> float:
        """Right-hand side of the ODE, ``dT_i/dt`` (K/s)."""
        return self.net_thermal_power_w(outdoor_temperature_c, heater_thermal_power_w) / self._capacitance

    def equilibrium_temperature_c(
        self, outdoor_temperature_c: float, heater_thermal_power_w: float = 0.0
    ) -> float:
        """Steady-state temperature for constant outdoor temperature and heater power."""
        return equilibrium_temperature_c(
            outdoor_temperature_c, self._resistance, heater_thermal_power_w, self._internal_gains
        )

    def step(
        self,
        *,
        time_step_seconds: float,
        outdoor_temperature_c: float,
        heater_thermal_power_w: float,
    ) -> float:
        """Advance the room by one Forward Euler step and return the new temperature.

        The temperature is held constant at its start-of-step value while
        evaluating the right-hand side (explicit Euler). The controller never
        writes the temperature directly; this method is the only state update.
        """
        step_seconds = _require_finite("time_step_seconds", time_step_seconds)
        if step_seconds <= 0.0:
            raise ValueError("time_step_seconds must be strictly positive.")
        derivative = self.temperature_derivative_k_per_s(outdoor_temperature_c, heater_thermal_power_w)
        self._indoor_temperature_c = self._indoor_temperature_c + step_seconds * derivative
        return self._indoor_temperature_c

    def analytical_temperature_c(
        self,
        *,
        elapsed_seconds: float,
        outdoor_temperature_c: float,
        heater_thermal_power_w: float,
        initial_temperature_c: float | None = None,
    ) -> float:
        """Analytical reference temperature for constant inputs (not used for stepping)."""
        start = self._indoor_temperature_c if initial_temperature_c is None else initial_temperature_c
        return analytical_temperature_c(
            initial_temperature_c=start,
            outdoor_temperature_c=outdoor_temperature_c,
            thermal_resistance_k_per_w=self._resistance,
            thermal_capacitance_j_per_k=self._capacitance,
            heater_thermal_power_w=heater_thermal_power_w,
            internal_heat_gains_w=self._internal_gains,
            elapsed_seconds=elapsed_seconds,
        )
