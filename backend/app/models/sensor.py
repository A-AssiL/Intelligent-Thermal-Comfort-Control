"""Temperature sensor model: measured temperature = actual + bias + noise."""
from __future__ import annotations

import math
import random

from .thermal_room import _require_finite


class TemperatureSensor:
    """Virtual temperature sensor with configurable bias and Gaussian noise.

    ``T_measured = T_actual + b + epsilon`` with ``epsilon ~ N(0, sigma^2)``.
    A dedicated ``random.Random(seed)`` instance makes every run reproducible.
    One standard-normal draw is consumed per measurement regardless of
    ``sigma`` so that runs with different noise levels share the same
    underlying random sequence (common random numbers).
    """

    def __init__(self, *, noise_std_c: float = 0.0, bias_c: float = 0.0, seed: int = 0) -> None:
        noise_std = _require_finite("noise_std_c", noise_std_c)
        bias = _require_finite("bias_c", bias_c)
        if noise_std < 0.0:
            raise ValueError("noise_std_c must be non-negative (°C).")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ValueError("seed must be an integer.")
        self._noise_std_c = noise_std
        self._bias_c = bias
        self._seed = seed
        self._rng = random.Random(seed)

    @property
    def noise_std_c(self) -> float:
        return self._noise_std_c

    @property
    def bias_c(self) -> float:
        return self._bias_c

    @property
    def seed(self) -> int:
        return self._seed

    def measure(self, true_temperature_c: float) -> float:
        """Return the measured temperature for a given actual temperature."""
        actual = _require_finite("true_temperature_c", true_temperature_c)
        standard_normal = self._rng.normalvariate(0.0, 1.0)
        if not math.isfinite(standard_normal):  # pragma: no cover - defensive
            raise ValueError("Sensor noise generator produced a non-finite value.")
        return actual + self._bias_c + self._noise_std_c * standard_normal
