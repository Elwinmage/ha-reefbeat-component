from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.redsea.const import (
    CONFIG_FLOW_CONFIG_TYPE,
    CONFIG_FLOW_HW_MODEL,
    CONFIG_FLOW_IP_ADDRESS,
    DOMAIN,
    MAT_TOTAL_USAGE_INTERNAL_NAME,
    MAT_USAGE_ALERT_THRESHOLD,
    MAT_USAGE_ALERT_THRESHOLD_INTERNAL_NAME,
    MAT_USAGE_ALERT_WINDOW,
    MAT_USAGE_ALERT_WINDOW_INTERNAL_NAME,
)
from custom_components.redsea.coordinator import (
    ReefBeatCloudLinkedCoordinator,
    ReefMatCoordinator,
)


class _MatAPI:
    """Just enough of a ReefMat API for the coordinator under test."""

    def __init__(self, values: dict[str, Any] | None = None) -> None:
        self.rolls = 0
        self.values: dict[str, Any] = dict(values or {})

    async def new_roll(self) -> None:
        self.rolls += 1

    def get_data(
        self, name: str, is_None_possible: bool = False, cached: bool = True
    ) -> Any:
        return self.values.get(name)


def _make_entry(*, title: str, ip: str, hw_model: str) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title=title,
        data={
            CONFIG_FLOW_IP_ADDRESS: ip,
            CONFIG_FLOW_HW_MODEL: hw_model,
            CONFIG_FLOW_CONFIG_TYPE: False,
        },
    )


@pytest.mark.asyncio
async def test_mat_new_roll_delegates(hass: HomeAssistant) -> None:
    entry = _make_entry(title="MAT", ip="192.0.2.10", hw_model="RSMAT")
    mat = ReefMatCoordinator(hass, cast(Any, entry))

    api = _MatAPI()
    mat.my_api = cast(Any, api)

    await mat.new_roll()

    assert api.rolls == 1


# -----------------------------------------------------------------------------
# Runaway consumption watch (see mat_usage.py)
# -----------------------------------------------------------------------------

T0 = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def _mat(hass: HomeAssistant, **values: Any) -> tuple[ReefMatCoordinator, _MatAPI]:
    """A ReefMat coordinator reading what the test puts in its API."""
    entry = _make_entry(title="MAT", ip="192.0.2.10", hw_model="RSMAT")
    mat = ReefMatCoordinator(hass, cast(Any, entry))
    api = _MatAPI(values)
    mat.my_api = cast(Any, api)
    return mat, api


@pytest.mark.asyncio
async def test_mat_usage_bounds_fall_back_to_the_defaults(hass: HomeAssistant) -> None:
    mat, api = _mat(hass)

    assert mat.usage_alert_window == float(MAT_USAGE_ALERT_WINDOW)
    assert mat.usage_alert_threshold == float(MAT_USAGE_ALERT_THRESHOLD)

    # A value that is not a number (a switch left there, an empty source)
    api.values[MAT_USAGE_ALERT_WINDOW_INTERNAL_NAME] = True
    api.values[MAT_USAGE_ALERT_THRESHOLD_INTERNAL_NAME] = "8"
    assert mat.usage_alert_window == float(MAT_USAGE_ALERT_WINDOW)
    assert mat.usage_alert_threshold == float(MAT_USAGE_ALERT_THRESHOLD)


@pytest.mark.asyncio
async def test_mat_usage_bounds_are_read_and_floored(hass: HomeAssistant) -> None:
    mat, api = _mat(
        hass,
        **{
            MAT_USAGE_ALERT_WINDOW_INTERNAL_NAME: 0,
            MAT_USAGE_ALERT_THRESHOLD_INTERNAL_NAME: -3,
        },
    )

    assert mat.usage_alert_window == 1.0
    assert mat.usage_alert_threshold == 0.0

    api.values[MAT_USAGE_ALERT_WINDOW_INTERNAL_NAME] = 30
    api.values[MAT_USAGE_ALERT_THRESHOLD_INTERNAL_NAME] = 8.5
    assert mat.usage_alert_window == 30.0
    assert mat.usage_alert_threshold == 8.5


@pytest.mark.asyncio
async def test_mat_usage_unknown_until_the_window_holds_two_reads(
    hass: HomeAssistant,
) -> None:
    mat, _api = _mat(hass)

    assert mat.recent_usage is None
    assert mat.usage_runaway is None
    assert mat.usage_alert_attributes == {
        "recent_usage": None,
        "window_minutes": float(MAT_USAGE_ALERT_WINDOW),
        "measured_span_minutes": None,
        "samples": 0,
        "threshold": float(MAT_USAGE_ALERT_THRESHOLD),
    }


@pytest.mark.asyncio
async def test_mat_usage_runaway_goes_on_over_the_threshold(
    hass: HomeAssistant,
) -> None:
    mat, _api = _mat(
        hass,
        **{
            MAT_USAGE_ALERT_THRESHOLD_INTERNAL_NAME: 5,
            MAT_USAGE_ALERT_WINDOW_INTERNAL_NAME: 20,
        },
    )

    mat.usage_watch.record(2500.0, 20, now=T0)
    mat.usage_watch.record(2502.0, 20, now=T0 + timedelta(minutes=5))
    assert mat.recent_usage == 2.0
    assert mat.usage_runaway is False

    mat.usage_watch.record(2509.0, 20, now=T0 + timedelta(minutes=10))
    assert mat.recent_usage == 9.0
    assert mat.usage_runaway is True

    attributes = mat.usage_alert_attributes
    assert attributes["recent_usage"] == 9.0
    assert attributes["measured_span_minutes"] == 10.0
    assert attributes["samples"] == 3
    assert attributes["threshold"] == 5.0


@pytest.mark.asyncio
async def test_mat_usage_watch_switched_off(hass: HomeAssistant) -> None:
    mat, _api = _mat(hass, **{MAT_USAGE_ALERT_THRESHOLD_INTERNAL_NAME: 0})

    mat.usage_watch.record(2500.0, 20, now=T0)
    mat.usage_watch.record(2600.0, 20, now=T0 + timedelta(minutes=5))

    assert mat.recent_usage == 100.0
    assert mat.usage_runaway is False


@pytest.mark.asyncio
async def test_mat_update_feeds_the_watch(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _no_fetch(_self: Any) -> dict[str, Any]:
        return {}

    monkeypatch.setattr(ReefBeatCloudLinkedCoordinator, "_async_update_data", _no_fetch)
    mat, api = _mat(hass, **{MAT_TOTAL_USAGE_INTERNAL_NAME: 2500.0})

    await mat._async_update_data()  # pyright: ignore[reportPrivateUsage]
    assert mat.recent_usage is None

    api.values[MAT_TOTAL_USAGE_INTERNAL_NAME] = 2503.0
    await mat._async_update_data()  # pyright: ignore[reportPrivateUsage]
    assert mat.recent_usage == 3.0


@pytest.mark.asyncio
async def test_mat_new_roll_empties_the_watch(hass: HomeAssistant) -> None:
    mat, _api = _mat(hass)

    mat.usage_watch.record(2500.0, 20, now=T0)
    mat.usage_watch.record(2502.0, 20, now=T0 + timedelta(minutes=5))
    assert mat.recent_usage == 2.0

    await mat.new_roll()

    assert mat.recent_usage is None
