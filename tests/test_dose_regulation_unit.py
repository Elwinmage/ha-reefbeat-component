"""Tests of the dose regulation of the ReefDose heads (dose_regulation.py)."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.redsea import catalog_tables
from custom_components.redsea import dose_regulation as R
from custom_components.redsea.const import DOMAIN
from custom_components.redsea.coordinator import ReefControlCoordinator
from custom_components.redsea.maintenance import (
    CALIBRATION_TASKS,
    REFRACTOMETER_TASK,
    MaintenanceStore,
)

T0 = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "devices"


def DD(head: int) -> str:
    return f"$.sources[?(@.name=='/head/{head}/settings')].data.schedule.dd"


def ENABLED(head: int) -> str:
    return f"$.sources[?(@.name=='/head/{head}/settings')].data.schedule_enabled"


BUNDLE = "$.sources[?(@.name=='/dashboard')].data.bundled_heads"


def SUPPLEMENT(head: int) -> str:
    return f"$.sources[?(@.name=='/head/{head}/settings')].data.supplement.uid"


def put_brine(doser: Any, head: int = 1) -> None:
    """The brine supplement on a head (the only one regulated on salinity)."""
    doser.data[SUPPLEMENT(head)] = R.BRINE_SUPPLEMENT_UID


LOG = "$.sources[?(@.name=='/daily-log')].data"


class FakeAPI:
    def __init__(self) -> None:
        self.fetched: list[str | None] = []

    async def fetch_config(self, path: str | None = None) -> None:
        self.fetched.append(path)


class FakeDoser:
    """The few things the regulator reads and calls on a ReefDose coordinator."""

    title = "Doser"
    serial = "SER"
    model_id = "HWID"

    def __init__(self) -> None:
        self.data: dict[str, Any] = {}
        self.my_api = FakeAPI()
        self.pushed: list[int | None] = []
        self.doses: list[tuple[int, float]] = []
        self.dose_ok = True
        self.refreshes = 0
        self.listeners: list[Any] = []

    def get_data(self, path: str, is_None_possible: bool = False) -> Any:
        return self.data.get(path)

    def set_data(self, path: str, value: Any) -> None:
        self.data[path] = value

    async def push_values(
        self,
        source: str = "/configuration",
        method: str = "put",
        head: int | None = None,
    ) -> None:
        self.pushed.append(head)

    async def async_request_refresh(self, *args: Any, **kwargs: Any) -> None:
        self.refreshes += 1

    async def manual_dose(self, head: int, volume: float) -> bool:
        self.doses.append((head, volume))
        return self.dose_ok

    def head_device_info(self, head: int) -> dict[str, Any]:
        return {"identifiers": {(DOMAIN, f"HWID_head_{head}")}, "name": f"head {head}"}

    def async_add_listener(self, listener: Any) -> Any:
        self.listeners.append(listener)
        return lambda: self.listeners.remove(listener)


class Clock:
    def __init__(self, at: datetime = T0) -> None:
        self.at = at

    def __call__(self) -> datetime:
        return self.at

    def advance(self, **kwargs: float) -> datetime:
        self.at += timedelta(**kwargs)
        return self.at


async def _regulator(
    hass: HomeAssistant, heads: tuple[int, ...] = (1, 2)
) -> tuple[R.DoseRegulator, FakeDoser, Clock]:
    store = R.RegulationStore(hass, "entry", heads)
    await store.async_load()
    doser = FakeDoser()
    regulator = R.DoseRegulator(hass, doser, store)
    clock = Clock()
    regulator.now = clock  # type: ignore[method-assign]
    return regulator, doser, clock


# =============================================================================
# Settings
# =============================================================================


def test_settings_mode_brings_the_parameter() -> None:
    settings = R.HeadSettings()
    settings.set("mode", "brine")
    assert (settings.parameter, settings.target, settings.tolerance) == (
        "salinity",
        35.0,
        0.3,
    )
    settings.set("mode", "assisted")
    assert settings.parameter == "kh" and settings.target == 8.0
    settings.set("parameter", "ca")
    assert settings.target == 430.0 and settings.tolerance == 10.0
    # Same parameter again: the user's target is kept
    settings.set("target", 440)
    settings.set("parameter", "ca")
    assert settings.target == 440.0
    settings.set("mode", "off")
    assert settings.parameter == "ca"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("mode", "auto"),
        ("parameter", "zinc"),
        ("salinity_source", 3),
        ("nope", 1),
        ("target", "abc"),
        ("target", -1),
        ("brine_max_rise", 5),
        ("potency", math.nan),
    ],
)
def test_settings_are_checked(key: str, value: Any) -> None:
    with pytest.raises(ValueError):
        R.HeadSettings().set(key, value)


def test_parameter_must_match_the_mode() -> None:
    settings = R.HeadSettings()
    with pytest.raises(ValueError):
        settings.set("parameter", "salinity")
    settings.set("mode", "brine")
    with pytest.raises(ValueError):
        settings.set("parameter", "kh")


def test_settings_round_trip_and_bad_values() -> None:
    settings = R.HeadSettings()
    settings.set("mode", "brine")
    settings.set("salinity_source", "sensor.x")
    again = R.HeadSettings.from_dict(settings.as_dict())
    assert again == settings
    assert R.HeadSettings.from_dict(None) == R.HeadSettings()
    # A bad stored value is dropped, the rest kept
    mixed = R.HeadSettings.from_dict({"target": "x", "potency": 0.2})
    assert mixed.potency == 0.2 and mixed.target == 8.0


# =============================================================================
# Units
# =============================================================================


def test_pss78() -> None:
    # Standard seawater: ratio 1 at 15 °C is 35 by definition
    assert R.pss78(42.914, 15.0) == pytest.approx(35.0, abs=0.001)
    # Red Sea's calibration point: ~53 mS/cm at 25 °C is ~35 ppt
    assert R.pss78(53.0) == pytest.approx(34.98, abs=0.05)


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        ("35.2", "ppt", 35.2),
        (35, "‰", 35.0),
        (35, "PSU", 35.0),
        (53.0, "mS/cm", 34.98),
        (53000.0, "µS/cm", 34.98),
        (1.0264, "SG", 35.0),
        (1.0264, None, 35.0),
        (35, "", None),
        ("abc", "ppt", None),
        (math.inf, "ppt", None),
        (35, "°C", None),
    ],
)
def test_to_ppt(value: Any, unit: str | None, expected: float | None) -> None:
    result = R.to_ppt(value, unit)
    if expected is None:
        assert result is None
    else:
        assert result == pytest.approx(expected, abs=0.05)


def test_salinity_units_supported() -> None:
    assert R.salinity_unit_supported("ppt")
    assert R.salinity_unit_supported("mS/cm")
    assert R.salinity_unit_supported("SG")
    assert not R.salinity_unit_supported("°C")
    assert not R.salinity_unit_supported(None)


# =============================================================================
# Volumes
# =============================================================================


def test_dosed_between_whole_and_partial_days() -> None:
    now = T0 + timedelta(days=7)
    # 7 days at 20 mL from 10:00 to 10:00: 140 mL
    assert R.dosed_between(T0, now, {}, 20.0, now) == pytest.approx(140.0)
    # A logged day replaces the fallback
    daily = {"2026-10-03": 10.0}
    assert R.dosed_between(T0, now, daily, 20.0, now) == pytest.approx(130.0)
    # The doser's volume of today is partial: all of it by 10:00 counts
    daily_today = {"2026-10-08": 5.0}
    assert R.dosed_between(
        now - timedelta(hours=5), now, daily_today, 20.0, now
    ) == pytest.approx(2.5)
    assert R.dosed_between(now, T0, {}, 20.0, now) == 0.0


def test_effect_per_ml() -> None:
    assert R.effect_per_ml(0.1, 100.0) == pytest.approx(0.1)
    assert R.effect_per_ml(0.1, 200.0) == pytest.approx(0.05)


def test_daily_log_volumes_of_the_fixture() -> None:
    payload = json.loads((FIXTURES / "DOSE4" / "daily-log" / "data").read_text())
    volumes = R.daily_log_volumes(payload, [1, 4])
    assert len(volumes[1]) == 7
    assert volumes[1]["2025-11-21"] == pytest.approx(3.309072)
    assert volumes[4]["2025-11-18"] == pytest.approx(109.0639)


def test_daily_log_volumes_bad_payloads() -> None:
    assert R.daily_log_volumes(None, [1]) == {1: {}}
    assert R.daily_log_volumes({"daily": "x"}, [1]) == {1: {}}
    payload = {"daily": [1, {"date": "x"}, {"date": 0, "1": -1, "2": 3}]}
    assert R.daily_log_volumes(payload, [1, 2]) == {1: {}, 2: {"1970-01-01": 3.0}}


# =============================================================================
# Assisted mode
# =============================================================================


def _m(days: float, value: float, suspect: bool = False) -> R.Measurement:
    return R.Measurement(T0 + timedelta(days=days), "kh", value, suspect=suspect)


def _dosed_20(start: datetime, end: datetime) -> float:
    return R.dosed_between(start, end, {}, 20.0, T0 + timedelta(days=60))


def test_consumption_worked_example() -> None:
    # 100 L, 0.1 dKH/mL/100 L: 1 mL raises 0.1 dKH; 20 mL/day = +2 dKH/day.
    # KH went 8.0 -> 7.3 in 7 days: consumption (14 + 0.7) / 7 = 2.1 dKH/day
    consumption = R.estimate_consumption([_m(0, 8.0), _m(7, 7.3)], _dosed_20, 0.1)
    assert consumption == pytest.approx(2.1)


def test_consumption_weights_and_skips() -> None:
    assert R.estimate_consumption([_m(0, 8.0)], _dosed_20, 0.1) is None
    # Too close together: unusable
    assert R.estimate_consumption([_m(0, 8.0), _m(0.1, 8.0)], _dosed_20, 0.1) is None
    # A suspect measurement is left out
    values = [_m(0, 8.0), _m(7, 3.0, suspect=True), _m(14, 7.3 - 0.7)]
    assert R.estimate_consumption(values, _dosed_20, 0.1) == pytest.approx(2.1)
    # Recent intervals weigh more: 2.0 then 2.2 dKH/day, weights 3.5 and 7
    # -> (2.0 * 3.5 + 2.2 * 7) / 10.5 = 2.1333
    values = [_m(0, 8.0), _m(7, 8.0 + 14.0 - 2.0 * 7), _m(14, 8.0 + 14.0 - 2.2 * 7)]
    result = R.estimate_consumption(values, _dosed_20, 0.1)
    assert result == pytest.approx(2.1333, abs=1e-4)


def test_is_suspect() -> None:
    previous = _m(0, 8.0)
    at = T0 + timedelta(days=7)
    # Predicted 8.0 + 14 - 14.7 = 7.3
    assert not R.is_suspect(previous, 7.5, at, 2.1, 140.0, 0.1, 0.2)
    assert R.is_suspect(previous, 8.2, at, 2.1, 140.0, 0.1, 0.2)
    assert not R.is_suspect(previous, 12.0, at, None, 140.0, 0.1, 0.2)
    assert not R.is_suspect(previous, 12.0, at, 2.1, 140.0, 0.1, 0.0)


def _assisted(**changes: Any) -> R.HeadSettings:
    settings = R.HeadSettings()
    settings.set("mode", "assisted")
    settings.set("target", 8.4)
    for key, value in changes.items():
        settings.set(key, value)
    return settings


def test_proposal_worked_example() -> None:
    # Maintenance 2.1 / 0.1 = 21 mL; gap 1.1 dKH over 3 days = 0.367/day
    # = 3.67 mL; 65 % of the 4.67 mL missing: 23.0 mL
    proposal = R.compute_proposal(_assisted(), 7.3, 20.0, 2.1, 0.1, T0)
    assert proposal.maintenance == pytest.approx(21.0)
    assert proposal.correction == pytest.approx(3.67, abs=0.01)
    assert proposal.dose == 23.0 and not proposal.limited
    # Capped at +10 %
    proposal = R.compute_proposal(_assisted(max_change_pct=10), 7.3, 20.0, 2.1, 0.1, T0)
    assert proposal.dose == 22.0 and proposal.limited
    # Tested once a week, the dose acts for 7 days: 0.157 dKH/day are enough
    proposal = R.compute_proposal(_assisted(), 7.3, 20.0, 2.1, 0.1, T0, 7.0)
    assert proposal.correction == pytest.approx(1.57, abs=0.01)
    assert proposal.dose == 21.7


def test_trace_elements_in_mg_per_litre() -> None:
    settings = R.HeadSettings()
    settings.set("mode", "assisted")
    settings.set("parameter", "i")
    # The defaults of the parameter, in mg/L (Colombo iodine reads 0.06)
    assert (settings.target, settings.tolerance) == (0.06, 0.01)
    assert R.PARAMETERS["i"].unit == "ppm" and R.PARAMETERS["i"].step == 0.001
    # 1 mL raises 0.004 mg/L here; 0.03 below target: 0.01 a day at most,
    # 2.5 mL more than the 3 mL holding it; +20 % at most, all of it from two
    # tolerances out of range
    proposal = R.compute_proposal(settings, 0.03, 3.0, None, 0.004, T0)
    assert proposal.correction == pytest.approx(2.5)
    assert proposal.dose == 3.6
    assert R.compute_proposal(settings, 0.02, 3.0, None, 0.004, T0).limited
    settings.set("parameter", "fe")
    assert (settings.target, settings.tolerance) == (0.005, 0.002)
    options = catalog_tables.parameter_options()
    assert options.index("fe") == options.index("salinity") - 1
    assisted = catalog_tables.assisted_parameters()
    assert "i" in assisted and "fe" in assisted and "salinity" not in assisted


def test_proposal_cases() -> None:
    settings = _assisted()
    # No consumption yet: the current dose holds, plus a part of the correction
    first = R.compute_proposal(settings, 8.0, 20.0, None, 0.1, T0)
    assert first.maintenance == 20.0 and first.dose == pytest.approx(20.9)
    # Inside the tolerance: no correction
    steady = R.compute_proposal(settings, 8.3, 20.0, 2.0, 0.1, T0)
    assert steady.correction == 0 and steady.dose == 20.0
    # The correction per day is capped (KH: 0.5 dKH/day)
    far = R.compute_proposal(_assisted(max_change_pct=100), 4.0, 20.0, 2.0, 0.1, T0)
    assert far.correction == pytest.approx(5.0)
    # Never negative; no current dose: no relative cap
    high = R.compute_proposal(settings, 12.0, 0.0, -1.0, 0.1, T0)
    assert high.dose == 0.0
    # Within what the doser accepts
    huge = R.compute_proposal(settings, 8.4, 0.0, 100.0, 0.1, T0)
    assert huge.dose == R.MAX_DAILY_DOSE_ML


def test_proposal_worth_it() -> None:
    base = R.compute_proposal(_assisted(), 8.4, 20.0, 2.0, 0.1, T0)
    assert not R.proposal_worth_it(base)
    base.dose = 21.5
    assert R.proposal_worth_it(base)
    base.current = 0
    assert R.proposal_worth_it(base)
    base.dose = 0
    assert not R.proposal_worth_it(base)


def test_measurement_and_proposal_round_trip() -> None:
    measurement = R.Measurement(T0, "salinity", 35.1, "refractometer", True, 34.9)
    assert R.Measurement.from_dict(measurement.as_dict()) == measurement
    for bad in (None, {"at": "x", "parameter": "kh", "value": 1}, {"value": "x"}):
        assert R.Measurement.from_dict(bad) is None
    assert (
        R.Measurement.from_dict(
            {"at": T0.isoformat(), "parameter": "zinc", "value": 1}, R.PARAMETERS
        )
        is None
    )
    proposal = R.compute_proposal(_assisted(), 7.3, 20.0, None, 0.1, T0)
    assert R.Proposal.from_dict(proposal.as_dict()) == proposal
    with_consumption = R.compute_proposal(_assisted(), 7.3, 20.0, 2.1, 0.1, T0)
    assert R.Proposal.from_dict(with_consumption.as_dict()) == with_consumption
    assert R.Proposal.from_dict(None) is None
    assert R.Proposal.from_dict({"at": "x"}) is None
    assert R.Proposal.from_dict({"at": T0.isoformat()}) is None


# =============================================================================
# Brine
# =============================================================================


def test_brine_conversions() -> None:
    # 200 L at 100 g/L: 0.1 ppt is 20.5 g of salt, i.e. 205 mL
    assert R.ppt_to_ml(0.1, 200.0, 100.0) == pytest.approx(205.0)
    assert R.ml_to_ppt(205.0, 200.0, 100.0) == pytest.approx(0.1)


def test_estimate_loss() -> None:
    # Day 2 got 205 mL (+0.1 ppt) and rose by 0.05: 0.05 ppt/day lost
    avgs = {"2026-10-01": 35.0, "2026-10-02": 35.05, "2026-10-04": 35.0}
    daily = {"2026-10-02": 205.0, "2026-10-04": 0.0}
    assert R.estimate_loss(avgs, daily, 200.0, 100.0) == pytest.approx(0.05)
    # Gaps and days without volume are skipped
    assert R.estimate_loss({"2026-10-01": 35.0}, {}, 200.0, 100.0) is None
    assert (
        R.estimate_loss({"2026-10-01": 35.0, "2026-10-02": 35.0}, {}, 200.0, 100.0)
        is None
    )
    # Never negative
    rising = {"2026-10-01": 35.0, "2026-10-02": 35.5}
    assert R.estimate_loss(rising, {"2026-10-02": 0.0}, 200.0, 100.0) == 0.0


def _brine(**changes: Any) -> R.HeadSettings:
    settings = R.HeadSettings()
    settings.set("mode", "brine")
    for key, value in changes.items():
        settings.set(key, value)
    return settings


def test_brine_plan() -> None:
    # 0.5 ppt short over 3 days: 0.167 ppt/day in 200 L = 34.2 g of salt,
    # 170.8 mL of the default 200 g/L brine
    assert _brine().brine_concentration == 200.0
    plan = R.brine_plan(_brine(), 34.5, None, 200.0, prudent=False)
    assert plan.need_ppt == pytest.approx(0.1667, abs=1e-4)
    assert plan.ml_per_day == pytest.approx(170.8, abs=0.1)
    weaker = R.brine_plan(_brine(brine_concentration=100), 34.5, None, 200.0, False)
    assert weaker.ml_per_day == pytest.approx(341.7, abs=0.1)
    assert not plan.capped
    # Prudent: half of the max rise (0.25)
    far = R.brine_plan(_brine(), 33.0, 0.05, 200.0, prudent=True)
    assert far.need_ppt == 0.25 and far.capped
    # Too salty: the loss is not compensated while the excess lasts
    salty = R.brine_plan(_brine(), 36.0, 0.05, 200.0, prudent=False)
    assert salty.need_ppt == 0.0
    # On target: only the loss
    steady = R.brine_plan(_brine(), 35.1, 0.05, 200.0, prudent=False)
    assert steady.need_ppt == pytest.approx(0.05)


def test_slot_dose() -> None:
    assert R.slot_dose(0.0, 12, 0.5) == (0.0, 0.0)
    # 6 mL/day in 12 doses: 0.5 mL carried, then dosed
    assert R.slot_dose(6.0, 12, 0.0) == (0.0, 0.5)
    dose, carry = R.slot_dose(6.0, 12, 0.5)
    assert dose == 1.0 and carry == pytest.approx(0.0)
    dose, carry = R.slot_dose(341.7, 12, 0.0)
    assert dose == 28.4 and carry == pytest.approx(0.075, abs=1e-3)


def test_parse_dt() -> None:
    assert R.parse_dt(None) is None
    assert R.parse_dt("x") is None
    assert R.parse_dt("2026-10-01T10:00:00") == T0
    assert R.parse_dt(T0.isoformat()) == T0


# =============================================================================
# Store
# =============================================================================


def test_head_state_round_trip_and_prune() -> None:
    state = R.HeadState.empty()
    state.settings.set("mode", "brine")
    state.daily = {"2026-01-01": 5.0, "2026-09-30": 6.0}
    state.measurements = [R.Measurement(T0, "salinity", 35.0)]
    state.proposal = R.compute_proposal(_assisted(), 7.3, 20.0, None, 0.1, T0)
    state.history = [{"at": "x"}] * 60
    state.samples = [(T0.timestamp(), 35.0)]
    state.day_sums = {f"2026-09-{d:02d}": (35.0, 1) for d in range(1, 21)}
    state.carry = 0.3
    state.next_slot = T0
    state.last_check = T0
    state.recal_since = T0
    state.deviation = "too_low"
    state.deviation_since = T0
    state.last_good_sample = T0
    again = R.HeadState.from_dict(state.as_dict())
    assert again.as_dict() == state.as_dict()
    state.prune(T0)
    assert list(state.daily) == ["2026-09-30"]
    assert len(state.history) == 50
    assert len(state.day_sums) == R.DAY_STATS_KEPT


def test_head_state_from_garbage() -> None:
    assert R.HeadState.from_dict(None).status == "off"
    state = R.HeadState.from_dict(
        {
            "daily": {"a": "x", "b": 2},
            "measurements": [None],
            "history": "x",
            "brine": {
                "samples": [[1, "x"], [1, 2, 3], [1.0, 35.0]],
                "day_sums": {"d": [1], "e": [35.0, 1]},
                "carry": "x",
                "deviation": 3,
            },
        }
    )
    assert state.daily == {"b": 2.0}
    assert state.samples == [(1.0, 35.0)]
    assert state.day_sums == {"e": (35.0, 1)}
    assert state.carry == 0.0 and state.deviation is None and state.history == []


async def test_store_saves_reloads_and_notifies(hass: HomeAssistant) -> None:
    store = R.RegulationStore(hass, "e1", [1, 2])
    await store.async_load()
    calls: list[int] = []
    remove = store.async_add_listener(lambda: calls.append(1))
    store.heads[1].settings.set("mode", "assisted")
    # A shared chemistry series is saved at the store level, not per head
    store.series("kh").append(R.Measurement(T0, "kh", 7.0))
    store.series("ca").append(R.Measurement(T0, "ca", 420.0))
    await store.async_save()
    store.async_delay_save()
    assert calls == [1, 1]
    remove()
    remove()
    store.notify()
    assert calls == [1, 1]
    again = R.RegulationStore(hass, "e1", [1, 2])
    await again.async_load()
    assert again.heads[1].settings.mode == "assisted"
    assert again.heads[2].settings.mode == "off"
    # The shared series read back by chemistry, bad keys ignored
    assert [m.value for m in again.series("kh")] == [7.0]
    assert [m.value for m in again.series("ca")] == [420.0]


def test_load_series_sorts_and_drops_bad() -> None:
    raw = [
        {"at": (T0 + timedelta(days=1)).isoformat(), "parameter": "kh", "value": 8.0},
        {"at": T0.isoformat(), "parameter": "kh", "value": 7.0},
        "garbage",
    ]
    assert [m.value for m in R._load_series(raw)] == [7.0, 8.0]


async def test_migrates_old_per_head_measurements(hass: HomeAssistant) -> None:
    """A store written before chemistry was tank-wide is folded and deduped."""
    old = R.RegulationStore(hass, "e_mig", [1, 2])
    await old.async_load()
    # Reach into the stored shape: results kept under each head, no chemistry
    raw = old._data()
    raw["heads"]["1"]["measurements"] = [
        R.Measurement(T0, "kh", 7.0).as_dict(),
        R.Measurement(T0 + timedelta(days=1), "ca", 420.0).as_dict(),
    ]
    raw["heads"]["2"]["measurements"] = [R.Measurement(T0, "kh", 7.0).as_dict()]
    del raw["chemistry"]
    await old._store.async_save(raw)

    migrated = R.RegulationStore(hass, "e_mig", [1, 2])
    await migrated.async_load()
    # The duplicate KH test on head 2 is dropped; CA kept
    assert [m.value for m in migrated.series("kh")] == [7.0]
    assert [m.value for m in migrated.series("ca")] == [420.0]
    # The per-head carrier is cleared after the fold
    assert migrated.heads[1].measurements == []


# =============================================================================
# Regulator: assisted mode
# =============================================================================


async def test_one_head_per_chemistry(hass: HomeAssistant) -> None:
    """Two heads cannot regulate the same chemistry in assisted mode."""
    regulator, _doser, _clock = await _regulator(hass)
    await regulator.async_set(1, "mode", "assisted")  # KH by default
    with pytest.raises(ValueError, match="kh is already regulated by head 1"):
        await regulator.async_set(2, "mode", "assisted")
    # On another chemistry head 2 is welcome
    await regulator.async_set(2, "parameter", "ca")
    await regulator.async_set(2, "mode", "assisted")
    assert regulator.head_state(2).settings.mode == "assisted"
    # And head 1 may not switch onto the chemistry head 2 now holds
    with pytest.raises(ValueError, match="ca is already regulated by head 2"):
        await regulator.async_set(1, "parameter", "ca")


async def test_measured_value_entry_point(hass: HomeAssistant) -> None:
    """The current reading and its origin, shared by chemistry."""
    regulator, _doser, _clock = await _regulator(hass)
    await regulator.async_set(1, "mode", "assisted")  # KH
    assert regulator.measured_value(1) == (None, None)
    regulator.store.series("kh").append(R.Measurement(T0, "kh", 7.4))
    assert regulator.measured_value(1) == (7.4, "manual")


async def test_assisted_flow(hass: HomeAssistant) -> None:
    regulator, doser, clock = await _regulator(hass)
    doser.data[DD(1)] = 20
    await regulator.async_set(1, "mode", "assisted")
    assert regulator.head_state(1).status == "not_configured"
    assert regulator.head_state(1).details["missing"] == ["tank_volume", "potency"]
    await regulator.async_set(1, "potency", 0.1)
    await regulator.async_set(1, "tank_volume", 100)
    await regulator.async_set(1, "target", 8.4)
    assert regulator.head_state(1).status == "waiting_data"

    # First test: the current dose is assumed to hold, plus a correction
    result = await regulator.async_record(1, 8.0)
    state = regulator.head_state(1)
    assert result == {"recorded": True, "suspect": False}
    assert state.status == "proposal" and state.proposal is not None
    assert state.proposal.dose == pytest.approx(20.9)
    assert doser.my_api.fetched[-1] == R.DAILY_LOG

    await regulator.async_dismiss(1)
    assert state.proposal is None and state.status == "in_range"
    assert state.history[-1]["action"] == "dismissed"
    # Nothing pending: nothing to apply or dismiss
    assert await regulator.async_apply(1) is None
    await regulator.async_dismiss(1)
    assert len(state.history) == 1

    # A week later: consumption 2.1 dKH/day, 1.1 dKH to regain by the next
    # test, a week ahead: 65 % of the 2.57 mL missing
    clock.advance(days=7)
    await regulator.async_record(1, 7.3)
    assert state.proposal is not None and state.proposal.dose == 21.7
    assert state.details["last_proposal"]["consumption"] == pytest.approx(2.1)
    assert await regulator.async_apply(1) == 21.7
    assert doser.data[DD(1)] == 21.7 and doser.pushed == [1] and doser.refreshes == 1
    assert state.history[-1] == {
        "at": clock().isoformat(),
        "from": 20.0,
        "to": 21.7,
        "action": "applied",
    }
    assert state.status == "in_range"


async def test_assisted_suspect_then_confirmed(hass: HomeAssistant) -> None:
    regulator, doser, clock = await _regulator(hass)
    doser.data[DD(1)] = 20
    await regulator.async_set(1, "mode", "assisted")
    await regulator.async_set(1, "potency", 0.1)
    await regulator.async_set(1, "tank_volume", 100)
    await regulator.async_record(1, 8.0)
    clock.advance(days=7)
    await regulator.async_record(1, 7.3)
    # Predicted 7.3 + 14 - 14.7 = 6.6: 9.0 is far off
    clock.advance(days=7)
    result = await regulator.async_record(1, 9.0)
    state = regulator.head_state(1)
    assert result["suspect"] and state.status == "retest_suggested"
    assert state.proposal is None
    # The retest agrees: the jump was real
    clock.advance(hours=1)
    result = await regulator.async_record(1, 9.1)
    assert not result["suspect"]
    assert not any(m.suspect for m in regulator.series(1))
    assert state.status in ("proposal", "in_range")


async def test_assisted_other_parameter_and_garbage(hass: HomeAssistant) -> None:
    regulator, _doser, _clock = await _regulator(hass)
    await regulator.async_set(1, "mode", "assisted")
    await regulator.async_set(1, "potency", 0.1)
    await regulator.async_set(1, "tank_volume", 100)
    # Another parameter: kept, no proposal
    await regulator.async_record(1, 420.0, "ca")
    state = regulator.head_state(1)
    assert state.proposal is None and state.status == "waiting_data"
    with pytest.raises(ValueError):
        await regulator.async_record(1, 1.0, "zinc")
    # The typed-in value is used when none is given; no dose set: proposal
    # from the correction only
    await regulator.async_set(1, "measurement", 7.0)
    await regulator.async_record(1)
    assert regulator.store.series("kh")[-1].value == 7.0
    assert state.proposal is not None and state.proposal.current == 0.0


async def test_assisted_without_volume_proposes_nothing(hass: HomeAssistant) -> None:
    regulator, _doser, _clock = await _regulator(hass)
    await regulator.async_set(1, "mode", "assisted")
    regulator._propose(1)
    assert regulator.head_state(1).proposal is None
    await regulator.async_set(1, "potency", 0.1)
    await regulator.async_set(1, "tank_volume", 100)
    regulator._propose(1)  # no measurement yet
    assert regulator.head_state(1).proposal is None


async def test_bundle_regulates_head_1_on_calcium_only(hass: HomeAssistant) -> None:
    regulator, doser, _clock = await _regulator(hass)
    await regulator.async_set(1, "mode", "assisted")
    await regulator.async_set(1, "parameter", "mg")
    await regulator.async_set(2, "mode", "assisted")
    doser.data[BUNDLE] = True
    # Set before the bundle: head 2 and a head 1 on another parameter wait
    regulator.refresh_status(1)
    regulator.refresh_status(2)
    assert regulator.head_state(1).status == "bundle"
    assert regulator.head_state(2).status == "bundle"
    # Only head 1, in assisted mode, on the calcium
    with pytest.raises(ValueError):
        await regulator.async_set(2, "mode", "assisted")
    with pytest.raises(ValueError):
        await regulator.async_set(1, "mode", "brine")
    with pytest.raises(ValueError):
        await regulator.async_set(1, "parameter", "kh")
    await regulator.async_set(1, "mode", "assisted")
    state = regulator.head_state(1)
    assert state.settings.parameter == "ca"
    assert state.status == "not_configured"
    # Turning a head off is always possible
    await regulator.async_set(2, "mode", "off")
    assert regulator.head_state(2).status == "off"
    # A brine head is not run while bundled
    put_brine(doser)
    with pytest.raises(ValueError, match="assisted mode only"):
        await regulator.async_set(1, "mode", "brine")
    regulator.head_state(1).settings.mode = "brine"
    await regulator._async_tick()
    assert regulator.head_state(1).status == "bundle"


async def test_daily_log_sync(hass: HomeAssistant) -> None:
    regulator, doser, clock = await _regulator(hass, (1, 4))
    await regulator.async_sync_daily_log()
    assert regulator.head_state(1).daily == {}
    clock.at = datetime(2025, 11, 21, 12, tzinfo=UTC)
    doser.data[LOG] = json.loads(
        (FIXTURES / "DOSE4" / "daily-log" / "data").read_text()
    )
    await regulator.async_sync_daily_log()
    assert len(regulator.head_state(4).daily) == 7


async def test_scheduled_dose(hass: HomeAssistant) -> None:
    regulator, doser, _clock = await _regulator(hass)
    doser.data[DD(1)] = 12
    assert regulator.scheduled_dose(1) == 12
    doser.data[ENABLED(1)] = False
    assert regulator.scheduled_dose(1) == 0


# =============================================================================
# Regulator: tank volume
# =============================================================================


def test_cloud_volume_l() -> None:
    assert R.cloud_volume_l({"net_water_volume": 330, "water_volume": 400}) == 330.0
    assert R.cloud_volume_l({"net_water_volume": 0, "water_volume": 400}) == 400.0
    assert R.cloud_volume_l(
        {"net_water_volume": 100, "measuring_unit": "gallons"}
    ) == pytest.approx(378.5)
    assert R.cloud_volume_l({}) is None


REEFTANK_UID = "aq1_water_volume"


async def test_reeftank_volume(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    from custom_components.redsea import websocket

    regulator, _doser, _clock = await _regulator(hass)
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    regulator.device._entry = entry  # type: ignore[attr-defined]
    dev_reg = dr.async_get(hass)
    doser = dev_reg.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "HWID")}
    )
    head = dev_reg.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "HWID_head_2")}
    )
    aquariums: list[dict[str, Any]] = [
        {"uid": "cloud-1", "device_ids": [doser.id], "net_water_volume": 300}
    ]
    monkeypatch.setattr(websocket, "cloud_aquariums", lambda hass: aquariums)
    ent_reg = er.async_get(hass)
    tank = ent_reg.async_get_or_create(
        "sensor", "reeftank", REEFTANK_UID, suggested_object_id="tank_water_volume"
    )
    # Other reeftank sensors and integrations are ignored
    ent_reg.async_get_or_create(
        "sensor", "reeftank", "aq1_fish", suggested_object_id="tank_fish"
    )
    hass.states.async_set("sensor.tank_fish", "8", {"device_ids": [doser.id]})
    ent_reg.async_get_or_create(
        "sensor", "other", REEFTANK_UID, suggested_object_id="other_volume"
    )
    hass.states.async_set("sensor.other_volume", "999", {"device_ids": [doser.id]})

    def tank_state(value: str, **attributes: Any) -> None:
        hass.states.async_set(tank.entity_id, value, attributes)

    # Registered but no state yet: the cloud volume
    assert regulator.volume(1) == (300.0, "cloud")
    tank_state("425", device_ids=["someone_else"], cloud=None)
    assert regulator.volume(1) == (300.0, "cloud")
    # A head placed on the aquarium's views
    tank_state("425", device_ids=[head.id])
    assert regulator.volume(1) == (425.0, "reeftank")
    # The doser itself placed
    tank_state("426", device_ids=[doser.id])
    assert regulator.volume(1) == (426.0, "reeftank")
    # Linked to the doser's cloud aquarium only
    tank_state("427", cloud={"provider": "redsea", "uid": "cloud-1"})
    assert regulator.volume(1) == (427.0, "reeftank")
    tank_state("427", cloud={"provider": "other", "uid": "cloud-1"})
    assert regulator.volume(1) == (300.0, "cloud")
    # Unknown, unset or zero volume: the cloud volume
    for value in ("unknown", "0", "nan"):
        tank_state(value, device_ids=[doser.id])
        assert regulator.volume(1) == (300.0, "cloud")
    # Without cloud aquarium, reeftank still works through the devices
    aquariums.clear()
    tank_state("428", device_ids=[doser.id], cloud={"provider": "redsea", "uid": "x"})
    assert regulator.volume(1) == (428.0, "reeftank")
    # The user's value wins
    await regulator.async_set(1, "tank_volume", 250)
    assert regulator.volume(1) == (250.0, "user")


async def test_reeftank_measurement(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A head reads its chemistry from the reeftank sensor of its aquarium."""
    from custom_components.redsea import websocket

    regulator, _doser, _clock = await _regulator(hass, (1,))
    await regulator.async_set(1, "mode", "assisted")  # KH by default
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    regulator.device._entry = entry  # type: ignore[attr-defined]
    dev_reg = dr.async_get(hass)
    doser = dev_reg.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "HWID")}
    )
    aquariums: list[dict[str, Any]] = [{"uid": "cloud-1", "device_ids": [doser.id]}]
    monkeypatch.setattr(websocket, "cloud_aquariums", lambda hass: aquariums)
    ent_reg = er.async_get(hass)
    sensor = ent_reg.async_get_or_create(
        "sensor", "reeftank", "aq1_kh", suggested_object_id="tank_kh"
    )
    # Another chemistry of the same aquarium is not this parameter
    ent_reg.async_get_or_create(
        "sensor", "reeftank", "aq1_ca", suggested_object_id="tank_ca"
    )
    hass.states.async_set(
        "sensor.tank_ca", "430", {"reef_parameter": "ca", "device_ids": [doser.id]}
    )
    # Another integration marking the same parameter is ignored
    ent_reg.async_get_or_create(
        "sensor", "other", "x_kh", suggested_object_id="other_kh"
    )
    hass.states.async_set(
        "sensor.other_kh", "9", {"reef_parameter": "kh", "device_ids": [doser.id]}
    )

    def kh(value: str, **attributes: Any) -> None:
        hass.states.async_set(
            sensor.entity_id, value, {"reef_parameter": "kh", **attributes}
        )

    # No state yet, then placed on no view of the aquarium: nothing
    assert regulator.reeftank_measurement("kh") is None
    kh("8.2", device_ids=["someone_else"], cloud=None)
    assert regulator.reeftank_measurement("kh") is None
    # The doser placed on the aquarium
    kh("8.2", device_ids=[doser.id])
    assert regulator.reeftank_measurement("kh") == 8.2
    # Linked to the doser's cloud aquarium only
    kh("8.3", cloud={"provider": "redsea", "uid": "cloud-1"})
    assert regulator.reeftank_measurement("kh") == 8.3
    # Non-numeric and nan are skipped
    for bad in ("unknown", "nan"):
        kh(bad, device_ids=[doser.id])
        assert regulator.reeftank_measurement("kh") is None
    # measured_value prefers the reeftank sensor over the manual series
    regulator.store.series("kh").append(R.Measurement(T0, "kh", 7.0))
    assert regulator.measured_value(1) == (7.0, "manual")
    kh("8.4", device_ids=[doser.id])
    assert regulator.measured_value(1) == (8.4, "reeftank")


async def test_cloud_volume(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    from custom_components.redsea import websocket

    regulator, _doser, _clock = await _regulator(hass)
    assert regulator.volume(1) == (None, None)
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    regulator.device._entry = entry  # type: ignore[attr-defined]
    assert regulator.volume(1) == (None, None)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "HWID")}
    )
    aquariums: list[dict[str, Any]] = [
        {"device_ids": ["other"], "net_water_volume": 50},
        {
            "device_ids": [device.id],
            "net_water_volume": 100,
            "measuring_unit": "gallons",
        },
    ]
    monkeypatch.setattr(websocket, "cloud_aquariums", lambda hass: aquariums)
    assert regulator.volume(1) == (378.5, "cloud")
    aquariums[1] = {
        "device_ids": [device.id],
        "net_water_volume": None,
        "water_volume": 300,
    }
    assert regulator.volume(1) == (300.0, "cloud")
    aquariums[1] = {"device_ids": [device.id]}
    assert regulator.volume(1) == (None, None)
    await regulator.async_set(1, "tank_volume", 250)
    assert regulator.volume(1) == (250.0, "user")


# =============================================================================
# Regulator: brine
# =============================================================================


SENSOR = "sensor.tank_salinity"


async def _brine_regulator(
    hass: HomeAssistant, salinity: str = "34.5"
) -> tuple[R.DoseRegulator, FakeDoser, Clock]:
    regulator, doser, clock = await _regulator(hass)
    put_brine(doser)
    hass.states.async_set(SENSOR, salinity, {"unit_of_measurement": "ppt"})
    await regulator.async_set(1, "mode", "brine")
    await regulator.async_set(1, "salinity_source", SENSOR)
    await regulator.async_set(1, "tank_volume", 200)
    await regulator.async_set(1, "brine_concentration", 100)
    return regulator, doser, clock


SCHEDULE = "$.sources[?(@.name=='/head/1/settings')].data.schedule_enabled"


async def test_brine_mode_stops_the_head_schedule(hass: HomeAssistant) -> None:
    """The brine is dosed by Home Assistant alone: its schedule goes off."""
    regulator, doser, _ = await _regulator(hass)
    put_brine(doser)
    doser.data[SCHEDULE] = True
    await regulator.async_set(1, "mode", "brine")
    assert doser.data[SCHEDULE] is False
    assert doser.pushed == [1]
    assert doser.refreshes == 1
    # Already off: nothing pushed again
    await regulator.async_set(1, "mode", "off")
    await regulator.async_set(1, "mode", "brine")
    assert doser.pushed == [1]
    # Leaving the brine mode leaves the schedule alone
    await regulator.async_set(1, "mode", "off")
    assert doser.data[SCHEDULE] is False


async def _ticks(regulator: R.DoseRegulator, clock: Clock, count: int) -> None:
    for _ in range(count):
        clock.advance(minutes=10)
        await regulator._async_tick()


async def test_brine_flow(hass: HomeAssistant) -> None:
    regulator, doser, clock = await _brine_regulator(hass)
    state = regulator.head_state(1)
    # Sampled as soon as the sensor is chosen
    assert state.status == "waiting_data"
    assert state.details["samples"] == 1
    assert state.details["samples_needed"] == R.MIN_SAMPLES
    await _ticks(regulator, clock, 4)
    assert state.status == "waiting_data" and doser.doses == []
    await _ticks(regulator, clock, 1)
    # 0.5 ppt short, never checked (prudent: max 0.25 ppt/day): 0.167
    # ppt/day = 341.7 mL/day, 12 doses of 28.4 mL
    assert state.status == "regulating"
    assert state.details["prudent"] is True
    assert state.details["plan_ml_day"] == pytest.approx(341.7)
    assert doser.doses == [(1, 28.4)]
    assert state.details["last_dose"]["ml"] == 28.4
    # Not due again before 2 hours
    await _ticks(regulator, clock, 3)
    assert len(doser.doses) == 1
    await _ticks(regulator, clock, 9)
    assert len(doser.doses) == 2
    # Switched back on by the user, the head's own schedule doses part of
    # it already
    doser.data[SCHEDULE] = True
    doser.data[DD(1)] = 341.7
    clock.advance(hours=2)
    await regulator._async_tick()
    assert len(doser.doses) == 2
    # A refused dose is kept for the next slot
    doser.data[DD(1)] = 0
    doser.dose_ok = False
    carry = state.carry
    clock.advance(hours=2)
    await regulator._async_tick()
    assert state.carry == pytest.approx(carry + 28.47, abs=0.01)


async def test_brine_glitch_and_day_rollover(hass: HomeAssistant) -> None:
    regulator, doser, clock = await _brine_regulator(hass)
    await _ticks(regulator, clock, 6)
    state = regulator.head_state(1)
    hass.states.async_set(SENSOR, "38.0", {"unit_of_measurement": "ppt"})
    await _ticks(regulator, clock, 1)
    # The first sample, then 6 ticks: the glitch is not kept
    assert len(state.samples) == 7
    fetched = len(doser.my_api.fetched)
    clock.advance(days=1)
    await regulator._async_tick()
    assert len(doser.my_api.fetched) == fetched + 1


async def test_brine_source_lost(hass: HomeAssistant) -> None:
    regulator, _doser, clock = await _brine_regulator(hass)
    await _ticks(regulator, clock, 6)
    state = regulator.head_state(1)
    events: list[Any] = []
    hass.bus.async_listen(R.EVENT_ALARM, events.append)
    hass.states.async_set(SENSOR, "unavailable")
    await _ticks(regulator, clock, 4)
    assert state.status == "source_unavailable" and state.alarm is None
    await _ticks(regulator, clock, 12)
    assert state.alarm == "source_unavailable"
    await hass.async_block_till_done()
    assert events[0].data == {
        "device": "Doser",
        "serial": "SER",
        "head": 1,
        "alarm": "source_unavailable",
    }


async def test_brine_sensor_never_readable(hass: HomeAssistant) -> None:
    regulator, doser, _clock = await _regulator(hass)
    put_brine(doser)
    await regulator.async_set(1, "mode", "brine")
    await regulator.async_set(1, "tank_volume", 200)
    assert regulator.head_state(1).details["missing"] == ["salinity_source"]
    await regulator.async_set(1, "salinity_source", "sensor.nothing")
    assert regulator.head_state(1).status == "source_unavailable"
    assert regulator.read_salinity(2) is None


def _fresh_samples(regulator: R.DoseRegulator, clock: Clock, ppt: float) -> None:
    state = regulator.head_state(1)
    state.samples = [(clock().timestamp(), ppt)] * R.MIN_SAMPLES
    state.last_good_sample = clock()


async def test_brine_too_salty(hass: HomeAssistant) -> None:
    regulator, doser, clock = await _brine_regulator(hass)
    state = regulator.head_state(1)
    _fresh_samples(regulator, clock, 36.0)
    regulator.refresh_status(1)
    assert state.status == "too_salty" and state.alarm is None
    clock.advance(hours=25)
    _fresh_samples(regulator, clock, 36.0)
    regulator.refresh_status(1)
    assert state.alarm == "too_salty"
    # No brine while too salty
    await regulator._async_tick()
    assert doser.doses == []
    # Back on target: the deviation ends
    _fresh_samples(regulator, clock, 35.0)
    regulator.refresh_status(1)
    assert state.status == "regulating" and state.deviation is None


async def test_brine_cannot_compensate_keeps_dosing(hass: HomeAssistant) -> None:
    regulator, doser, clock = await _brine_regulator(hass)
    state = regulator.head_state(1)
    _fresh_samples(regulator, clock, 34.0)
    regulator.refresh_status(1)
    assert state.status == "regulating"
    clock.advance(days=3)
    _fresh_samples(regulator, clock, 34.0)
    regulator.refresh_status(1)
    assert state.status == "cannot_compensate"
    assert state.alarm == "cannot_compensate"
    assert state.details["capped"] is True
    hass.states.async_set(SENSOR, "34.0", {"unit_of_measurement": "ppt"})
    await regulator._async_tick()
    assert len(doser.doses) == 1


async def test_brine_loss_from_days(hass: HomeAssistant) -> None:
    regulator, _doser, clock = await _brine_regulator(hass)
    state = regulator.head_state(1)
    state.day_sums = {
        "2026-09-29": (35.0 * 10, 10),
        "2026-09-30": (35.05 * 10, 10),
        "2026-10-01": (99.0, 1),  # today: left out
    }
    state.daily = {"2026-09-30": 205.0}
    assert regulator.loss(1) == pytest.approx(0.05)
    await regulator.async_set(1, "tank_volume", 0)
    assert regulator.loss(1) is None
    assert clock() == T0


async def test_refractometer_check(hass: HomeAssistant) -> None:
    regulator, _doser, clock = await _brine_regulator(hass)
    state = regulator.head_state(1)
    result = await regulator.async_record(1, 34.8)
    assert result == {
        "recorded": True,
        "checked": True,
        "within": True,
        "probe": 34.5,
        "gap": -0.3,
    }
    assert state.last_check == clock() and not regulator.prudent(1)
    assert regulator.store.series("salinity")[-1].source == "refractometer"
    # Out of tolerance: recalibration needed, the regulation pauses
    clock.advance(days=30)
    result = await regulator.async_record(1, 36.0)
    assert result["within"] is False
    assert state.status == "recalibration_required"
    assert state.alarm == "recalibration_required"
    # A good check clears it
    clock.advance(hours=1)
    await regulator.async_record(1, 34.6)
    assert state.recal_since is None
    # Not sampled for 30 days: the regulation starts over
    await regulator._async_tick()
    assert state.status == "waiting_data"
    # No probe reading: recorded, not checked
    hass.states.async_set(SENSOR, "unavailable")
    result = await regulator.async_record(1, 35.0)
    assert result == {"recorded": True, "checked": False}


async def test_refractometer_check_drives_the_probe_tasks(hass: HomeAssistant) -> None:
    regulator, _doser, clock = await _regulator(hass)
    maintenance = MaintenanceStore(hass, "control")
    await maintenance.async_load()
    control = MagicMock(spec=ReefControlCoordinator)
    control.serial = "CTRL"
    control.maintenance = maintenance
    control.get_data.return_value = [
        "junk",
        {"uid": "0x0032B", "type": "ph"},
        {"uid": "zz", "type": "ec"},
        {"uid": "0x0032B", "type": "ec"},
    ]
    # Another hub first: its probes are not the source
    another = MagicMock(spec=ReefControlCoordinator)
    another.serial = "OTHER"
    hass.data.setdefault(DOMAIN, {})["another"] = another
    hass.data[DOMAIN]["control"] = control
    hass.data[DOMAIN]["doser"] = object()
    ent_reg = er.async_get(hass)
    probe = ent_reg.async_get_or_create(
        "sensor", DOMAIN, "CTRL_probe_ec_0x0032b_ppt", suggested_object_id="ctrl_ppt"
    )
    other = ent_reg.async_get_or_create(
        "sensor", "other", "x", suggested_object_id="other_ppt"
    )
    for entity_id in (probe.entity_id, other.entity_id):
        hass.states.async_set(entity_id, "34.5", {"unit_of_measurement": "ppt"})
    put_brine(regulator.device)
    await regulator.async_set(1, "mode", "brine")
    await regulator.async_set(1, "tank_volume", 200)
    await regulator.async_set(1, "salinity_source", probe.entity_id)
    sub_id = int("0x0032B", 16)

    await regulator.async_record(1, 34.7)
    assert maintenance.get_last_reset("CTRL", sub_id, REFRACTOMETER_TASK) == clock()

    clock.advance(days=1)
    await regulator.async_record(1, 37.0)
    state = regulator.head_state(1)
    assert state.status == "recalibration_required"
    # Calibrating the probe with a solution clears it
    await maintenance.async_record_reset(
        "CTRL", sub_id, CALIBRATION_TASKS["ec"], clock() + timedelta(minutes=5)
    )
    regulator.refresh_status(1)
    assert state.recal_since is None

    # A probe whose uid cannot be parsed, a sensor of another integration
    control.get_data.return_value = [{"uid": "zz", "type": "ec"}]
    zz = ent_reg.async_get_or_create("sensor", DOMAIN, "CTRL_probe_ec_zz_ppt")
    await regulator.async_set(1, "salinity_source", zz.entity_id)
    assert regulator._probe_of_source(1) is None
    await regulator.async_set(1, "salinity_source", other.entity_id)
    assert regulator._probe_of_source(1) is None
    control.get_data.return_value = None
    await regulator.async_set(1, "salinity_source", probe.entity_id)
    assert regulator._probe_of_source(1) is None
    assert not regulator._probe_calibrated_since(1, clock())
    # A probe without maintenance store
    control.get_data.return_value = [{"uid": "0x0032B", "type": "ec"}]
    control.maintenance = None
    assert not regulator._probe_calibrated_since(1, clock())
    await regulator._async_reset_probe_check()


async def test_start_and_stop(hass: HomeAssistant) -> None:
    regulator, doser, _clock = await _regulator(hass)
    await regulator.async_start()
    assert doser.my_api.fetched == [R.DAILY_LOG]
    assert regulator._unsubs
    assert len(doser.listeners) == 1
    regulator.async_stop()
    assert not regulator._unsubs
    assert doser.listeners == []
    # The real clock
    assert R.DoseRegulator.now(regulator).tzinfo is not None


async def test_supplement_change_seen_at_once(hass: HomeAssistant) -> None:
    """The brine put on a head after start: its modes and status follow on
    the next read of the doser, without waiting for a regulation change."""
    regulator, doser, _clock = await _regulator(hass)
    await regulator.async_set(1, "mode", "assisted")
    await regulator.async_start()
    notified: list[bool] = []
    regulator.store.async_add_listener(lambda: notified.append(True))
    (listener,) = doser.listeners
    # Nothing changed on the doser: nothing to tell
    listener()
    assert notified == []
    put_brine(doser)
    listener()
    assert notified == [True]
    assert regulator.modes(1) == ["off", "brine"]
    assert regulator.head_state(1).status == "not_configured"
    assert regulator.head_state(1).details == {"missing": ["supplement"]}
    listener()
    assert notified == [True]
    regulator.async_stop()


FOUNDATION_B = "76830db3-a0bd-459a-9974-76a57d026893"
COLORS_A = "93e742b0-67c9-4800-9aa9-212e52532343"


def test_potency_of_the_red_sea_supplements() -> None:
    from custom_components.redsea.supplements import supplement_potency, supplements

    catalog = supplements(None)
    potency: dict[str, tuple[str, float]] = {}
    for s in catalog:
        value = supplement_potency(None, s["uid"])
        if value is not None:
            potency[s["uid"]] = value
    names = {s["uid"]: s["name"] for s in catalog}
    brands = {s["uid"]: s["brand_name"] for s in catalog}
    red_sea = {names[uid]: v for uid, v in potency.items() if brands[uid] == "Red Sea"}
    assert red_sea == {
        "Calcium (Foundation A)": ("ca", 2.0),
        "KH/Alkalinity (Foundation B)": ("kh", 0.1),
        "Magnesium (Foundation C)": ("mg", 1.0),
        "Iodine (Colors A)": ("i", 0.03),
        "Potassium (Colors B)": ("k", 1.75),
        "Iron (Colors C)": ("fe", 0.02),
    }
    assert len(potency) == 20
    # Every one in the list, its parameter the one its short name tells
    short = {s["uid"]: s["short_name"].strip().lower() for s in catalog}
    for uid, (parameter, value) in potency.items():
        assert short[uid] == parameter, names[uid]
        assert value > 0 and value == round(value, 3)
        assert parameter in catalog_tables.assisted_parameters()
    # Converted from 1 US gallon: Reef Code B, 2.22 dKH/mL/gal
    assert potency["fb5347b5-9764-445e-ac6a-513700f6740d"] == ("kh", 0.084)
    # Unknown, empty or unverified: no potency
    assert supplement_potency(None, None) is None
    assert supplement_potency(None, "does-not-exist") is None
    assert supplement_potency(None, "0e63ba83-3ec4-445e-a3dd-7f2dbdc7f964") is None


async def test_assisted_mode_takes_the_potency_of_the_supplement(
    hass: HomeAssistant,
) -> None:
    regulator, doser, _clock = await _regulator(hass)
    doser.data[SUPPLEMENT(1)] = COLORS_A
    await regulator.async_set(1, "mode", "assisted")
    settings = regulator.head_state(1).settings
    # Regulated on what it raises, with its potency
    assert (settings.parameter, settings.target, settings.potency) == ("i", 0.06, 0.03)
    # Set by the user: kept
    await regulator.async_set(1, "potency", 0.05)
    await regulator.async_set(1, "mode", "off")
    await regulator.async_set(1, "mode", "assisted")
    assert settings.potency == 0.05
    # Back to 0: the supplement's again
    await regulator.async_set(1, "potency", 0)
    assert settings.potency == 0.03
    # Another parameter: nothing to give
    await regulator.async_set(1, "parameter", "kh")
    assert settings.potency == 0.03
    await regulator.async_set(1, "potency", 0)
    assert settings.potency == 0
    # Head 1 steps aside so head 2 can take the default chemistry
    await regulator.async_set(1, "mode", "off")
    # An unknown supplement: the parameter stays as it was
    doser.data[SUPPLEMENT(2)] = "unknown"
    await regulator.async_set(2, "mode", "assisted")
    assert regulator.head_state(2).settings.parameter == "kh"
    assert regulator.head_state(2).settings.potency == 0


async def test_potency_given_at_start_proposes(hass: HomeAssistant) -> None:
    """A head regulated without potency (KH with two tests): the potency of
    its Red Sea supplement at start, and a proposal at once."""
    regulator, doser, clock = await _regulator(hass)
    doser.data[DD(1)] = 20
    await regulator.async_set(1, "mode", "assisted")
    await regulator.async_set(1, "target", 8.4)
    await regulator.async_set(1, "tank_volume", 100)
    await regulator.async_record(1, 8.0)
    clock.advance(days=7)
    await regulator.async_record(1, 7.3)
    assert regulator.head_state(1).status == "not_configured"
    doser.data[SUPPLEMENT(1)] = FOUNDATION_B
    saved: list[bool] = []
    original = regulator.store.async_save

    async def _save() -> None:
        saved.append(True)
        await original()

    regulator.store.async_save = _save  # type: ignore[method-assign]
    await regulator.async_start()
    state = regulator.head_state(1)
    assert state.settings.potency == 0.1 and saved
    assert state.status == "proposal" and state.proposal is not None
    regulator.async_stop()


async def test_supplement_put_on_later_gives_its_potency(hass: HomeAssistant) -> None:
    regulator, doser, _clock = await _regulator(hass)
    await regulator.async_set(1, "mode", "assisted")
    await regulator.async_start()
    (listener,) = doser.listeners
    doser.data[SUPPLEMENT(1)] = FOUNDATION_B
    listener()
    await hass.async_block_till_done()
    assert regulator.head_state(1).settings.potency == 0.1
    # Another one, not raising KH: nothing more
    doser.data[SUPPLEMENT(1)] = COLORS_A
    listener()
    assert regulator.head_state(1).settings.potency == 0.1
    regulator.async_stop()


async def test_assisted_review_cases(hass: HomeAssistant) -> None:
    regulator, doser, clock = await _regulator(hass)
    doser.data[DD(1)] = 20
    await regulator.async_set(1, "mode", "assisted")
    await regulator.async_set(1, "potency", 0.1)
    await regulator.async_set(1, "tank_volume", 100)
    await regulator.async_record(1, 8.0)
    state = regulator.head_state(1)
    # A new target makes a new proposal at once
    await regulator.async_set(1, "target", 8.0)
    # In range, the dose holding it: the current dose is confirmed
    assert state.proposal is not None and state.proposal.confirmed
    assert state.proposal.dose == 20.0 and state.status == "dose_confirmed"
    await regulator.async_set(1, "target", 8.6)
    assert state.proposal is not None and state.proposal.target == 8.6

    clock.advance(days=7)
    await regulator.async_record(1, 7.3)
    clock.advance(days=7)
    await regulator.async_record(1, 9.0)
    assert state.status == "retest_suggested"
    # A test of another parameter afterwards does not lift the doubt
    clock.advance(hours=1)
    await regulator.async_record(1, 420.0, "ca")
    regulator._propose(1)
    assert state.proposal is None

    # A back-dated result is not checked against a later one
    result = await regulator.async_record(1, 20.0, "kh", T0 - timedelta(days=1))
    assert result["suspect"] is False
    assert regulator.store.series("kh")[0].value == 20.0


async def test_tick_refreshes_assisted_heads(hass: HomeAssistant) -> None:
    regulator, _doser, _clock = await _regulator(hass)
    await regulator.async_set(1, "mode", "assisted")
    await regulator.async_set(1, "potency", 0.1)
    state = regulator.head_state(1)
    assert state.status == "not_configured"
    # The volume becomes known (here set behind the regulator's back)
    state.settings.tank_volume = 100
    await regulator._async_tick()
    assert state.status == "waiting_data"


async def test_brine_only_with_the_brine_supplement(hass: HomeAssistant) -> None:
    from custom_components.redsea.supplements import supplements

    # The brine of the regulation is the one of the supplements catalog
    assert any(s["uid"] == R.BRINE_SUPPLEMENT_UID for s in supplements(hass))
    regulator, doser, clock = await _regulator(hass)
    assert regulator.modes(1) == ["off", "assisted"]
    with pytest.raises(ValueError, match="brine supplement"):
        await regulator.async_set(1, "mode", "brine")
    put_brine(doser)
    assert regulator.modes(1) == ["off", "brine"]
    with pytest.raises(ValueError, match="not available"):
        await regulator.async_set(1, "mode", "assisted")
    await regulator.async_set(1, "mode", "brine")
    # The brine is removed from the head: the regulation stops
    doser.data[SUPPLEMENT(1)] = "null"
    hass.states.async_set(SENSOR, "34.5", {"unit_of_measurement": "ppt"})
    await regulator.async_set(1, "salinity_source", SENSOR)
    state = regulator.head_state(1)
    assert state.status == "not_configured"
    assert state.details == {"missing": ["supplement"]}
    clock.advance(minutes=10)
    await regulator._async_tick()
    assert state.samples == [] and doser.doses == []
    # Turning it off is always possible
    await regulator.async_set(1, "mode", "off")
    assert state.status == "off"


# =============================================================================
# Test kits, nutrient reducers, history editing
# =============================================================================


def test_titration_kits() -> None:
    T = catalog_tables
    assert T.test_options("mg") == [
        "manual",
        "red-sea-foundation-pro-mg",
        "salifert-mg-profi",
    ]
    assert T.test_options("fe") == ["manual"]
    assert T.test_value("manual", 0.5) is None
    assert T.test_value("red-sea-foundation-pro-kh", 0.4) == pytest.approx(5.6)
    assert T.test_value("red-sea-foundation-pro-ca", 0.86) == pytest.approx(430.0)
    assert T.test_value("salifert-kh-profi", 0.5) == pytest.approx(8.0)
    # The amount used, 1500 ppm per mL
    assert T.test_value("salifert-mg-profi", 0.1) == pytest.approx(150.0)
    with pytest.raises(ValueError, match="unknown water test"):
        T.test_value("acme-kh", 1)
    with pytest.raises(ValueError, match="negative"):
        T.test_value("red-sea-foundation-pro-kh", -1)
    # Nothing is guessed beyond the table
    with pytest.raises(ValueError, match="table covers 0 to 1 ml"):
        T.test_value("salifert-ca-profi", 1.2)
    with pytest.raises(ValueError, match="table covers"):
        T.test_value("red-sea-foundation-pro-kh", 1.2)


def test_settings_test_kit() -> None:
    settings = R.HeadSettings()
    assert settings.kit_measurement() is None
    settings.set("test_kit", "red-sea-foundation-pro-kh")
    settings.set("reagent_ml", 0.6)
    # Rounded to the step of the parameter
    assert settings.kit_measurement() == 8.4
    with pytest.raises(ValueError, match="does not test"):
        settings.set("test_kit", "red-sea-foundation-pro-ca")
    with pytest.raises(ValueError, match="does not test"):
        settings.set("test_kit", "nope")
    # Another test: the former reading is dropped
    settings.set("test_kit", "salifert-kh-profi")
    assert settings.reagent_ml == 0.0
    settings.set("test_kit", "salifert-kh-profi")
    settings.set("reagent_ml", 0.25)
    # Read back from the store
    again = R.HeadSettings.from_dict(settings.as_dict())
    assert (again.test_kit, again.reagent_ml) == ("salifert-kh-profi", 0.25)
    # Ids of the former built-in kits are migrated
    legacy = settings.as_dict() | {"test_kit": "salifert_kh"}
    assert R.HeadSettings.from_dict(legacy).test_kit == "salifert-kh-profi"
    settings.set("parameter", "ca")
    assert (settings.test_kit, settings.reagent_ml) == ("manual", 0.0)
    # Ca keeps a test of its own across a parameter change to itself
    settings.set("test_kit", "red-sea-foundation-pro-ca")
    settings.set("parameter", "ca")
    assert settings.test_kit == "red-sea-foundation-pro-ca"
    settings.set("reagent_ml", 1.0)
    assert settings.kit_measurement() == 500.0


def test_settings_remember_the_test_of_each_parameter() -> None:
    settings = R.HeadSettings()
    settings.set("test_kit", "red-sea-foundation-pro-kh")
    settings.set("parameter", "ca")
    assert settings.test_kit == "manual"
    settings.set("test_kit", "salifert-ca-profi")
    settings.set("reagent_ml", 0.5)
    # Back to the first parameter: its test comes back, the reading does not
    settings.set("parameter", "kh")
    assert (settings.test_kit, settings.reagent_ml) == (
        "red-sea-foundation-pro-kh",
        0.0,
    )
    settings.set("parameter", "ca")
    assert settings.test_kit == "salifert-ca-profi"
    # A remembered test the catalog no longer has is not brought back
    settings.last_tests["mg"] = "gone"
    settings.set("parameter", "mg")
    assert settings.test_kit == "manual"
    # Kept in the store, with the ids of former kits migrated
    raw = settings.as_dict() | {"last_tests": {"kh": "salifert_kh"}}
    assert R.HeadSettings.from_dict(raw).last_tests == {"kh": "salifert-kh-profi"}
    with pytest.raises(ValueError, match="last_tests"):
        settings.set("last_tests", ["kh"])
    with pytest.raises(ValueError, match="last_tests"):
        settings.set("last_tests", {"kh": 3})


async def test_record_with_a_test_and_an_amount(hass: HomeAssistant) -> None:
    regulator, _doser, _clock = await _regulator(hass, (1,))
    await regulator.async_set(1, "mode", "assisted")
    # 0.5 mL of the Red Sea KH test: 7 dKH
    result = await regulator.async_record(
        1, test="red-sea-foundation-pro-kh", amount=0.5
    )
    assert result["recorded"] is True
    point = regulator.series(1)[-1]
    assert (point.value, point.source) == (7.0, "red-sea-foundation-pro-kh")
    # The test is remembered for the parameter, and found again by default
    assert regulator.head_state(1).settings.last_tests["kh"] == (
        "red-sea-foundation-pro-kh"
    )
    await regulator.async_set(1, "test_kit", "red-sea-foundation-pro-kh")
    await regulator.async_record(1, amount=0.6)
    assert regulator.series(1)[-1].value == 8.4
    # The parameter is the one of the test
    await regulator.async_record(1, test="red-sea-foundation-pro-ca", amount=0.86)
    assert regulator.store.series("ca")[-1].value == 430.0
    cases: tuple[tuple[dict[str, Any], str], ...] = (
        ({"value": 8.0, "amount": 0.5}, "either"),
        ({"amount": 0.5, "test": "manual"}, "needs a water test"),
        ({"amount": 0.5, "test": "nope"}, "unknown water test"),
        (
            {"amount": 0.5, "test": "red-sea-foundation-pro-kh", "parameter": "ca"},
            "does not test",
        ),
        ({"amount": 1.5, "test": "red-sea-foundation-pro-kh"}, "table covers"),
    )
    for kwargs, message in cases:
        with pytest.raises(ValueError, match=message):
            await regulator.async_record(1, **kwargs)
    # A test of a parameter that cannot be regulated
    sr = {
        "brand": "Acme",
        "name": "Sr",
        "tests": [
            {
                "parameter": "sr",
                "unit": "ppm",
                "method": "titration",
                "table": {
                    "amount_unit": "ml",
                    "points": [{"amount": 0, "value": 0}, {"amount": 1, "value": 10}],
                },
            }
        ],
    }
    catalog_tables.install("water_tests", {"items": {"acme-sr": sr}})
    with pytest.raises(ValueError, match="unknown parameter"):
        await regulator.async_record(1, test="acme-sr", amount=0.5)
    catalog_tables.reset()
    # No test selected on the head: an amount alone is refused
    await regulator.async_set(1, "test_kit", "manual")
    with pytest.raises(ValueError, match="needs a water test"):
        await regulator.async_record(1, amount=0.5)


async def test_nutrient_reducer_not_regulated(hass: HomeAssistant) -> None:
    regulator, doser, _clock = await _regulator(hass, (1,))
    assert regulator.modes(1) == ["off", "assisted"]
    await regulator.async_set(1, "mode", "assisted")
    await regulator.async_set(1, "potency", 0.05)
    await regulator.async_set(1, "tank_volume", 100)
    doser.data[SUPPLEMENT(1)] = "ffaf6ff8-bc6d-44eb-9e4b-e679943dc835"
    assert regulator.modes(1) == ["off"]
    regulator.refresh_status(1)
    assert regulator.head_state(1).status == "not_configured"
    await regulator.async_record(1, 7.0)
    assert regulator.head_state(1).proposal is None
    # A supplement unknown to the catalog is the user's call
    doser.data[SUPPLEMENT(1)] = "my-own"
    assert regulator.modes(1) == ["off", "assisted"]
    # No supplement on the head
    doser.data[SUPPLEMENT(1)] = None
    assert regulator.modes(1) == ["off", "assisted"]


async def test_edit_measurement_history(hass: HomeAssistant) -> None:
    regulator, doser, clock = await _regulator(hass, (1,))
    doser.data[DD(1)] = 10.0
    await regulator.async_set(1, "mode", "assisted")
    await regulator.async_set(1, "potency", 0.05)
    await regulator.async_set(1, "tank_volume", 100)
    await regulator.async_record(1, 7.0, at=T0)
    clock.advance(days=2)
    await regulator.async_record(1, 7.2, at=clock.at)
    kh = regulator.store.series("kh")
    assert [m.source for m in kh] == ["manual", "manual"]
    kh[1].suspect = True
    # Microseconds are not part of the identity of a test
    result = await regulator.async_update_measurement(
        1, clock.at.replace(microsecond=5), value=7.5
    )
    assert result == {"ok": True, "measurements": 2}
    assert kh[1].value == 7.5
    assert kh[1].suspect is False
    # Moved before the first one: the history stays in order
    await regulator.async_update_measurement(1, clock.at, new_at=T0 - timedelta(days=1))
    assert [m.value for m in regulator.store.series("kh")] == [7.5, 7.0]
    with pytest.raises(ValueError, match="no kh measurement"):
        await regulator.async_delete_measurement(1, T0 + timedelta(hours=1))
    with pytest.raises(ValueError, match="no ca measurement"):
        await regulator.async_delete_measurement(1, T0, "ca")
    await regulator.async_delete_measurement(1, T0)
    assert [m.value for m in regulator.store.series("kh")] == [7.5]
    # Out of assisted mode no proposal is made, the history still changes
    await regulator.async_set(1, "mode", "off")
    await regulator.async_delete_measurement(1, T0 - timedelta(days=1))
    assert regulator.store.series("kh") == []


# =============================================================================
# Regulator: confirmed dose
# =============================================================================


async def test_confirmed_dose_applied_keeps_the_doser(hass: HomeAssistant) -> None:
    """A dose computed within the deadband of the current one: the current
    dose is proposed again; applying it sends nothing to the doser."""
    regulator, doser, clock = await _regulator(hass)
    doser.data[DD(1)] = 20
    await regulator.async_set(1, "mode", "assisted")
    await regulator.async_set(1, "potency", 0.1)
    await regulator.async_set(1, "tank_volume", 100)
    await regulator.async_set(1, "target", 8.0)
    await regulator.async_record(1, 8.05)
    state = regulator.head_state(1)
    assert state.status == "dose_confirmed"
    assert state.proposal is not None and state.proposal.dose == 20.0
    # The stored form keeps the flag
    again = R.Proposal.from_dict(state.proposal.as_dict())
    assert again is not None and again.confirmed
    assert await regulator.async_apply(1) == 20.0
    assert doser.pushed == [] and doser.refreshes == 0
    assert state.history[-1] == {
        "at": clock().isoformat(),
        "from": 20.0,
        "to": 20.0,
        "action": "confirmed",
    }
    assert state.proposal is None and state.status == "in_range"


# =============================================================================
# Regulator: tests recorded in reeftank
# =============================================================================


async def _reeftank_tank(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> tuple[R.DoseRegulator, FakeDoser, Clock, str, str]:
    """A doser with head 1 regulating KH, placed on a reeftank aquarium whose
    KH sensor is returned (with the doser's device id)."""
    from custom_components.redsea import websocket

    regulator, doser, clock = await _regulator(hass, (1, 2))
    doser.data[DD(1)] = 20
    await regulator.async_set(1, "mode", "assisted")  # KH by default
    await regulator.async_set(1, "potency", 0.1)
    await regulator.async_set(1, "tank_volume", 100)
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    regulator.device._entry = entry  # type: ignore[attr-defined]
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "HWID")}
    )
    monkeypatch.setattr(websocket, "cloud_aquariums", lambda hass: [])
    sensor = er.async_get(hass).async_get_or_create(
        "sensor", "reeftank", "aq1_kh", suggested_object_id="tank_kh"
    )
    # Another integration's sensor is never a reeftank chemistry
    er.async_get(hass).async_get_or_create(
        "sensor", "other", "x_kh", suggested_object_id="other_kh"
    )
    return regulator, doser, clock, sensor.entity_id, device.id


def _kh_tests(
    hass: HomeAssistant, entity_id: str, device: str, *tests: tuple[datetime, float]
) -> None:
    """The reeftank KH sensor listing ``tests`` (oldest first)."""
    hass.states.async_set(
        entity_id,
        str(tests[-1][1]) if tests else "unknown",
        {
            "reef_parameter": "kh",
            "aquarium": "aq1",
            "device_ids": [device],
            "measurements": [
                {"at": at.isoformat(), "value": value, "parameter": "kh"}
                for at, value in tests
            ],
        },
    )


async def test_reeftank_tests_reach_the_regulation(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A test recorded in reeftank is recorded on the regulated head and
    proposes a dose; corrected or deleted there, it follows here."""
    regulator, _doser, _clock, kh, device = await _reeftank_tank(hass, monkeypatch)
    state = regulator.head_state(1)
    # A test typed on the head stays whatever reeftank lists
    regulator.store.series("kh").append(
        R.Measurement(T0 - timedelta(days=30), "kh", 7.9)
    )
    # Listed before the start: synced at start
    _kh_tests(hass, kh, device, (T0, 8.0))
    await regulator.async_start()
    serie = regulator.store.series("kh")
    assert [(m.value, m.source) for m in serie] == [
        (7.9, "manual"),
        (8.0, "reeftank"),
    ]
    assert state.status == "dose_confirmed"

    # A new test, far below the target: a new dose proposed at once
    later = T0 + timedelta(days=1)
    _kh_tests(hass, kh, device, (T0, 8.0), (later, 7.6))
    await hass.async_block_till_done()
    assert serie[-1].value == 7.6 and serie[-1].source == "reeftank"
    assert state.status == "proposal" and state.proposal is not None
    assert not state.proposal.confirmed and state.proposal.dose > 20

    # Corrected in reeftank (and not suspect any more)
    serie[-1].suspect = True
    _kh_tests(hass, kh, device, (T0, 8.0), (later, 7.95))
    await hass.async_block_till_done()
    assert serie[-1].value == 7.95 and not serie[-1].suspect

    # Same listing again (another attribute changed): nothing changes
    saved = list(serie)
    _kh_tests(hass, kh, device, (T0, 8.0), (later, 7.95))
    await hass.async_block_till_done()
    assert serie == saved

    # Deleted in reeftank: gone here; the manual one stays
    _kh_tests(hass, kh, device, (T0, 8.0))
    await hass.async_block_till_done()
    assert [m.value for m in serie] == [7.9, 8.0]
    _kh_tests(hass, kh, device)
    await hass.async_block_till_done()
    assert [m.value for m in serie] == [7.9]
    regulator.async_stop()


async def test_reeftank_sync_ignores_others(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sensors of another aquarium or chemistry, bad entries, and a doser
    regulating nothing are left alone."""
    regulator, _doser, _clock, kh, device = await _reeftank_tank(hass, monkeypatch)
    await regulator.async_start()
    serie = regulator.store.series("kh")
    # Another aquarium's KH
    other = er.async_get(hass).async_get_or_create(
        "sensor", "reeftank", "aq2_kh", suggested_object_id="other_tank_kh"
    )
    _kh_tests(hass, other.entity_id, "another_device", (T0, 8.0))
    # A chemistry no head regulates
    hass.states.async_set(
        "sensor.tank_ca",
        "430",
        {
            "reef_parameter": "ca",
            "device_ids": [device],
            "measurements": [{"at": T0.isoformat(), "value": 430}],
        },
    )
    # Not a chemistry sensor, and a state removed
    hass.states.async_set("sensor.other", "1", {})
    hass.states.async_remove("sensor.other")
    await hass.async_block_till_done()
    assert serie == []
    # Bad entries of the listing are skipped
    hass.states.async_set(
        kh,
        "8",
        {
            "reef_parameter": "kh",
            "device_ids": [device],
            "measurements": [
                "junk",
                {"at": "nope", "value": 8},
                {"at": T0.isoformat(), "value": "8"},
                {"at": T0.isoformat(), "value": 420, "parameter": "ca"},
                {"at": T0.isoformat(), "value": 8.1},
            ],
        },
    )
    await hass.async_block_till_done()
    assert [m.value for m in serie] == [8.1]
    # Nothing regulated any more: nothing synced
    await regulator.async_set(1, "mode", "off")
    assert not regulator._sync_reeftank("kh", hass.states.get(kh))  # type: ignore[arg-type]
    assert not await regulator.async_sync_reeftank()
    regulator.async_stop()


async def test_reeftank_sync_records_and_reproposes_every_head(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two heads on the same chemistry: both get a proposal."""
    regulator, doser, _clock, kh, device = await _reeftank_tank(hass, monkeypatch)
    doser.data[DD(2)] = 10
    regulator.bundled = lambda: False  # type: ignore[method-assign]
    head2 = regulator.head_state(2).settings
    head2.mode = "assisted"
    head2.potency = 0.1
    head2.tank_volume = 100
    regulator.store.series("kh").append(
        R.Measurement(T0 - timedelta(days=1), "kh", 7.0, source="reeftank")
    )
    _kh_tests(hass, kh, device, (T0, 7.0))
    assert await regulator.async_sync_reeftank()
    assert regulator.head_state(1).proposal is not None
    assert regulator.head_state(2).proposal is not None


async def test_history_changes_go_back_to_reeftank(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A result from reeftank corrected or deleted from the head is changed
    in reeftank too; one typed on the head is not."""
    regulator, _doser, _clock, kh, device = await _reeftank_tank(hass, monkeypatch)
    calls: list[tuple[str, dict[str, Any]]] = []

    async def _service(call: Any) -> None:
        calls.append((call.service, dict(call.data)))

    _kh_tests(hass, kh, device, (T0, 8.0))
    await regulator.async_start()
    # Without the reeftank actions: changed here only
    await regulator.async_update_measurement(1, T0, value=8.1)
    assert calls == []
    hass.services.async_register("reeftank", "water_test_update", _service)
    hass.services.async_register("reeftank", "water_test_delete", _service)
    later = T0 + timedelta(hours=1)
    await regulator.async_update_measurement(1, T0, value=8.2, new_at=later)
    assert calls[-1] == (
        "water_test_update",
        {"aquarium": "aq1", "parameter": "kh", "at": T0, "value": 8.2, "new_at": later},
    )
    await regulator.async_update_measurement(1, later)
    assert len(calls) == 1
    await regulator.async_delete_measurement(1, later)
    assert calls[-1] == (
        "water_test_delete",
        {"aquarium": "aq1", "parameter": "kh", "at": later},
    )
    # Typed on the head: reeftank is not asked
    await regulator.async_record(1, 8.0, at=T0)
    await regulator.async_delete_measurement(1, T0)
    assert len(calls) == 2
    # The aquarium's sensor gone: changed here only
    regulator.store.series("kh").append(R.Measurement(T0, "kh", 8.0, source="reeftank"))
    hass.states.async_remove(kh)
    await regulator.async_delete_measurement(1, T0)
    assert len(calls) == 2
    regulator.async_stop()


# =============================================================================
# Regulator: dose advice for reeftank (a test recorded there asks the dose)
# =============================================================================

SUPPLEMENT_NAME = "$.sources[?(@.name=='/head/1/settings')].data.supplement.name"


async def test_advise_proposes_a_dose_right_after_the_test(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reeftank asks as soon as it recorded a test: the head answers with
    its dose and the one it proposes."""
    regulator, doser, _clock, kh, device = await _reeftank_tank(hass, monkeypatch)
    doser.data[SUPPLEMENT_NAME] = "KH/Alkalinity (Foundation B)"
    _kh_tests(hass, kh, device, (T0, 8.0))
    await regulator.async_start()
    state = regulator.head_state(1)

    later = T0 + timedelta(days=1)
    _kh_tests(hass, kh, device, (T0, 8.0), (later, 7.6))
    # Asked in the same breath, before anything else runs
    (advice,) = await regulator.async_advise("aq1", "kh")
    assert state.proposal is not None
    assert advice == {
        "id": f"1:{R.proposal_token(state.proposal)}",
        "status": "proposal",
        "device": "Doser",
        "head": 1,
        "name": "KH/Alkalinity (Foundation B)",
        "unit": "mL/d",
        "current": 20.0,
        "proposed": state.proposal.dose,
        "limited": state.proposal.limited,
    }
    assert advice["proposed"] > 20.0
    # Taken in once, whoever came first of the listener and the question
    await hass.async_block_till_done()
    assert [(m.value, m.source) for m in regulator.store.series("kh")] == [
        (8.0, "reeftank"),
        (7.6, "reeftank"),
    ]
    # Asked again later: the same pending proposal, under the same id
    assert await regulator.async_advise("aq1", "kh") == [advice]

    # Another aquarium, a chemistry no head regulates: nothing to say
    assert await regulator.async_advise("aq2", "kh") == []
    assert await regulator.async_advise("aq1", "ca") == []
    # The aquarium's sensor gone
    hass.states.async_remove(kh)
    assert await regulator.async_advise("aq1", "kh") == []
    regulator.async_stop()


async def test_apply_advice_sends_the_dose_once(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An accepted advice sets the dose on the doser; a second time, or an
    id nobody knows, changes nothing."""
    regulator, doser, clock, kh, device = await _reeftank_tank(hass, monkeypatch)
    _kh_tests(hass, kh, device, (T0, 8.0))
    await regulator.async_start()
    _kh_tests(hass, kh, device, (T0, 8.0), (T0 + timedelta(days=1), 7.6))
    (advice,) = await regulator.async_advise("aq1", "kh")
    state = regulator.head_state(1)

    assert await regulator.async_apply_advice("9:1.000-2.000") == {
        "applied": False,
        "status": "unknown",
    }
    assert await regulator.async_apply_advice("garbage") == {
        "applied": False,
        "status": "unknown",
    }
    assert doser.pushed == []

    result = await regulator.async_apply_advice(advice["id"])
    assert result == {"applied": True, "status": "applied", "dose": advice["proposed"]}
    assert doser.data[DD(1)] == advice["proposed"] and doser.pushed == [1]
    assert state.proposal is None and state.status == "in_range"
    assert state.history[-1] == {
        "at": clock().isoformat(),
        "from": 20.0,
        "to": advice["proposed"],
        "action": "applied",
    }
    # Applied: no longer pending, here or for reeftank
    assert await regulator.async_apply_advice(advice["id"]) == {
        "applied": False,
        "status": "stale",
    }
    assert doser.pushed == [1]
    assert await regulator.async_advise("aq1", "kh") == []
    regulator.async_stop()


async def test_apply_advice_refuses_an_outdated_proposal(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dose shown before a newer test is never the one applied; declined
    (not applied), a proposal stays pending."""
    regulator, doser, _clock, kh, device = await _reeftank_tank(hass, monkeypatch)
    _kh_tests(hass, kh, device, (T0, 8.0))
    await regulator.async_start()
    day1, day2 = T0 + timedelta(days=1), T0 + timedelta(days=2)
    _kh_tests(hass, kh, device, (T0, 8.0), (day1, 7.6))
    (first,) = await regulator.async_advise("aq1", "kh")
    # Declined on the device: nothing is called, the proposal stays
    assert regulator.head_state(1).status == "proposal"

    _kh_tests(hass, kh, device, (T0, 8.0), (day1, 7.6), (day2, 7.7))
    (second,) = await regulator.async_advise("aq1", "kh")
    assert second["status"] == "proposal"
    assert second["id"] != first["id"] and second["proposed"] != first["proposed"]
    assert await regulator.async_apply_advice(first["id"]) == {
        "applied": False,
        "status": "stale",
    }
    assert doser.pushed == [] and doser.data[DD(1)] == 20
    assert regulator.head_state(1).proposal is not None
    # The current one is still good
    assert (await regulator.async_apply_advice(second["id"]))["applied"] is True
    assert doser.data[DD(1)] == second["proposed"]
    regulator.async_stop()


async def test_dose_changed_by_hand_outdates_the_proposal(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The dose set by hand on the doser after the proposal: what the user
    was shown is not applied, and a new proposal starts from the new dose."""
    regulator, doser, _clock, kh, device = await _reeftank_tank(hass, monkeypatch)
    _kh_tests(hass, kh, device, (T0, 8.0))
    await regulator.async_start()
    _kh_tests(hass, kh, device, (T0, 8.0), (T0 + timedelta(days=1), 7.6))
    (shown,) = await regulator.async_advise("aq1", "kh")
    assert shown["current"] == 20.0

    doser.data[DD(1)] = 30  # in the ReefBeat app, meanwhile
    assert await regulator.async_apply_advice(shown["id"]) == {
        "applied": False,
        "status": "stale",
    }
    assert doser.pushed == [] and doser.data[DD(1)] == 30
    # Worked out again from the dose the head has now
    state = regulator.head_state(1)
    assert state.proposal is not None and state.proposal.current == 30.0
    (fresh,) = await regulator.async_advise("aq1", "kh")
    assert fresh["current"] == 30.0 and fresh["id"] != shown["id"]

    # Asked again after another change: the advice follows the doser by itself
    doser.data[DD(1)] = 25
    (again,) = await regulator.async_advise("aq1", "kh")
    assert again["current"] == 25.0
    result = await regulator.async_apply_advice(again["id"])
    assert result["applied"] is True and doser.data[DD(1)] == again["proposed"]
    regulator.async_stop()


async def test_advise_confirmed_dose(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A result on target: the current dose is confirmed, nothing is sent.
    The question alone brings the test in (here nothing listens to the
    sensor: the regulator was not started)."""
    regulator, doser, _clock, kh, device = await _reeftank_tank(hass, monkeypatch)
    _kh_tests(hass, kh, device, (T0, 8.0))
    state = regulator.head_state(1)
    assert regulator.store.series("kh") == []
    (advice,) = await regulator.async_advise("aq1", "kh")
    assert [m.source for m in regulator.store.series("kh")] == ["reeftank"]
    assert advice["status"] == "confirmed"
    assert advice["current"] == advice["proposed"] == 20.0
    assert advice["limited"] is False and advice["name"] is None

    result = await regulator.async_apply_advice(advice["id"])
    assert result == {"applied": False, "status": "confirmed", "dose": 20.0}
    assert doser.pushed == []
    assert state.proposal is None and state.history[-1]["action"] == "confirmed"


async def test_advise_suspect_result(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A result that does not fit the history: test again, no dose."""
    regulator, doser, _clock, kh, device = await _reeftank_tank(hass, monkeypatch)
    week1, week2 = T0 + timedelta(days=7), T0 + timedelta(days=14)
    _kh_tests(hass, kh, device, (T0, 8.0), (week1, 7.3))
    await regulator.async_start()
    _kh_tests(hass, kh, device, (T0, 8.0), (week1, 7.3), (week2, 9.0))
    (advice,) = await regulator.async_advise("aq1", "kh")
    assert regulator.head_state(1).status == "retest_suggested"
    assert advice["status"] == "suspect"
    assert advice["current"] == 20.0 and advice["proposed"] is None
    assert advice["id"] == "1:-"
    assert await regulator.async_apply_advice(advice["id"]) == {
        "applied": False,
        "status": "stale",
    }
    assert doser.pushed == []
    regulator.async_stop()


async def _iodine_tank(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> tuple[R.DoseRegulator, FakeDoser, str, str]:
    """Head 1 regulating iodine in an aquarium whose reeftank sensor counts
    it in ppb, as reeftank does."""
    regulator, doser, _clock, _kh, device = await _reeftank_tank(hass, monkeypatch)
    doser.data[DD(1)] = 3
    await regulator.async_set(1, "parameter", "i")
    # 1 mL raises 0.004 mg/L in the 100 L of the tank
    await regulator.async_set(1, "potency", 0.004)
    assert regulator.head_state(1).settings.potency == 0.004
    assert regulator.head_state(1).settings.target == 0.06  # ppm, mg/L
    sensor = er.async_get(hass).async_get_or_create(
        "sensor", "reeftank", "aq1_i", suggested_object_id="tank_i"
    )
    return regulator, doser, sensor.entity_id, device


def _iodine_tests(
    hass: HomeAssistant, entity_id: str, device: str, *tests: tuple[datetime, float]
) -> None:
    hass.states.async_set(
        entity_id,
        str(tests[-1][1]),
        {
            "reef_parameter": "i",
            "aquarium": "aq1",
            "unit_of_measurement": "ppb",
            "device_ids": [device],
            "measurements": [
                {"at": at.isoformat(), "value": value, "parameter": "i"}
                for at, value in tests
            ],
        },
    )


async def test_trace_elements_of_reeftank_are_read_in_ppm(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reeftank counts iodine in ppb, the regulation in ppm: 50 ppb there
    is 0.05 here, and a correction goes back in ppb."""
    regulator, _doser, iodine, device = await _iodine_tank(hass, monkeypatch)
    week = T0 + timedelta(days=7)
    _iodine_tests(hass, iodine, device, (T0, 60))
    await regulator.async_start()
    assert [m.value for m in regulator.store.series("i")] == [0.06]
    assert regulator.reeftank_measurement("i") == 0.06
    assert regulator.measured_value(1) == (0.06, "reeftank")
    assert regulator.head_state(1).status == "dose_confirmed"

    # 50 ppb a week later: a little below the target, a little more dosed
    _iodine_tests(hass, iodine, device, (T0, 60), (week, 50))
    (advice,) = await regulator.async_advise("aq1", "i")
    assert [m.value for m in regulator.store.series("i")] == [0.06, 0.05]
    assert not regulator.store.series("i")[-1].suspect
    assert advice["status"] == "proposal"
    assert advice["current"] == 3.0 and 3.0 < advice["proposed"] <= 3.6

    # A result stored before the units were told apart is put right
    regulator.store.series("i")[0].value = 60.0
    assert regulator._sync_reeftank("i", hass.states.get(iodine))  # type: ignore[arg-type]
    assert [m.value for m in regulator.store.series("i")] == [0.06, 0.05]

    # Corrected from the head (in ppm): reeftank gets it in ppb
    calls: list[dict[str, Any]] = []

    async def _service(call: Any) -> None:
        calls.append(dict(call.data))

    hass.services.async_register("reeftank", "water_test_update", _service)
    await regulator.async_update_measurement(1, week, value=0.055)
    assert calls == [{"aquarium": "aq1", "parameter": "i", "at": week, "value": 55.0}]
    regulator.async_stop()


async def test_dose_advisor_is_offered_to_reeftank(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The advisor registered for reeftank finds the doser of the aquarium
    among the entries, and leads an accepted advice back to its head."""
    regulator, doser, _clock, kh, device = await _reeftank_tank(hass, monkeypatch)
    _kh_tests(hass, kh, device, (T0, 8.0))
    await regulator.async_start()
    _kh_tests(hass, kh, device, (T0, 8.0), (T0 + timedelta(days=1), 7.6))
    doser.regulation = regulator  # type: ignore[attr-defined]
    hass.data[DOMAIN] = {"entry1": doser, "led": object()}

    # No registry yet: nothing to withdraw
    R.async_unregister_advisor(hass)
    R.async_register_advisor(hass)
    advisor = hass.data[R.DOSE_ADVISORS][DOMAIN]
    (advice,) = await advisor["advise"]("aq1", "kh")
    assert advice["id"].startswith("entry1:1:") and advice["status"] == "proposal"
    assert await advisor["advise"]("aq2", "kh") == []

    assert await advisor["apply"]("nobody:1:1.000-2.000") == {
        "applied": False,
        "status": "unknown",
    }
    result = await advisor["apply"](advice["id"])
    assert result == {"applied": True, "status": "applied", "dose": advice["proposed"]}
    assert doser.data[DD(1)] == advice["proposed"]

    # Kept while a doser is set up, withdrawn with the last one; the
    # advisors of the other integrations stay
    hass.data[R.DOSE_ADVISORS]["aquamedic"] = {}
    R.async_unregister_advisor(hass)
    assert DOMAIN in hass.data[R.DOSE_ADVISORS]
    del hass.data[DOMAIN]["entry1"]
    R.async_unregister_advisor(hass)
    assert hass.data[R.DOSE_ADVISORS] == {"aquamedic": {}}
    regulator.async_stop()
