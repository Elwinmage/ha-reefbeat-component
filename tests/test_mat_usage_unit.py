"""Unit tests of the runaway consumption watch of a ReefMat (mat_usage.py)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.redsea.const import MAT_USAGE_SAMPLES_MAX
from custom_components.redsea.mat_usage import MatUsageWatch, _as_float

T0 = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def _at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def test_as_float_rejects_bool_and_text() -> None:
    assert _as_float(True) is None
    assert _as_float("12.5") is None
    assert _as_float(None) is None
    assert _as_float(3) == 3.0
    assert _as_float(3.5) == 3.5


def test_window_needs_two_samples() -> None:
    watch = MatUsageWatch()
    assert watch.window is None

    watch.record(100.0, 20, now=_at(0))
    assert watch.window is None

    watch.record(100.7, 20, now=_at(5))
    window = watch.window
    assert window is not None
    assert window.usage == 0.7
    assert window.span == 5.0
    assert window.samples == 2


def test_unreadable_value_keeps_the_window() -> None:
    watch = MatUsageWatch()
    watch.record(100.0, 20, now=_at(0))
    watch.record(None, 20, now=_at(5))
    watch.record("n/a", 20, now=_at(10))
    watch.record(101.0, 20, now=_at(15))

    window = watch.window
    assert window is not None
    assert window.samples == 2
    assert window.usage == 1.0


def test_replayed_poll_is_ignored() -> None:
    watch = MatUsageWatch()
    watch.record(100.0, 20, now=_at(0))
    watch.record(100.7, 20, now=_at(5))
    watch.record(100.9, 20, now=_at(5))
    watch.record(100.9, 20, now=_at(2))

    window = watch.window
    assert window is not None
    assert window.samples == 2
    assert window.usage == 0.7


def test_odometer_going_back_starts_a_new_window() -> None:
    watch = MatUsageWatch()
    watch.record(2500.0, 20, now=_at(0))
    watch.record(2501.0, 20, now=_at(5))
    # New roll: the device counts from zero again
    watch.record(0.0, 20, now=_at(10))
    assert watch.window is None

    watch.record(0.7, 20, now=_at(15))
    window = watch.window
    assert window is not None
    assert window.usage == 0.7


def test_rounding_of_the_device_is_not_a_new_roll() -> None:
    watch = MatUsageWatch()
    watch.record(2500.0, 20, now=_at(0))
    watch.record(2499.8, 20, now=_at(5))

    window = watch.window
    assert window is not None
    assert window.samples == 2
    # A window never reports a negative consumption
    assert window.usage == 0.0


def test_window_slides_and_spans_fully() -> None:
    watch = MatUsageWatch()
    # One poll every 5 min, 1 cm each: the 20 min window holds 4 cm
    for index in range(13):
        watch.record(100.0 + index, 20, now=_at(5 * index))

    window = watch.window
    assert window is not None
    assert window.span == 20.0
    assert window.usage == 4.0
    assert window.samples == 5


def test_a_long_silence_is_not_counted_as_one_window() -> None:
    watch = MatUsageWatch()
    watch.record(100.0, 20, now=_at(0))
    # The device stopped answering for two hours
    watch.record(110.0, 20, now=_at(120))
    # The sample of before the silence is too old to mean anything
    assert watch.window is None

    watch.record(110.3, 20, now=_at(125))
    window = watch.window
    assert window is not None
    assert window.usage == 0.3


def test_samples_are_capped() -> None:
    watch = MatUsageWatch()
    # A very short poll interval over a very long window
    for index in range(MAT_USAGE_SAMPLES_MAX + 20):
        watch.record(float(index), 10_000, now=_at(index / 60))

    window = watch.window
    assert window is not None
    assert window.samples == MAT_USAGE_SAMPLES_MAX


def test_reset_empties_the_window() -> None:
    watch = MatUsageWatch()
    watch.record(100.0, 20, now=_at(0))
    watch.record(101.0, 20, now=_at(5))
    watch.reset()

    assert watch.window is None


def test_window_without_a_time_reference() -> None:
    """`now` left out: the watch dates the sample itself."""
    watch = MatUsageWatch()
    watch.record(100.0, 20)
    watch.record(101.0, 20)

    window = watch.window
    assert window is not None
    assert window.usage == 1.0
    assert window.span >= 0.0
