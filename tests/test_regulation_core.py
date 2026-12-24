"""Tests of regulation_core.py, the assisted dosing shared by the dosers.

Canonical copy: ha-reefbeat-component. The other integrations get a copy
of this file with the module they hold (scripts/sync_regulation_core.py).
"""

from __future__ import annotations

from dataclasses import replace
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
    computed = _propose(consumption=2.01)
    assert not C.proposal_worth_it(computed)
    confirmed = C.confirmation(computed)
    assert confirmed.confirmed and confirmed.dose == computed.current
    again = C.Proposal.from_dict(confirmed.as_dict())
    assert again is not None and again.confirmed


def _from_tests(
    values: list[tuple[float, float]], dose: float, **kwargs: float
) -> C.Proposal:
    """The dose proposed after tests made at a constant dose."""
    effect = kwargs["effect"]
    tests = [_m(days, value) for days, value in values]

    def dosed(start: datetime, end: datetime) -> float:
        return dose * (end - start).total_seconds() / 86400.0

    return _propose(
        measured=values[-1][1],
        current_dose=dose,
        consumption=C.estimate_consumption(tests, dosed, effect),
        test_days=C.usual_interval(tests),
        **kwargs,
    )


# 1 mL of a label in 800 L: 1 ppm of Mg, 2 ppm of Ca per mL in 100 L
MG = {"target": 1320.0, "tolerance": 30.0, "max_rate": 50.0, "effect": 0.125}
CA = {"target": 437.5, "tolerance": 12.5, "max_rate": 20.0, "effect": 0.25}


def test_stable_in_range_keeps_the_dose() -> None:
    """In a large tank a few ppm of test noise are worth many mL: a stable
    value in its range does not move the dose, whatever the potency."""
    stable = [(0.0, 1300.0), (7.0, 1303.0), (14.0, 1303.0), (21.0, 1300.0)]
    for effect in (0.02, 0.125, 1.0):
        assert _from_tests(stable, 15.0, **{**MG, "effect": effect}).dose == 15.0
    # Just under the range: a small step, not the whole max change
    below = _from_tests(stable, 15.0, **{**MG, "target": 1340.0})
    assert 15.3 <= below.dose <= 16.5 and not below.limited


def test_trend_leaving_the_range_moves_the_dose() -> None:
    """Still in range (425-450), but not at the next test: acted on now."""
    dropped = [(0.0, 448.0), (7.0, 450.0), (14.0, 450.0), (21.0, 430.0)]
    sliding = [(0.0, 450.0), (7.0, 445.0), (14.0, 438.0), (21.0, 430.0)]
    for values in (dropped, sliding):
        for dose in (30.0, 60.0, 120.0):
            proposal = _from_tests(values, dose, **CA)
            assert C.proposal_worth_it(proposal)
            assert dose < proposal.dose <= dose * 1.12
    # The other way round
    rising = [(0.0, 425.0), (7.0, 430.0), (14.0, 437.0), (21.0, 445.0)]
    assert _from_tests(rising, 60.0, **CA).dose < 60.0
    # Out of range but coming back by the next test: left alone
    back = [(0.0, 400.0), (7.0, 410.0), (14.0, 420.0)]
    assert _from_tests(back, 60.0, **CA).dose == 60.0


def test_change_grows_with_the_distance() -> None:
    far = _propose(measured=6.0)
    assert far.dose == 23.2 and not far.limited
    assert _propose(measured=6.0, max_change_pct=10.0).limited
    # On the edge of the range, float noise aside: in range
    assert _propose(target=8.5, measured=8.3).dose == 20.0
    # Without a tolerance, the whole max change
    assert _propose(measured=7.9, tolerance=0.0, effect=0.001).dose == 24.0


def test_usual_interval() -> None:
    assert C.usual_interval([_m(0, 8.0)]) is None
    # Same day retest left out, an unusual gap too
    tests = [_m(0, 8.0), _m(7, 8.0), _m(7.1, 8.0), _m(14.1, 8.0), _m(44.1, 8.0)]
    assert C.usual_interval(tests) == pytest.approx(7.0)
    # Rare tests: the trend is not extended for ever
    assert _propose(measured=7.0, test_days=60.0).correction == pytest.approx(1.0)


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


# =============================================================================
# Units of a reeftank result
# =============================================================================


@pytest.mark.parametrize(
    ("unit", "own", "factor"),
    [
        ("ppb", "ppm", 0.001),  # trace elements: reeftank in ppb, here in ppm
        ("ppm", "ppb", 1000.0),
        ("µg/L", "mg/L", 0.001),
        (" PPB ", "ppm", 0.001),
        ("ppm", "ppm", 1.0),
        ("dKH", "dKH", 1.0),  # not of that kind: taken as given
        ("ppt", "ppm", 1.0),
        (None, "ppm", 1.0),
        ("ppb", None, 1.0),
    ],
)
def test_unit_factor(unit: str | None, own: str | None, factor: float) -> None:
    assert C.unit_factor(unit, own) == pytest.approx(factor)
    assert C.reeftank_factor({"unit_of_measurement": unit}, own) == pytest.approx(
        factor
    )


def test_listed_tests_in_the_unit_of_the_regulation() -> None:
    """Iodine: 60 ppb in reeftank is 0.06 ppm for the regulation."""
    attributes = {
        "unit_of_measurement": "ppb",
        "measurements": [
            {"at": T0.isoformat(), "value": 60, "parameter": "i"},
            {"at": (T0 + timedelta(days=7)).isoformat(), "value": 47, "parameter": "i"},
        ],
    }
    listed = C.listed_tests(attributes, "i", "ppm")
    assert [value for _at, value in listed.values()] == [0.06, 0.047]
    # Without a unit of its own, a caller gets them as the sensor has them
    assert [v for _at, v in C.listed_tests(attributes, "i").values()] == [60.0, 47.0]
    # Same unit on both sides: nothing changes
    kh = {
        "unit_of_measurement": "dKH",
        "measurements": [{"at": T0.isoformat(), "value": 8.2}],
    }
    assert [v for _at, v in C.listed_tests(kh, "kh", "dKH").values()] == [8.2]


# =============================================================================
# Dose advice for reeftank
# =============================================================================


def test_proposal_token_names_the_change() -> None:
    proposal = _propose(measured=7.6)
    assert C.proposal_token(proposal) == f"20.000-{proposal.dose:.3f}"
    # Computed again later to the same doses: the same proposal
    again = replace(proposal, at=T0 + timedelta(hours=3))
    assert C.proposal_token(again) == C.proposal_token(proposal)
    # Another dose on the doser, or another result: another proposal
    assert C.proposal_token(_propose(measured=7.6, current_dose=21.0)) != (
        C.proposal_token(proposal)
    )
    assert C.proposal_token(_propose(measured=7.8)) != C.proposal_token(proposal)


def test_dose_advice_of_a_proposal() -> None:
    proposal = _propose(measured=7.6)
    advice = C.dose_advice(
        "2", "proposal", proposal, 20.0, "ReefDose 4", 2, "KH/Alkalinity"
    )
    assert advice is not None
    assert advice == {
        "id": f"2:{C.proposal_token(proposal)}",
        "status": "proposal",
        "device": "ReefDose 4",
        "head": 2,
        "name": "KH/Alkalinity",
        "unit": "mL/d",
        "current": 20.0,
        "proposed": proposal.dose,
        "limited": proposal.limited,
    }
    assert proposal.dose > 20.0
    assert C.split_advice_id(advice["id"]) == ("2", C.proposal_token(proposal))
    # The id may hold more than a head number in front
    assert C.split_advice_id(f"did:3:{C.proposal_token(proposal)}") == (
        "did:3",
        C.proposal_token(proposal),
    )


def test_dose_advice_confirmed_suspect_and_none() -> None:
    kept = C.confirmation(_propose(measured=8.0))
    advice = C.dose_advice("1", "dose_confirmed", kept, 20.0, "Doser", 1, None)
    assert advice is not None
    assert advice["status"] == "confirmed"
    assert advice["current"] == advice["proposed"] == 20.0
    assert advice["name"] is None

    # Test to do again: the current dose, nothing proposed, nothing to apply
    suspect = C.dose_advice("1", "retest_suggested", None, 20.0, "Doser", 1, None)
    assert suspect is not None
    assert suspect["status"] == "suspect"
    assert suspect["current"] == 20.0 and suspect["proposed"] is None
    assert suspect["id"] == "1:-"
    # Even with a proposal left from before the suspect result
    leftover = C.dose_advice("1", "retest_suggested", kept, 20.0, "Doser", 1, None)
    assert leftover is not None and leftover["proposed"] is None

    # Nothing to say: in range, waiting, not configured, off, bundle
    for status in ("in_range", "waiting_data", "not_configured", "off", "bundle"):
        assert C.dose_advice("1", status, kept, 20.0, "Doser", 1, None) is None
    # A status without its proposal
    assert C.dose_advice("1", "proposal", None, 20.0, "Doser", 1, None) is None


def test_apply_verdict() -> None:
    proposal = _propose(measured=7.6)
    token = C.proposal_token(proposal)
    assert C.apply_verdict("proposal", proposal, token) is None
    assert C.apply_verdict("dose_confirmed", proposal, token) is None
    # Applied or dismissed meanwhile, or a newer test proposing another dose
    assert C.apply_verdict("in_range", None, token) == "stale"
    assert C.apply_verdict("proposal", _propose(measured=7.8), token) == "stale"
    # The last test became suspect, the regulation was switched off
    assert C.apply_verdict("retest_suggested", proposal, token) == "stale"
    assert C.apply_verdict("off", proposal, token) == "stale"
    # A suspect advice proposes nothing
    assert C.apply_verdict("proposal", proposal, "-") == "stale"
    # The dose set on the doser is no longer the one the proposal started from
    assert C.apply_verdict("proposal", proposal, token, 20.0) is None
    assert C.apply_verdict("proposal", proposal, token, 20.004) is None  # float noise
    assert C.apply_verdict("proposal", proposal, token, 22.0) == "stale"
    assert C.dose_moved(proposal, 22.0) and not C.dose_moved(proposal, 20.0)
    assert not C.dose_moved(None, 22.0)
