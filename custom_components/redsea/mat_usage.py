"""Runaway watch on the mat consumption of a ReefMat.

A ReefMat advances its roll when the optical sensor sees the water rise above
the mat. Anything holding the water back downstream of the roll — a clogged
activated carbon bag under it, a blocked return, a sock next to it — looks
exactly like a dirty mat to the device: it keeps advancing, and a whole roll
can be wound in a few hours while the real cause stays untouched.

The watch is a sliding window over the roll odometer
(``/dashboard`` ``total_usage``, in cm): when more than ``threshold`` cm have
been wound over the last ``window`` minutes, the mat is running away and the
problem sensor goes on. Both bounds are Home Assistant side (no device
endpoint), so they are editable per mat, and a threshold of 0 switches the
watch off.

Samples live in memory only: a restart starts a new window, which fills again
within ``window`` minutes and raises the alarm again if the mat is still
running away.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from .const import MAT_USAGE_RESET_TOLERANCE, MAT_USAGE_SAMPLES_MAX

_LOGGER = logging.getLogger(__name__)


def _as_float(value: Any) -> float | None:
    """Value as a float, None when it is not a number (bool included)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


# =============================================================================
# Classes
# =============================================================================


@dataclass(frozen=True)
class MatUsageWindow:
    """What the sliding window holds after the last sample."""

    # Mat wound over the span, in cm
    usage: float
    # Period the window actually covers, in minutes: a poll interval longer
    # than the window, or a device that stopped answering, makes it differ
    # from the configured window.
    span: float
    # Samples the span is measured over (two at least)
    samples: int


class MatUsageWatch:
    """Sliding window over the roll odometer of one ReefMat."""

    def __init__(self) -> None:
        """Start with an empty window."""
        self._samples: list[tuple[datetime, float]] = []

    def reset(self) -> None:
        """Drop every sample (new roll, odometer reset)."""
        self._samples.clear()

    def record(
        self,
        value: Any,
        window_minutes: float,
        now: datetime | None = None,
    ) -> None:
        """Add the odometer reading of this poll, then prune the window.

        A reading that is not a number (device unreachable, source missing)
        is ignored: the window keeps what it already has instead of being
        broken by a hole. A reading below the previous one is a new roll or a
        counter reset, so the window starts again from it.
        """
        usage = _as_float(value)
        if usage is None:
            return
        when = now if now is not None else datetime.now(UTC)
        if self._samples:
            last_when, last_usage = self._samples[-1]
            if usage + MAT_USAGE_RESET_TOLERANCE < last_usage:
                _LOGGER.debug(
                    "mat usage watch: odometer went back (%s -> %s), window reset",
                    last_usage,
                    usage,
                )
                self.reset()
            elif when <= last_when:
                # Same poll replayed, or a clock that went backwards
                return
        self._samples.append((when, usage))
        self._prune(when, window_minutes)

    def _prune(self, now: datetime, window_minutes: float) -> None:
        """Drop every sample older than the window.

        A window therefore spans at most ``window_minutes``, and a little
        less in practice: it starts at the first poll inside the period. It
        also empties itself after a silence of the device, so hours of mat
        wound while nothing was read are never counted as one window.
        """
        cutoff = now - timedelta(minutes=max(window_minutes, 0))
        drop = 0
        for index, (when, _usage) in enumerate(self._samples):
            if when >= cutoff:
                break
            drop = index + 1
        del self._samples[:drop]
        extra = len(self._samples) - MAT_USAGE_SAMPLES_MAX
        if extra > 0:
            del self._samples[:extra]

    @property
    def window(self) -> MatUsageWindow | None:
        """The window, None while it holds less than two samples."""
        if len(self._samples) < 2:
            return None
        first_when, first_usage = self._samples[0]
        last_when, last_usage = self._samples[-1]
        span = (last_when - first_when).total_seconds() / 60
        return MatUsageWindow(
            usage=round(max(last_usage - first_usage, 0.0), 2),
            span=round(span, 1),
            samples=len(self._samples),
        )
