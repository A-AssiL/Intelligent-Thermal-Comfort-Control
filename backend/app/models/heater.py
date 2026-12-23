"""Virtual binary heater with efficiency and enforceable power limits."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .thermal_room import _require_finite


@dataclass(frozen=True)
class HeaterStepEnergy:
    """Energy converted during one simulation step (J and kWh)."""

    electrical_energy_j: float
    thermal_energy_j: float

    @property
    def electrical_energy_kwh(self) -> float:
        return self.electrical_energy_j / 3_600_000.0

    @property
    def thermal_energy_kwh(self) -> float:
        return self.thermal_energy_j / 3_600_000.0


class VirtualHeater:
    """ON/OFF heater delivering ``Q_h = eta * P_el * u`` thermal power.

    ``rated_power_w`` is the nameplate electrical power and ``power_limit_w``
    an optional enforceable cap (``0 <= power_limit_w <= rated_power_w``).
    The effective electrical power when ON is ``min(rated, limit)`` and the
    delivered thermal power is ``eta`` times that value. The heater never
    calculates the room temperature.
    """

    def __init__(
        self,
        *,
        rated_power_w: float,
        efficiency: float,
        power_limit_w: float | None = None,
    ) -> None:
        rated = _require_finite("rated_power_w", rated_power_w)
        eta = _require_finite("efficiency", efficiency)
        if rated < 0.0:
            raise ValueError("rated_power_w must be non-negative (W).")
        if not 0.0 < eta <= 1.0:
            raise ValueError("efficiency must satisfy 0 < eta <= 1.")
        limit = rated if power_limit_w is None else _require_finite("power_limit_w", power_limit_w)
        if limit < 0.0:
            raise ValueError("power_limit_w must be non-negative (W).")
        if limit > rated:
            raise ValueError("power_limit_w must not exceed rated_power_w.")
        self._rated_power_w = rated
        self._power_limit_w = limit
        self._efficiency = eta
        self._command_on = False

    # ----------------------------------------------------------- properties
    @property
    def rated_power_w(self) -> float:
        return self._rated_power_w

    @property
    def power_limit_w(self) -> float:
        return self._power_limit_w

    @property
    def efficiency(self) -> float:
        return self._efficiency

    @property
    def max_electrical_power_w(self) -> float:
        """Highest electrical input power the heater can draw (W)."""
        return min(self._rated_power_w, self._power_limit_w)

    @property
    def max_thermal_power_w(self) -> float:
        """Highest delivered thermal power the heater can produce (W)."""
        return self._efficiency * self.max_electrical_power_w

    @property
    def commanded_on(self) -> bool:
        """Last binary command received from the controller."""
        return self._command_on

    @property
    def electrical_power_w(self) -> float:
        """Electrical input power right now (W)."""
        return self.max_electrical_power_w if self._command_on else 0.0

    @property
    def delivered_thermal_power_w(self) -> float:
        """Thermal power delivered to the room right now (W)."""
        return self._efficiency * self.electrical_power_w

    # -------------------------------------------------------------- actions
    def apply_command(self, heater_on: bool) -> None:
        """Apply a binary ON/OFF command from the controller."""
        if not isinstance(heater_on, bool):
            raise ValueError("Heater command must be a boolean (ON/OFF).")
        self._command_on = heater_on

    def set_power_limit(self, power_limit_w: float) -> None:
        """Change the enforceable electrical power limit during a simulation."""
        limit = _require_finite("power_limit_w", power_limit_w)
        if limit < 0.0:
            raise ValueError("power_limit_w must be non-negative (W).")
        if limit > self._rated_power_w:
            raise ValueError("power_limit_w must not exceed rated_power_w.")
        self._power_limit_w = limit

    def energy_for_step(self, duration_seconds: float) -> HeaterStepEnergy:
        """Electrical and thermal energy for a step of ``duration_seconds``."""
        duration = _require_finite("duration_seconds", duration_seconds)
        if duration <= 0.0:
            raise ValueError("duration_seconds must be strictly positive.")
        electrical = self.electrical_power_w * duration
        thermal = self.delivered_thermal_power_w * duration
        return HeaterStepEnergy(electrical_energy_j=electrical, thermal_energy_j=thermal)
