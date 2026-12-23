"""Environmental inputs: outdoor temperature profile and occupancy schedule.

Both models are deterministic functions of simulation time so that every
controller sees exactly the same environment.
"""
from __future__ import annotations

import math
import re
from typing import Any, Iterable, Literal, Sequence

SECONDS_PER_HOUR = 3600.0
SECONDS_PER_DAY = 86_400.0

_CLOCK_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def parse_clock_minutes(value: str) -> int:
    """Convert a 24-hour ``HH:MM`` clock string into minutes after midnight."""
    if not isinstance(value, str):
        raise ValueError("Clock time must be a string in HH:MM format.")
    match = _CLOCK_PATTERN.match(value.strip())
    if not match:
        raise ValueError(f"Invalid clock time {value!r}: expected 24-hour HH:MM between 00:00 and 23:59.")
    hours, minutes = int(match.group(1)), int(match.group(2))
    return hours * 60 + minutes


def format_clock(seconds: float) -> str:
    """Format seconds after midnight as ``HH:MM`` (wrapping every 24 h)."""
    total_minutes = int((seconds % SECONDS_PER_DAY) // 60)
    return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"


class OutdoorTemperatureProfile:
    """Deterministic outdoor temperature profile.

    ``constant``
        ``T_o(t) = constant_temperature_c``.

    ``daily_sine``
        ``T_o(t) = mean + amplitude * cos(2 * pi * (hour_of_day - peak_hour) / 24)``
        which peaks at ``peak_hour`` clock time (minimum 12 h earlier) and
        repeats every 24 h, including in multi-day simulations.
    """

    VALID_PROFILES = ("constant", "daily_sine")

    def __init__(
        self,
        *,
        profile: Literal["constant", "daily_sine"],
        constant_temperature_c: float,
        mean_temperature_c: float,
        amplitude_c: float,
        peak_hour: float,
    ) -> None:
        if profile not in self.VALID_PROFILES:
            raise ValueError(f"Unknown outdoor profile {profile!r}; expected one of {self.VALID_PROFILES}.")
        for name, value in (
            ("constant_temperature_c", constant_temperature_c),
            ("mean_temperature_c", mean_temperature_c),
            ("amplitude_c", amplitude_c),
            ("peak_hour", peak_hour),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError(f"{name} must be a finite number.")
        if amplitude_c < 0.0:
            raise ValueError("amplitude_c must be non-negative.")
        if not 0.0 <= peak_hour <= 24.0:
            raise ValueError("peak_hour must be within [0, 24].")
        self._profile = profile
        self._constant_temperature_c = float(constant_temperature_c)
        self._mean_temperature_c = float(mean_temperature_c)
        self._amplitude_c = float(amplitude_c)
        self._peak_hour = float(peak_hour)

    @classmethod
    def from_config(cls, config: Any) -> "OutdoorTemperatureProfile":
        """Build a profile from an ``OutdoorTemperatureConfig``-like object."""
        return cls(
            profile=config.profile,
            constant_temperature_c=config.constant_temperature_c,
            mean_temperature_c=config.mean_temperature_c,
            amplitude_c=config.amplitude_c,
            peak_hour=config.peak_hour,
        )

    @property
    def profile(self) -> str:
        return self._profile

    @property
    def constant_temperature_c(self) -> float:
        return self._constant_temperature_c

    @property
    def amplitude_c(self) -> float:
        return self._amplitude_c

    @property
    def peak_hour(self) -> float:
        return self._peak_hour

    @property
    def mean_temperature_c(self) -> float:
        """Long-run mean outdoor temperature of the profile (°C)."""
        if self._profile == "constant":
            return self._constant_temperature_c
        return self._mean_temperature_c

    def temperature_at_c(self, time_seconds: float) -> float:
        """Outdoor temperature at simulation time ``time_seconds`` (s)."""
        if time_seconds < 0.0:
            raise ValueError("time_seconds must be non-negative.")
        if self._profile == "constant":
            return self._constant_temperature_c
        hour_of_day = (time_seconds % SECONDS_PER_DAY) / SECONDS_PER_HOUR
        return self._mean_temperature_c + self._amplitude_c * math.cos(
            2.0 * math.pi * (hour_of_day - self._peak_hour) / 24.0
        )


class OccupancySchedule:
    """Daily repeating occupancy schedule built from occupied clock intervals.

    Each interval is ``(start, end)`` in 24-hour ``HH:MM`` form and describes an
    *occupied* period. If ``end`` is earlier than ``start`` the interval wraps
    past midnight (e.g. 23:00-07:00). Intervals are half-open ``[start, end)``
    and are validated against overlaps.
    """

    def __init__(self, periods: Sequence[tuple[str, str]]) -> None:
        if not periods:
            raise ValueError("At least one occupied period is required.")
        segments: list[tuple[int, int]] = []
        for start_text, end_text in periods:
            start = parse_clock_minutes(start_text) * 60
            end = parse_clock_minutes(end_text) * 60
            if start == end:
                raise ValueError(
                    f"Occupied period {start_text}-{end_text} has zero length; "
                    "use two periods to cover a complete day."
                )
            if start < end:
                segments.append((start, end))
            else:
                segments.append((start, int(SECONDS_PER_DAY)))
                segments.append((0, end))
        segments.sort()
        merged: list[tuple[int, int]] = []
        for start, end in segments:
            if merged and start < merged[-1][1]:
                raise ValueError("Occupancy periods overlap; occupied intervals must be disjoint.")
            if merged and start == merged[-1][1]:
                merged[-1] = (merged[-1][0], end)
            else:
                merged.append((start, end))
        self._segments: tuple[tuple[int, int], ...] = tuple(merged)

    @classmethod
    def from_config(cls, periods: Iterable[Any]) -> "OccupancySchedule":
        """Build a schedule from ``OccupancyPeriod``-like objects."""
        return cls([(period.start, period.end) for period in periods])

    @property
    def segments(self) -> tuple[tuple[int, int], ...]:
        """Merged occupied segments as ``(start_second, end_second)`` within one day."""
        return self._segments

    def is_occupied(self, time_seconds: float) -> bool:
        """True if the room is occupied at ``time_seconds``."""
        if time_seconds < 0.0:
            raise ValueError("time_seconds must be non-negative.")
        time_of_day = time_seconds % SECONDS_PER_DAY
        return any(start <= time_of_day < end for start, end in self._segments)

    def seconds_until_next_occupied(self, time_seconds: float) -> float | None:
        """Seconds until the next occupied period starts (``0`` when occupied).

        The schedule repeats every 24 h, so an unoccupied step always has a
        future occupied start unless the schedule has no segments (impossible
        because construction requires at least one period).
        """
        if time_seconds < 0.0:
            raise ValueError("time_seconds must be non-negative.")
        time_of_day = time_seconds % SECONDS_PER_DAY
        for start, end in self._segments:
            if start <= time_of_day < end:
                return 0.0
            if time_of_day < start:
                return float(start - time_of_day)
        return float(SECONDS_PER_DAY - time_of_day + self._segments[0][0])

    def occupied_seconds_per_day(self) -> float:
        """Total occupied duration inside one 24 h day (s)."""
        return float(sum(end - start for start, end in self._segments))
