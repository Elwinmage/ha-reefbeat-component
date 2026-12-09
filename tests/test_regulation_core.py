"""Tests of regulation_core.py, the assisted dosing shared by the dosers.

Canonical copy: ha-reefbeat-component. The other integrations get a copy
of this file with the module they hold (scripts/sync_regulation_core.py).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.redsea import regulation_core as C

T0 = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)


def _m(days: float, value: float, source: str = "manual") -> C.Measurement:
    return C.Measurement(T0 + timedelta(days=days), "kh", value, source)


def _propose(**kwargs: float | None) -> C.Proposal:
    args: dict[str, object] = {
        "target": 8.0,
        "tolerance": 0.2,
        "correction_days": 3.0,
        "max_change_pct": 20.0,
        "max_rate": 0.5,
        "measured": 8.0,
        "current_dose": 20.0,
        "consumption": None,
        "effect": 0.1,
        "at": T0,
        "max_dose": 300.0,
    }
    args.update(kwargs)
    return C.propose_dose(**args)  # type: ignore[arg-type]


def test_json_helpers_and_dates() -> None:
    assert C.as_dict({"a": 1}) == {"a": 1} and C.as_dict([1]) is None
    assert C.as_list([1]) == [1] and C.as_list({"a": 1}) == []
    assert C.parse_dt("2026-10-01T10:00:00") == T0
    assert C.parse_dt("nope") is None and C.parse_dt(3) is None


def test_measurement_known_parameters() -> None:
    raw = {"at": T0.isoformat(), "parameter": "zinc", "value": 1}
    assert C.Measurement.from_dict(raw) is not None
    assert C.Measurement.from_dict(raw, {"kh"}) is None
    assert C.load_series([raw, "junk"], {"zinc"})[0].parameter == "zinc"


def test_propose_dose_steps() -> None:
    # In range, no estimate: the current dose
    assert _propose().dose == 20.0
    # Whole mL for a doser taking only those
    proposal = _propose(measured=7.5, step=1.0)
    assert proposal.dose == float(round(proposal.dose))
    assert C.round_to_step(12.346, 0.01) == 12.35
    assert C.round_to_step(12.6, 1.0) == 13.0
    assert C.round_to_step(12.0, 5.0) == 10.0
    # Capped to the largest dose
    assert _propose(measured=2.0, current_dose=0.0, max_dose=5.0).dose == 5.0


def test_confirmation_keeps_the_current_dose() -> None:
    computed = _propose(consumption=2.05)
    assert not C.proposal_worth_it(computed)
    confirmed = C.confirmation(computed)
    assert confirmed.confirmed and confirmed.dose == computed.current
    again = C.Proposal.from_dict(confirmed.as_dict())
    assert again is not None and again.confirmed


def test_reeftank_linked() -> None:
    attributes = {"device_ids": ["dev1"], "cloud": {"provider": "redsea", "uid": "u"}}
    assert C.reeftank_linked(attributes, {"dev1"})
    assert not C.reeftank_linked(attributes, {"other"})
    assert C.reeftank_linked(attributes, set(), ("redsea", "u"))
    assert not C.reeftank_linked(attributes, set(), ("redsea", "x"))
    assert not C.reeftank_linked({}, set(), None)


def test_listed_tests_drops_bad_entries() -> None:
    listed = C.listed_tests(
        {
            "measurements": [
                "junk",
                {"at": "nope", "value": 1},
                {"at": T0.isoformat(), "value": "8"},
                {"at": T0.isoformat(), "value": 420, "parameter": "ca"},
                {"at": T0.isoformat(), "value": 8.1},
            ]
        },
        "kh",
    )
    assert listed == {int(T0.timestamp()): (T0, 8.1)}


def test_follow_reeftank() -> None:
    manual = _m(-10, 7.9)
    gone = _m(1, 7.5, C.REEFTANK_SOURCE)
    corrected = _m(2, 7.0, C.REEFTANK_SOURCE)
    corrected.suspect = True
    series = [manual, gone, corrected]
    new_at = T0 + timedelta(days=3)
    listed = {
        int(T0.timestamp()): (T0, 8.0),
        int(corrected.at.timestamp()): (corrected.at, 7.2),
        int(new_at.timestamp()): (new_at, 7.4),
    }
    changed, new = C.follow_reeftank(series, listed)
    assert changed
    # Corrected (no longer suspect), removed, typed one kept
    assert corrected.value == 7.2 and not corrected.suspect
    assert series == [manual, corrected]
    # New to the series, oldest first
    assert new == [(T0, 8.0), (new_at, 7.4)]
    # Nothing listed any more: every reeftank result goes, the typed one stays
    changed, new = C.follow_reeftank(series, {})
    assert changed and new == [] and series == [manual]
    assert C.follow_reeftank(series, {}) == (False, [])


def test_estimate_and_suspect() -> None:
    def dosed(start: datetime, end: datetime) -> float:
        return C.dosed_between(start, end, {}, 20.0, T0 + timedelta(days=60))

    consumption = C.estimate_consumption([_m(0, 8.0), _m(7, 7.3)], dosed, 0.1)
    assert consumption == pytest.approx(2.1)
    assert C.is_suspect(_m(0, 8.0), 9.5, T0 + timedelta(days=7), 2.1, 140.0, 0.1, 0.2)
    assert C.effect_per_ml(0.1, 100.0) == pytest.approx(0.1)


def test_dosed_between_edges() -> None:
    now = T0 + timedelta(hours=12)
    # Nothing in an empty interval
    assert C.dosed_between(now, T0, {}, 20.0, now) == 0.0
    # The logged volume of today spread over the hours gone by
    day = T0.date().isoformat()
    half = C.dosed_between(T0, now, {day: 10.0}, 20.0, now)
    assert 0 < half <= 10.0


def test_stored_forms_of_damaged_entries() -> None:
    probe = C.Measurement(T0, "salinity", 35.0, "refractometer", probe_value=34.8)
    assert C.Measurement.from_dict(probe.as_dict()) == probe
    assert C.Measurement.from_dict({"at": T0.isoformat(), "parameter": "kh"}) is None
    assert C.Measurement.from_dict({"at": "x", "parameter": "kh", "value": 1}) is None
    assert C.Proposal.from_dict(None) is None
    assert C.Proposal.from_dict({"at": "x"}) is None
    assert C.Proposal.from_dict({"at": T0.isoformat()}) is None
    # Without a current dose, any dose is worth applying
    assert C.proposal_worth_it(_propose(current_dose=0.0, measured=7.0))
    assert not C.proposal_worth_it(_propose(current_dose=0.0, measured=9.0))


def test_estimate_and_suspect_edges() -> None:
    def dosed(start: datetime, end: datetime) -> float:
        return 0.0

    suspect = _m(0, 8.0)
    suspect.suspect = True
    assert suspect.as_dict()["suspect"] is True
    # Too close together, or a single result: no estimate
    assert C.estimate_consumption([_m(0, 8.0), _m(0.1, 8.0)], dosed, 0.1) is None
    assert C.estimate_consumption([_m(0, 8.0)], dosed, 0.1) is None
    # Without an estimate or a tolerance, nothing is suspect
    assert not C.is_suspect(_m(0, 8.0), 12.0, T0, None, 0.0, 0.1, 0.2)
    assert not C.is_suspect(_m(0, 8.0), 12.0, T0, 2.0, 0.0, 0.1, 0.0)
