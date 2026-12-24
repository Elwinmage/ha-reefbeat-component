"""Assisted dosing: the pure computation shared by the ReefTech dosers.

From the test results of a parameter and the volumes really dosed between
them, estimate what the tank consumes, check a new result against what the
history predicts, and propose a daily dose from where the parameter is heading. Also: reading the tests of a
reeftank chemistry sensor (the canonical home of a test) and what to change
in a series to follow it, and the dose advice a doser gives reeftank for a
test it just recorded.

No Home Assistant import, no catalog: the parameter's data (target,
tolerance, largest daily correction) is passed in.

Canonical copy: ha-reefbeat-component (custom_components/redsea/). The other
integrations get a copy through their ``scripts/sync_regulation_core.py``:
edit it here, never in a copy.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Container, Mapping
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from statistics import median_low
from typing import Any, Final, cast

# Measurements used to estimate the consumption (most recent intervals)
CONSUMPTION_INTERVALS: Final[int] = 5
# Weight of an interval relative to the next, more recent, one
RECENCY_DECAY: Final[float] = 0.5
# A measurement this many tolerances away from the prediction is suspect
SUSPECT_FACTOR: Final[float] = 3.0
# Shortest interval between two measurements used for an estimate (days)
MIN_INTERVAL_DAYS: Final[float] = 0.5
# A proposal this close (relative) to the current dose is not worth applying
PROPOSAL_DEADBAND: Final[float] = 0.02
# Part of the computed change really proposed: the potency of the label and the
# water volume are approximations, the next test tells what is left to do
CHANGE_DAMPING: Final[float] = 0.65
# The whole max change is allowed once the parameter is heading this many
# tolerances out of its range; closer, a share of it
FULL_CHANGE_TOLERANCES: Final[float] = 2.0
# Share of the max change allowed as soon as it is heading out of its range
MIN_CHANGE_SHARE: Final[float] = 0.25
# Longest time ahead the trend is extended to (days), when tests are rare
MAX_HORIZON_DAYS: Final[float] = 10.0
# Where a result recorded in reeftank comes from, in a series
REEFTANK_SOURCE: Final[str] = "reeftank"
# hass.data key the dosing integrations register their advisor under, for
# reeftank to ask what dose a test leads to (shared by name: nothing is
# imported from reeftank)
DOSE_ADVISORS: Final[str] = "reeftech_dose_advisors"
# Status of a head in assisted mode -> what its advice says
ADVICE_STATUS: Final[dict[str, str]] = {
    "proposal": "proposal",
    "dose_confirmed": "confirmed",
    "retest_suggested": "suspect",
}
# Units of the same kind, as parts of the one the regulation counts in (ppm)
_PER_PPM: Final[dict[str, float]] = {
    "ppm": 1.0,
    "mg/l": 1.0,
    "ppb": 0.001,
    "µg/l": 0.001,
    "ug/l": 0.001,
}


def as_dict(value: Any) -> dict[str, Any] | None:
    """The value as a JSON object, None if it is not one."""
    return cast(dict[str, Any], value) if isinstance(value, dict) else None


def as_list(value: Any) -> list[Any]:
    """The value as a JSON array, empty if it is not one."""
    return cast(list[Any], value) if isinstance(value, list) else []


# =============================================================================
# Dates and dosed volumes
# =============================================================================


def parse_dt(value: Any) -> datetime | None:
    """Aware datetime of an ISO-8601 string, None if invalid."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def dosed_between(
    start: datetime,
    end: datetime,
    daily: dict[str, float],
    fallback_ml: float,
    now: datetime,
) -> float:
    """Volume (mL) dosed between two instants.

    ``daily`` maps ISO dates to the volume dosed that day; a day missing
    from it counts ``fallback_ml`` (the daily dose then set). Each day is
    taken in proportion of the part of it inside the interval. The doser's
    volume of the current day is partial: it is spread over the elapsed
    part of the day only.
    """
    if end <= start:
        return 0.0
    tz = start.tzinfo
    total = 0.0
    day = start.date()
    while day <= end.date():
        day_start = datetime.combine(day, datetime.min.time(), tz)
        day_end = day_start + timedelta(days=1)
        span = day_end - day_start
        logged = daily.get(day.isoformat())
        if logged is not None and day == now.date():
            span = max(now - day_start, timedelta(seconds=1))
        overlap = min(end, day_end) - max(start, day_start)
        if overlap.total_seconds() > 0:
            volume = fallback_ml if logged is None else logged
            total += volume * min(overlap / span, 1.0)
        day += timedelta(days=1)
    return total


def effect_per_ml(potency: float, volume_l: float) -> float:
    """Rise of the parameter in the tank for one mL dosed."""
    return potency * 100.0 / volume_l


# =============================================================================
# Assisted mode
# =============================================================================


@dataclass(slots=True)
class Measurement:
    """A test result. ``suspect``: kept aside until confirmed."""

    at: datetime
    parameter: str
    value: float
    source: str = "manual"
    suspect: bool = False
    # Brine checks: the probe's salinity at the time of the check
    probe_value: float | None = None

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "at": self.at.isoformat(),
            "parameter": self.parameter,
            "value": self.value,
            "source": self.source,
        }
        if self.suspect:
            out["suspect"] = True
        if self.probe_value is not None:
            out["probe_value"] = self.probe_value
        return out

    @classmethod
    def from_dict(
        cls, raw: Any, known: Container[str] | None = None
    ) -> Measurement | None:
        """A stored result, None when damaged or of a parameter not ``known``
        (any parameter when None)."""
        data = as_dict(raw)
        if data is None:
            return None
        at = parse_dt(data.get("at"))
        parameter = data.get("parameter")
        try:
            value = float(data.get("value"))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None
        if at is None or not isinstance(parameter, str):
            return None
        if known is not None and parameter not in known:
            return None
        probe = data.get("probe_value")
        return cls(
            at=at,
            parameter=parameter,
            value=value,
            source=str(data.get("source") or "manual"),
            suspect=bool(data.get("suspect", False)),
            probe_value=float(probe) if isinstance(probe, (int, float)) else None,
        )


def load_series(raw: Any, known: Container[str] | None = None) -> list[Measurement]:
    """A stored chemistry series, bad entries dropped, sorted by date."""
    series = [
        m
        for m in (Measurement.from_dict(r, known) for r in as_list(raw))
        if m is not None
    ]
    series.sort(key=lambda m: m.at)
    return series


def estimate_consumption(
    measurements: list[Measurement],
    dosed: Callable[[datetime, datetime], float],
    effect: float,
) -> float | None:
    """Consumption of the tank (unit/day) from consecutive measurements.

    Between two measurements: consumption = (rise due to the doses - rise
    measured) / days. The last ``CONSUMPTION_INTERVALS`` intervals are
    averaged, each weighted by its length and by how recent it is.
    Returns None without a usable interval.
    """
    usable = sorted((m for m in measurements if not m.suspect), key=lambda m: m.at)
    pairs = list(pairwise(usable))[-CONSUMPTION_INTERVALS:]
    weighted = 0.0
    weights = 0.0
    for rank, (first, second) in enumerate(reversed(pairs)):
        days = (second.at - first.at).total_seconds() / 86400.0
        if days < MIN_INTERVAL_DAYS:
            continue
        raised = dosed(first.at, second.at) * effect
        consumption = (raised - (second.value - first.value)) / days
        weight = days * RECENCY_DECAY**rank
        weighted += consumption * weight
        weights += weight
    if weights == 0:
        return None
    return weighted / weights


def usual_interval(measurements: list[Measurement]) -> float | None:
    """Usual time between two tests (days): the median of the last intervals.

    A dose stays set until the next test: that is how long it acts. None
    without a usable interval.
    """
    usable = sorted(m.at for m in measurements if not m.suspect)
    gaps = [(b - a).total_seconds() / 86400.0 for a, b in pairwise(usable)]
    gaps = [gap for gap in gaps if gap >= MIN_INTERVAL_DAYS]
    return median_low(gaps[-CONSUMPTION_INTERVALS:]) if gaps else None


def is_suspect(
    previous: Measurement,
    value: float,
    at: datetime,
    consumption: float | None,
    dosed_ml: float,
    effect: float,
    tolerance: float,
) -> bool:
    """Whether a new result is far from what the history predicts."""
    if consumption is None or tolerance <= 0:
        return False
    days = (at - previous.at).total_seconds() / 86400.0
    predicted = previous.value + dosed_ml * effect - consumption * days
    return abs(value - predicted) > SUSPECT_FACTOR * tolerance


@dataclass(slots=True)
class Proposal:
    """A daily dose proposed in assisted mode, all volumes in mL/day."""

    dose: float
    current: float
    maintenance: float
    correction: float
    consumption: float | None
    measured: float
    target: float
    at: datetime
    # The proposal hit the max change per proposal
    limited: bool = False
    # The dose computed is within the deadband of the current one: the
    # current dose is proposed again, as a confirmation
    confirmed: bool = False

    def as_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["at"] = self.at.isoformat()
        return out

    @classmethod
    def from_dict(cls, raw: Any) -> Proposal | None:
        data = as_dict(raw)
        if data is None:
            return None
        at = parse_dt(data.get("at"))
        if at is None:
            return None
        try:
            return cls(
                dose=float(data["dose"]),
                current=float(data["current"]),
                maintenance=float(data["maintenance"]),
                correction=float(data["correction"]),
                consumption=(
                    float(data["consumption"])
                    if data.get("consumption") is not None
                    else None
                ),
                measured=float(data["measured"]),
                target=float(data["target"]),
                at=at,
                limited=bool(data.get("limited", False)),
                confirmed=bool(data.get("confirmed", False)),
            )
        except (KeyError, TypeError, ValueError):
            return None


def propose_dose(
    *,
    target: float,
    tolerance: float,
    correction_days: float,
    max_change_pct: float,
    max_rate: float,
    measured: float,
    current_dose: float,
    consumption: float | None,
    effect: float,
    at: datetime,
    max_dose: float,
    step: float = 0.1,
    test_days: float | None = None,
) -> Proposal:
    """New daily dose, from where the parameter is heading.

    - drift: what the parameter does per day at the current dose. With a dose
      that did not change it is the slope of the tests, whatever the potency;
      without an estimate yet, the current dose is assumed to hold it;
    - it is extended to the next test (``test_days``, the usual time between
      two tests, at least ``correction_days``): still within the tolerance of
      the target then, the current dose is kept;
    - otherwise the dose is changed to reach the target by then, at most
      ``max_rate`` per day. Only a part of that change is proposed
      (``CHANGE_DAMPING``), within ``max_change_pct`` of the current dose when
      the parameter is heading far out of its range, a share of it when it is
      only just leaving it: in a large tank one mL changes so little that the
      noise of a test is worth many mL;
    - without a current dose, there is nothing to change: the whole computed
      dose is proposed;
    - the dose stays within ``max_dose`` and is rounded to the ``step`` the
      doser takes (0.1 mL, or whole mL).
    """
    if consumption is None:
        maintenance = current_dose
        drift = 0.0
    else:
        maintenance = max(consumption, 0.0) / effect
        drift = current_dose * effect - consumption
    horizon = max(correction_days, min(test_days or 0.0, MAX_HORIZON_DAYS))
    excess = abs(target - (measured + drift * horizon)) - tolerance
    rate = change = 0.0
    # Not on the edge of the range by float noise
    if excess > 1e-9:
        rate = max(-max_rate, min(max_rate, (target - measured) / horizon))
        change = (rate - drift) / effect
    correction = rate / effect
    limited = False
    if current_dose > 0 and change:
        change *= CHANGE_DAMPING
        span = current_dose * max_change_pct / 100.0
        full = FULL_CHANGE_TOLERANCES * tolerance
        share = min(excess / full, 1.0) if full > 0 else 1.0
        share = MIN_CHANGE_SHARE + (1.0 - MIN_CHANGE_SHARE) * share
        limited = share >= 1.0 and abs(change) > span
        change = max(-span * share, min(span * share, change))
    dose = max(current_dose + change, 0.0)
    dose = round_to_step(min(dose, max_dose), step)
    return Proposal(
        dose=dose,
        current=current_dose,
        maintenance=round(maintenance, 2),
        correction=round(correction, 2),
        consumption=None if consumption is None else round(consumption, 4),
        measured=measured,
        target=target,
        at=at,
        limited=limited,
    )


def round_to_step(value: float, step: float) -> float:
    """``value`` rounded to a multiple of ``step``, without float noise."""
    digits = max(0, -math.floor(math.log10(step))) if step < 1 else 0
    return round(round(value / step) * step, digits)


def proposal_worth_it(proposal: Proposal) -> bool:
    """Whether the proposed dose differs enough from the current one."""
    if proposal.current <= 0:
        return proposal.dose > 0
    return abs(proposal.dose - proposal.current) > PROPOSAL_DEADBAND * proposal.current


def confirmation(proposal: Proposal) -> Proposal:
    """The proposal as kept when not worth applying: the current dose,
    confirmed (what was computed stays in ``last_proposal``)."""
    return replace(proposal, dose=proposal.current, confirmed=True)


# =============================================================================
# Tests recorded in reeftank
# =============================================================================


def reeftank_linked(
    attributes: Mapping[str, Any],
    devices: Container[str],
    cloud: tuple[str, str] | None = None,
) -> bool:
    """Whether a reeftank sensor belongs to the aquarium of a doser.

    It does when the doser or one of its heads (``devices``, device registry
    ids) is placed on the aquarium's views, or when the aquarium is linked to
    the doser's cloud aquarium (``cloud``: provider, uid).
    """
    placed = as_list(attributes.get("device_ids"))
    if any(device in devices for device in placed):
        return True
    link = as_dict(attributes.get("cloud")) or {}
    return cloud is not None and (link.get("provider"), link.get("uid")) == cloud


def unit_factor(unit: Any, own: Any) -> float:
    """What a value counted in ``unit`` is multiplied by to be in ``own``.

    Reeftank counts the trace elements in ppb, the regulation in ppm. 1 when
    a unit is unknown or the two are not of the same kind (dKH, ppt).
    """
    there = _PER_PPM.get(str(unit or "").strip().lower())
    here = _PER_PPM.get(str(own or "").strip().lower())
    if there is None or here is None:
        return 1.0
    return there / here


def reeftank_factor(attributes: Mapping[str, Any], own_unit: Any) -> float:
    """What a result of a reeftank chemistry sensor is multiplied by to be in
    the unit the regulation counts the parameter in (``own_unit``)."""
    return unit_factor(attributes.get("unit_of_measurement"), own_unit)


def listed_tests(
    attributes: Mapping[str, Any], parameter: str, own_unit: Any = None
) -> dict[int, tuple[datetime, float]]:
    """Results a reeftank chemistry sensor lists, by second, bad ones dropped.

    Given in ``own_unit``, the unit the regulation counts the parameter in
    (as the sensor gives them when None).
    """
    factor = 1.0 if own_unit is None else reeftank_factor(attributes, own_unit)
    listed: dict[int, tuple[datetime, float]] = {}
    for raw in as_list(attributes.get("measurements")):
        item = as_dict(raw) or {}
        at = parse_dt(item.get("at"))
        value = item.get("value")
        if at is None or not isinstance(value, (int, float)):
            continue
        if item.get("parameter", parameter) != parameter:
            continue
        # Rounded: a converted value is the one typed, not a float beside it
        listed[int(at.timestamp())] = (at, round(float(value) * factor, 9))
    return listed


def follow_reeftank(
    series: list[Measurement], listed: Mapping[int, tuple[datetime, float]]
) -> tuple[bool, list[tuple[datetime, float]]]:
    """Bring a series in line with reeftank's results, in place.

    A result corrected there is corrected here (the user's value: no longer
    suspect); one that came from reeftank and is gone from it, within the
    results it lists, is removed; results typed on the doser stay. Returns
    whether the series changed, and the results new to it (oldest first),
    which the caller records (checked, then proposing a dose).
    """
    oldest = min(listed) if listed else None
    changed = False
    for measurement in list(series):
        key = int(measurement.at.timestamp())
        if key in listed:
            value = listed[key][1]
            if not math.isclose(measurement.value, value):
                measurement.value = value
                measurement.suspect = False
                changed = True
        elif measurement.source == REEFTANK_SOURCE and (
            oldest is None or key >= oldest
        ):
            series.remove(measurement)
            changed = True
    known = {int(m.at.timestamp()) for m in series}
    new = [listed[key] for key in sorted(listed) if key not in known]
    return changed, new


# =============================================================================
# Dose advice for reeftank
# =============================================================================


def proposal_token(proposal: Proposal) -> str:
    """Names a proposal by what it changes: from which dose to which.

    A proposal computed again to the same result is still the one the user
    was shown; a different one (a newer test, other settings, a dose changed
    on the doser) is not, and must not be applied in its place.
    """
    return f"{proposal.current:.3f}-{proposal.dose:.3f}"


def dose_advice(
    ident: str,
    status: str,
    proposal: Proposal | None,
    current: float,
    device: str,
    head: int,
    name: str | None,
) -> dict[str, Any] | None:
    """The advice of a head for a test recorded in reeftank, None without.

    ``status`` is the head's own (``proposal``, ``dose_confirmed``,
    ``retest_suggested``; any other gives no advice), ``current`` the dose
    set on the doser, ``ident`` what names the head for its integration.
    The id of the advice ends with the token of its proposal ("-" when it
    proposes nothing): see ``split_advice_id``.
    """
    kind = ADVICE_STATUS.get(status)
    if kind is None:
        return None
    advice: dict[str, Any] = {
        "id": f"{ident}:-",
        "status": kind,
        "device": device,
        "head": head,
        "name": name,
        "unit": "mL/d",
        "current": current,
        "proposed": None,
        "limited": False,
    }
    if kind == "suspect":
        return advice
    if proposal is None:
        return None
    return {
        **advice,
        "id": f"{ident}:{proposal_token(proposal)}",
        "current": proposal.current,
        "proposed": proposal.dose,
        "limited": proposal.limited,
    }


def split_advice_id(advice_id: str) -> tuple[str, str]:
    """What names the head, and the token of the proposal, of an advice id."""
    ident, _sep, token = advice_id.rpartition(":")
    return ident, token


def dose_moved(proposal: Proposal | None, current: float) -> bool:
    """Whether the dose set on the doser (``current``) is no longer the one a
    pending proposal started from: it was changed by hand meanwhile."""
    return proposal is not None and not math.isclose(
        current, proposal.current, abs_tol=0.005
    )


def apply_verdict(
    status: str, proposal: Proposal | None, token: str, current: float | None = None
) -> str | None:
    """Why the proposal an advice names cannot be applied, None when it can.

    ``stale`` when the head has no pending proposal, another one than the
    advice was about, or when the dose now set on the doser (``current``,
    when given) is not the one the proposal started from.
    """
    if (
        proposal is None
        or ADVICE_STATUS.get(status) not in ("proposal", "confirmed")
        or proposal_token(proposal) != token
    ):
        return "stale"
    if current is not None and dose_moved(proposal, current):
        return "stale"
    return None
