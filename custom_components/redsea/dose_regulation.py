"""Dose regulation of the ReefDose heads.

Two regulation modes per head, chosen with the ``regulation_mode`` select:

- ``assisted``: the user sets a target (e.g. KH 8.4 dKH) and records a test
  result from time to time. From the measurements and the volumes actually
  dosed in between, the consumption of the tank is estimated and a new daily
  dose is *proposed*. Nothing reaches the doser until the user applies it.
- ``brine``: the head holds a brine (salt dissolved in water, g/L). A
  salinity sensor (an RSCONTROL EC probe or any Home Assistant sensor) is
  sampled every few minutes and Home Assistant sends small manual doses to
  keep the salinity on target. Manual doses rather than the head's own
  schedule: when Home Assistant is down nothing is dosed, which is the safe
  side (salinity then drifts down slowly).

Volumes dosed come from the doser's ``/daily-log`` (the last 7 days, per
head), merged into a local store that keeps up to ``HISTORY_DAYS`` days.

Brine safety:

- a monthly refractometer check (a maintenance task of the RSCONTROL EC
  probe) is recorded as a ``salinity`` measurement; out of tolerance, the
  probe must be calibrated again (with a calibration solution) and the
  regulation pauses until then;
- without a check for ``PRUDENT_AFTER_DAYS`` days the salinity rise allowed
  per day is halved;
- alarms (binary sensor + ``redsea_dose_regulation_alarm`` event) when the
  salinity cannot be brought back to target, when it is too high (brine
  cannot lower it), when the sensor is lost and when a recalibration is due.

Layout of this module:

- catalogue of parameters and per-head settings,
- pure helpers (unit conversions, volume accounting, proposal, brine
  controller): no Home Assistant import is needed to call them,
- ``RegulationStore``: persistence (one file per doser),
- ``DoseRegulator``: wiring with Home Assistant (timers, device I/O).
"""

from __future__ import annotations

import logging
import math
import statistics
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from typing import Any, Final, cast

from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .catalog_tables import (
    LEGACY_TEST_IDS,
    MANUAL,
    PARAMETERS,
    WATER_TESTS,
    decimals,
    test_value,
)
from .const import DOMAIN
from .regulation_core import (  # noqa: F401 - part of this module's API
    CONSUMPTION_INTERVALS,
    DOSE_ADVISORS,
    MIN_INTERVAL_DAYS,
    PROPOSAL_DEADBAND,
    RECENCY_DECAY,
    REEFTANK_SOURCE,
    SUSPECT_FACTOR,
    Measurement,
    Proposal,
    apply_verdict,
    confirmation,
    dose_advice,
    dose_moved,
    dosed_between,
    effect_per_ml,
    estimate_consumption,
    follow_reeftank,
    is_suspect,
    listed_tests,
    load_series,
    parse_dt,
    proposal_token,
    proposal_worth_it,
    propose_dose,
    reeftank_factor,
    reeftank_linked,
    split_advice_id,
    usual_interval,
)
from .regulation_core import as_dict as _as_dict
from .regulation_core import as_list as _as_list
from .supplements import supplement_potency, supplement_regulated

_LOGGER = logging.getLogger(__name__)

# =============================================================================
# Constants
# =============================================================================

STORAGE_VERSION: Final[int] = 1
STORAGE_KEY_TPL: Final[str] = "redsea_dose_regulation_{entry_id}"

# Name of the regulator attribute on a ReefDose coordinator
REGULATOR_ATTR: Final[str] = "regulation"
# Bundled heads (Red Sea Complete Reef Care): the daily dose of head 1 (Part
# 1, calcium & magnesium) is set from a weekly calcium test; the doser
# derives the other heads from the bundle ratios (Part 2 x2, Parts 3-4 x0.5)
BUNDLE_HEAD: Final[int] = 1
BUNDLE_PARAMETER: Final[str] = "ca"
# The brine supplement (catalog "diy-brine"): the only one regulated on the
# salinity, and it is regulated on nothing else
BRINE_SUPPLEMENT_UID: Final[str] = "b99739a8-bced-420e-bbdb-86ccd14524fd"
# The potency of a supplement (the parameter it raises, and by how much 1 mL
# raises it in 100 L, from the dose given on its label) comes from the
# verified `effects` of the supplements catalog (reeftech-catalog): the
# potency a head regulated on that parameter gets while none is set.
# Source of the doser holding the volumes dosed over the last 7 days
DAILY_LOG: Final[str] = "/daily-log"
# The reeftank integration (optional): its aquariums' water volume sensors
REEFTANK_DOMAIN: Final[str] = "reeftank"
REEFTANK_VOLUME_KEY: Final[str] = "water_volume"
LITERS_PER_GALLON: Final[float] = 3.78541

# Event fired when a head enters an alarm state
EVENT_ALARM: Final[str] = "redsea_dose_regulation_alarm"

MODES: Final[list[str]] = ["off", "assisted", "brine"]

# Days of dosed volumes and measurements kept in the store
HISTORY_DAYS: Final[int] = 180
# Largest daily dose the doser accepts (mL), see number.py daily_dose
MAX_DAILY_DOSE_ML: Final[float] = 300.0

# Brine: seawater density used to turn a salinity (g/kg) into grams of salt
SEAWATER_DENSITY: Final[float] = 1.025
# Smallest manual dose the doser delivers reliably (mL)
MIN_MANUAL_DOSE_ML: Final[float] = 1.0
# Sampling of the salinity sensor
SAMPLE_INTERVAL: Final[timedelta] = timedelta(minutes=10)
# Window of the salinity average driving the regulation
AVERAGE_WINDOW: Final[timedelta] = timedelta(hours=24)
# Samples needed in the window before the first dose
MIN_SAMPLES: Final[int] = 6
# Plausible salinities (ppt); anything else is a sensor fault
SALINITY_RANGE: Final[tuple[float, float]] = (20.0, 45.0)
# A sample this far (ppt) from the running average is a glitch
MAX_JUMP_PPT: Final[float] = 2.0
# The last good sample must be this recent for the sensor to count as alive
SOURCE_TIMEOUT: Final[timedelta] = timedelta(minutes=30)
# Lost sensor for this long raises the alarm
SOURCE_ALARM_AFTER: Final[timedelta] = timedelta(hours=2)
# Salinity too low despite the doses for this long: cannot compensate
CANNOT_COMPENSATE_AFTER: Final[timedelta] = timedelta(days=3)
# Salinity too high for this long raises the alarm
TOO_SALTY_ALARM_AFTER: Final[timedelta] = timedelta(hours=24)
# Without a refractometer check for this long, the allowed rise is halved
PRUDENT_AFTER_DAYS: Final[int] = 45
# Days of salt loss estimates combined
LOSS_DAYS: Final[int] = 7
# Daily averages kept for the loss estimate
DAY_STATS_KEPT: Final[int] = 14

# Units of the salinity read as ppt as-is (lowercase)
_PPT_UNITS: Final[frozenset[str]] = frozenset({"ppt", "‰", "psu", "g/l", "g/kg"})


# The parameters a head can regulate and the water tests come from the catalog
# (catalog_tables.py): PARAMETERS and WATER_TESTS follow the loaded catalog.

STATUSES: Final[list[str]] = [
    "off",
    "bundle",
    "not_configured",
    "waiting_data",
    "in_range",
    "proposal",
    "dose_confirmed",
    "retest_suggested",
    "regulating",
    "too_salty",
    "cannot_compensate",
    "source_unavailable",
    "recalibration_required",
]

ALARMS: Final[list[str]] = [
    "too_salty",
    "cannot_compensate",
    "source_unavailable",
    "recalibration_required",
]


def _own_unit(parameter: str) -> str | None:
    """The unit the regulation counts a parameter in, None when unknown."""
    known = PARAMETERS.get(parameter)
    return known.unit if known is not None else None


@callback
def _is_chemistry_change(event_data: EventStateChangedData) -> bool:
    """A state change of a reeftank chemistry sensor (``reef_parameter``)."""
    new_state = event_data["new_state"]
    return new_state is not None and "reef_parameter" in new_state.attributes


def _pair(value: Any) -> tuple[float, float] | None:
    """A stored pair of numbers, None if it is not one."""
    items: list[Any] = (
        list(cast(tuple[Any, ...], value))
        if isinstance(value, tuple)
        else _as_list(value)
    )
    if len(items) != 2 or not all(isinstance(x, (int, float)) for x in items):
        return None
    return float(items[0]), float(items[1])


# =============================================================================
# Settings
# =============================================================================

# Bounds of the numeric settings: (min, max)
SETTING_BOUNDS: Final[dict[str, tuple[float, float]]] = {
    "target": (0.0, 2000.0),
    "potency": (0.0, 1000.0),
    "tolerance": (0.0, 500.0),
    "tank_volume": (0.0, 20000.0),
    "max_change_pct": (5.0, 100.0),
    "correction_days": (1.0, 14.0),
    "brine_concentration": (10.0, 350.0),
    "brine_max_rise": (0.1, 1.0),
    "brine_doses_per_day": (1.0, 24.0),
    "salinity_check_tolerance": (0.1, 3.0),
    "measurement": (0.0, 2000.0),
    # Reagent used by a titration test (the table of the test bounds it further)
    "reagent_ml": (0.0, 100.0),
}


@dataclass(slots=True)
class HeadSettings:
    """Regulation settings of one head.

    ``potency`` is how much one mL raises the parameter in 100 L of water
    (unit of the parameter / mL / 100 L), as printed on most supplements.
    ``tank_volume`` 0 means "found automatically" (see DoseRegulator.volume).
    ``measurement`` is the value typed in before pressing "record".
    ``test_kit`` is the id of the catalog water test the result is read with
    (``manual``: typed in); with a test, ``reagent_ml`` (the amount of reagent
    used, in the unit of the test's table) gives the measurement.
    ``last_tests`` remembers the test last chosen for each parameter: coming
    back to a parameter brings its test back.
    """

    mode: str = "off"
    parameter: str = "kh"
    target: float = PARAMETERS["kh"].target
    potency: float = 0.0
    tolerance: float = PARAMETERS["kh"].tolerance
    tank_volume: float = 0.0
    max_change_pct: float = 20.0
    correction_days: float = 3.0
    brine_concentration: float = 200.0
    brine_max_rise: float = 0.5
    brine_doses_per_day: float = 12.0
    salinity_check_tolerance: float = 1.0
    salinity_source: str = ""
    measurement: float = 0.0
    test_kit: str = MANUAL
    reagent_ml: float = 0.0
    last_tests: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: Any) -> HeadSettings:
        """Settings read back from the store; unknown or bad values dropped."""
        settings = cls()
        data = _as_dict(raw)
        if data is None:
            return settings
        for f in fields(cls):
            if f.name not in data:
                continue
            value = data[f.name]
            if f.name == "test_kit":
                # Kits of the first versions are catalog tests now
                value = LEGACY_TEST_IDS.get(value, value)
            try:
                settings.set(f.name, value, reset_parameter=False)
            except ValueError:
                _LOGGER.debug("Dropping stored setting %s=%r", f.name, data[f.name])
        return settings

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def set(self, key: str, value: Any, reset_parameter: bool = True) -> None:
        """Change one setting, checked.

        Choosing another parameter (or the brine mode, which regulates the
        salinity) brings the target and tolerance of that parameter, unless
        ``reset_parameter`` is False (reading the store back).

        @raise ValueError: unknown key or invalid value
        """
        if key == "mode":
            if value not in MODES:
                raise ValueError(f"unknown mode {value!r}")
            self.mode = value
            if reset_parameter:
                if value == "brine" and self.parameter != "salinity":
                    self._use_parameter("salinity")
                elif value == "assisted" and self.parameter == "salinity":
                    self._use_parameter("kh")
            return
        if key == "parameter":
            if value not in PARAMETERS:
                raise ValueError(f"unknown parameter {value!r}")
            # The brine regulates the salinity, and only the brine does
            if reset_parameter and (self.mode == "brine") != (value == "salinity"):
                raise ValueError(f"parameter {value!r} not allowed in {self.mode} mode")
            if reset_parameter and value != self.parameter:
                self._use_parameter(value)
            else:
                self.parameter = value
            return
        if key == "salinity_source":
            if not isinstance(value, str):
                raise ValueError("salinity_source must be an entity id")
            self.salinity_source = value
            return
        if key == "last_tests":
            if not isinstance(value, dict):
                raise ValueError("last_tests must map parameters to test ids")
            last_tests: dict[str, str] = {}
            for parameter, test in cast(dict[Any, Any], value).items():
                if not isinstance(parameter, str) or not isinstance(test, str):
                    raise ValueError("last_tests must map parameters to test ids")
                last_tests[parameter] = LEGACY_TEST_IDS.get(test, test)
            self.last_tests = last_tests
            return
        if key == "test_kit":
            if value != MANUAL and (
                value not in WATER_TESTS
                or WATER_TESTS[value].parameter != self.parameter
            ):
                raise ValueError(f"water test {value!r} does not test {self.parameter}")
            if value != self.test_kit:
                # The reading of another syringe means nothing for this one
                self.reagent_ml = 0.0
            self.test_kit = value
            self.last_tests[self.parameter] = value
            return
        if key not in SETTING_BOUNDS:
            raise ValueError(f"unknown setting {key!r}")
        try:
            number = float(value)
        except (TypeError, ValueError) as err:
            raise ValueError(f"{key} must be a number") from err
        low, high = SETTING_BOUNDS[key]
        if not math.isfinite(number) or not low <= number <= high:
            raise ValueError(f"{key} must be within [{low}, {high}]")
        if key == "reagent_ml" and self.test_kit != MANUAL:
            # Checked against the table of the test before it is kept
            WATER_TESTS[self.test_kit].value(number)
        setattr(self, key, number)

    def _use_parameter(self, parameter: str) -> None:
        param = PARAMETERS[parameter]
        self.parameter = parameter
        self.target = param.target
        self.tolerance = param.tolerance
        # A test measures one parameter only: the one last used for this
        # parameter comes back, typing in otherwise
        remembered = self.last_tests.get(parameter, MANUAL)
        if remembered != MANUAL and (
            remembered not in WATER_TESTS
            or WATER_TESTS[remembered].parameter != parameter
        ):
            remembered = MANUAL
        if remembered != self.test_kit:
            self.test_kit = remembered
            self.reagent_ml = 0.0

    def kit_measurement(self) -> float | None:
        """Test result worked out from the reagent used, None if typed in.

        @raise ValueError: unknown test, or an amount its table does not cover
        """
        value = test_value(self.test_kit, self.reagent_ml)
        if value is None:
            return None
        low, high = SETTING_BOUNDS["measurement"]
        return min(
            max(round(value, decimals(PARAMETERS[self.parameter].step)), low), high
        )


# =============================================================================
# Pure helpers: salinity units
# =============================================================================


def pss78(conductivity_ms_cm: float, temperature_c: float = 25.0) -> float:
    """Practical salinity (PSS-78) of a conductivity at a temperature.

    Reef probes report a conductivity compensated to 25 °C, hence the
    default. Pressure is neglected (surface water).
    """
    a = (0.0080, -0.1692, 25.3851, 14.0941, -7.0261, 2.7081)
    b = (0.0005, -0.0056, -0.0066, -0.0375, 0.0636, -0.0144)
    c = (0.6766097, 2.00564e-2, 1.104259e-4, -6.9698e-7, 1.0031e-9)
    t = temperature_c
    ratio = conductivity_ms_cm / 42.914
    rt = sum(ci * t**i for i, ci in enumerate(c))
    root = math.sqrt(max(ratio / rt, 0.0))
    salinity = sum(ai * root**i for i, ai in enumerate(a))
    delta = (
        (t - 15) / (1 + 0.0162 * (t - 15)) * sum(bi * root**i for i, bi in enumerate(b))
    )
    return salinity + delta


def sg_to_ppt(specific_gravity: float) -> float:
    """Salinity of a specific gravity at 25 °C (1.0264 -> 35 ppt).

    Linear in the reef range, which is all that is needed here.
    """
    return (specific_gravity - 1.0) * 1000.0 * 35.0 / 26.4


def to_ppt(value: Any, unit: str | None) -> float | None:
    """Salinity in ppt of a sensor value in its unit, None if unknown."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    u = (unit or "").strip().lower()
    if u in _PPT_UNITS:
        return number
    if u == "ms/cm":
        return pss78(number)
    if u in ("µs/cm", "us/cm"):
        return pss78(number / 1000.0)
    if u in ("sg", "") and 1.0 < number < 1.1:
        return sg_to_ppt(number)
    return None


def salinity_unit_supported(unit: str | None) -> bool:
    """Whether a sensor with this unit can drive the brine regulation."""
    u = (unit or "").strip().lower()
    return u in _PPT_UNITS or u in ("ms/cm", "µs/cm", "us/cm", "sg")


# =============================================================================
# Pure helpers: dosed volumes
# =============================================================================


def cloud_volume_l(aquarium: dict[str, Any]) -> float | None:
    """Net water volume (L) of a ReefBeat cloud aquarium, else its gross
    volume; converted when the account counts in gallons."""
    for key in ("net_water_volume", "water_volume"):
        value = aquarium.get(key)
        if isinstance(value, (int, float)) and value > 0:
            unit = str(aquarium.get("measuring_unit") or "").lower()
            liters = value * LITERS_PER_GALLON if "gallon" in unit else value
            return round(float(liters), 1)
    return None


# =============================================================================
# Pure helpers: assisted mode
# =============================================================================


# =============================================================================
# Pure helpers: assisted mode (the computation is in regulation_core.py)
# =============================================================================


def _load_series(raw: Any) -> list[Measurement]:
    """A stored chemistry series of a parameter the regulation knows."""
    return load_series(raw, PARAMETERS)


def compute_proposal(
    settings: HeadSettings,
    measured: float,
    current_dose: float,
    consumption: float | None,
    effect: float,
    at: datetime,
    test_days: float | None = None,
) -> Proposal:
    """New daily dose of a head (see regulation_core.propose_dose)."""
    return propose_dose(
        target=settings.target,
        tolerance=settings.tolerance,
        correction_days=settings.correction_days,
        max_change_pct=settings.max_change_pct,
        max_rate=PARAMETERS[settings.parameter].max_rate,
        measured=measured,
        current_dose=current_dose,
        consumption=consumption,
        effect=effect,
        at=at,
        max_dose=MAX_DAILY_DOSE_ML,
        test_days=test_days,
    )


# =============================================================================
# Pure helpers: brine mode
# =============================================================================


def ppt_to_ml(ppt: float, volume_l: float, concentration_g_l: float) -> float:
    """Brine volume (mL) raising the salinity of the tank by ``ppt``."""
    grams = ppt * volume_l * SEAWATER_DENSITY
    return grams / concentration_g_l * 1000.0


def ml_to_ppt(ml: float, volume_l: float, concentration_g_l: float) -> float:
    """Salinity rise (ppt) of ``ml`` of brine in the tank."""
    grams = ml / 1000.0 * concentration_g_l
    return grams / (volume_l * SEAWATER_DENSITY)


def estimate_loss(
    day_avgs: dict[str, float],
    day_ml: dict[str, float],
    volume_l: float,
    concentration_g_l: float,
) -> float | None:
    """Salt lost by the tank (ppt/day): added by the brine minus the rise.

    Uses consecutive days having both an average salinity and a dosed
    volume; the median of the last ``LOSS_DAYS`` makes one bad day
    harmless. Never negative (brine cannot remove salt).
    """
    days = sorted(day_avgs)
    losses: list[float] = []
    for previous, current in pairwise(days):
        if date.fromisoformat(current) - date.fromisoformat(previous) != timedelta(
            days=1
        ):
            continue
        if current not in day_ml:
            continue
        added = ml_to_ppt(day_ml[current], volume_l, concentration_g_l)
        losses.append(added - (day_avgs[current] - day_avgs[previous]))
    if not losses:
        return None
    return max(statistics.median(losses[-LOSS_DAYS:]), 0.0)


@dataclass(slots=True)
class BrinePlan:
    """What the brine regulation needs for the coming day."""

    need_ppt: float  # salinity to add per day, after the caps
    raw_need_ppt: float  # before the caps
    ml_per_day: float  # brine to dose per day, all doses
    capped: bool


def brine_plan(
    settings: HeadSettings,
    average: float,
    loss: float | None,
    volume_l: float,
    prudent: bool,
) -> BrinePlan:
    """Daily need: the salt lost, plus a share of the gap to the target.

    Too salty: only the loss is compensated, reduced by the excess, so the
    salinity comes down with the losses (brine cannot remove salt).
    """
    error = settings.target - average
    base = loss or 0.0
    correction = 0.0
    if abs(error) > settings.tolerance:
        correction = error / settings.correction_days
    raw = base + correction
    cap = settings.brine_max_rise * (0.5 if prudent else 1.0)
    need = max(0.0, min(raw, cap))
    return BrinePlan(
        need_ppt=need,
        raw_need_ppt=raw,
        ml_per_day=ppt_to_ml(need, volume_l, settings.brine_concentration),
        capped=raw > cap,
    )


def slot_dose(
    ml_per_day: float, doses_per_day: float, carry: float
) -> tuple[float, float]:
    """Dose of one slot and the carry to the next.

    Doses under ``MIN_MANUAL_DOSE_ML`` are carried until they add up; a dose
    is rounded down to 0.1 mL (the doser's step), the rest carried.
    """
    if ml_per_day <= 0:
        return 0.0, 0.0
    wanted = ml_per_day / doses_per_day + carry
    if wanted < MIN_MANUAL_DOSE_ML:
        return 0.0, wanted
    dose = math.floor(wanted * 10.0) / 10.0
    return dose, wanted - dose


# =============================================================================
# Misc helpers
# =============================================================================


def daily_log_volumes(
    payload: Any, heads: Iterable[int]
) -> dict[int, dict[str, float]]:
    """Per head, the volumes of the doser's ``/daily-log``, by ISO date.

    The doser dates each day with the epoch of its midnight (UTC).
    """
    out: dict[int, dict[str, float]] = {head: {} for head in heads}
    data = _as_dict(payload)
    for item in _as_list(data.get("daily") if data else None):
        day = _as_dict(item)
        stamp = day.get("date") if day else None
        if day is None or not isinstance(stamp, (int, float)):
            continue
        iso = datetime.fromtimestamp(stamp, UTC).date().isoformat()
        for head, volumes in out.items():
            volume = day.get(str(head))
            if isinstance(volume, (int, float)) and volume >= 0:
                volumes[iso] = float(volume)
    return out


# =============================================================================
# Persistence
# =============================================================================


@dataclass(slots=True)
class HeadState:
    """Everything stored for one head."""

    settings: HeadSettings
    # ISO date -> mL dosed that day (all doses of the head)
    daily: dict[str, float]
    measurements: list[Measurement]
    proposal: Proposal | None
    # Applied or dismissed proposals: {"at", "from", "to", "action"}
    history: list[dict[str, Any]]
    # Brine regulation
    samples: list[tuple[float, float]]  # (epoch, ppt) over AVERAGE_WINDOW
    day_sums: dict[str, tuple[float, int]]  # ISO date -> (sum ppt, count)
    carry: float
    next_slot: datetime | None
    last_check: datetime | None
    recal_since: datetime | None
    # Since when the current deviation (too low / too high / no sensor) lasts
    deviation: str | None
    deviation_since: datetime | None
    last_good_sample: datetime | None
    # Last computed state, shown by the entities
    status: str
    alarm: str | None
    details: dict[str, Any]

    @classmethod
    def empty(cls) -> HeadState:
        return cls(
            settings=HeadSettings(),
            daily={},
            measurements=[],
            proposal=None,
            history=[],
            samples=[],
            day_sums={},
            carry=0.0,
            next_slot=None,
            last_check=None,
            recal_since=None,
            deviation=None,
            deviation_since=None,
            last_good_sample=None,
            status="off",
            alarm=None,
            details={},
        )

    @classmethod
    def from_dict(cls, raw: Any) -> HeadState:
        state = cls.empty()
        data = _as_dict(raw)
        if data is None:
            return state
        state.settings = HeadSettings.from_dict(data.get("settings"))
        daily = _as_dict(data.get("daily")) or {}
        state.daily = {
            k: float(v) for k, v in daily.items() if isinstance(v, (int, float))
        }
        state.measurements = [
            m
            for m in (
                Measurement.from_dict(r, PARAMETERS)
                for r in _as_list(data.get("measurements"))
            )
            if m is not None
        ]
        state.proposal = Proposal.from_dict(data.get("proposal"))
        state.history = [
            h for h in (_as_dict(i) for i in _as_list(data.get("history"))) if h
        ]
        brine = _as_dict(data.get("brine")) or {}
        state.samples = [
            (float(p[0]), float(p[1]))
            for p in (_pair(i) for i in _as_list(brine.get("samples")))
            if p is not None
        ]
        state.day_sums = {
            k: (p[0], int(p[1]))
            for k, p in (
                (k, _pair(v))
                for k, v in (_as_dict(brine.get("day_sums")) or {}).items()
            )
            if p is not None
        }
        carry = brine.get("carry")
        state.carry = float(carry) if isinstance(carry, (int, float)) else 0.0
        state.next_slot = parse_dt(brine.get("next_slot"))
        state.last_check = parse_dt(brine.get("last_check"))
        state.recal_since = parse_dt(brine.get("recal_since"))
        deviation = brine.get("deviation")
        state.deviation = deviation if isinstance(deviation, str) else None
        state.deviation_since = parse_dt(brine.get("deviation_since"))
        state.last_good_sample = parse_dt(brine.get("last_good_sample"))
        return state

    def as_dict(self) -> dict[str, Any]:
        def iso(value: datetime | None) -> str | None:
            return value.isoformat() if value is not None else None

        return {
            "settings": self.settings.as_dict(),
            "daily": self.daily,
            "proposal": self.proposal.as_dict() if self.proposal else None,
            "history": self.history,
            "brine": {
                "samples": [list(s) for s in self.samples],
                "day_sums": {k: list(v) for k, v in self.day_sums.items()},
                "carry": self.carry,
                "next_slot": iso(self.next_slot),
                "last_check": iso(self.last_check),
                "recal_since": iso(self.recal_since),
                "deviation": self.deviation,
                "deviation_since": iso(self.deviation_since),
                "last_good_sample": iso(self.last_good_sample),
            },
        }

    def prune(self, now: datetime) -> None:
        """Drop what is older than the history kept."""
        oldest = (now - timedelta(days=HISTORY_DAYS)).date().isoformat()
        self.daily = {k: v for k, v in self.daily.items() if k >= oldest}
        self.history = self.history[-50:]
        kept_days = sorted(self.day_sums)[-DAY_STATS_KEPT:]
        self.day_sums = {k: self.day_sums[k] for k in kept_days}


class RegulationStore:
    """Persistent regulation state of the heads of one doser."""

    def __init__(
        self, hass: HomeAssistant, entry_id: str, heads: Iterable[int]
    ) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, STORAGE_KEY_TPL.format(entry_id=entry_id)
        )
        self.heads: dict[int, HeadState] = {head: HeadState.empty() for head in heads}
        # Test results shared by chemistry (``kh``, ``ca``…), tank-wide: a
        # measurement is a property of the water, not of the head that dosed.
        self.chemistry: dict[str, list[Measurement]] = {}
        self._listeners: list[Callable[[], None]] = []

    async def async_load(self) -> None:
        raw = await self._store.async_load() or {}
        stored = _as_dict(raw.get("heads")) or {}
        for head in self.heads:
            self.heads[head] = HeadState.from_dict(stored.get(str(head)))
        chemistry = _as_dict(raw.get("chemistry"))
        if chemistry is None:
            self._migrate_head_measurements()
        else:
            self.chemistry = {
                parameter: series
                for parameter, series in (
                    (p, _load_series(v)) for p, v in chemistry.items()
                )
                if parameter in PARAMETERS and series
            }
        # The per-head series is now only a migration carrier; free it.
        for state in self.heads.values():
            state.measurements = []

    def _migrate_head_measurements(self) -> None:
        """Fold the old per-head measurements into the shared series (once).

        Results stored before chemistry was tank-wide were kept under each
        head; the same test could sit on several heads, so fold and dedup.
        """
        seen: set[tuple[str, str, float]] = set()
        for state in self.heads.values():
            for m in state.measurements:
                key = (m.parameter, m.at.replace(microsecond=0).isoformat(), m.value)
                if key in seen:
                    continue
                seen.add(key)
                self.chemistry.setdefault(m.parameter, []).append(m)
        for series in self.chemistry.values():
            series.sort(key=lambda m: m.at)

    def series(self, parameter: str) -> list[Measurement]:
        """The shared series of a chemistry, created empty on first use."""
        return self.chemistry.setdefault(parameter, [])

    def prune_series(self, now: datetime) -> None:
        """Drop results older than the history kept, series by series."""
        limit = now - timedelta(days=HISTORY_DAYS)
        for parameter, serie in list(self.chemistry.items()):
            kept = [m for m in serie if m.at >= limit]
            if kept:
                self.chemistry[parameter] = kept
            else:
                del self.chemistry[parameter]

    def _data(self) -> dict[str, Any]:
        return {
            "heads": {str(h): s.as_dict() for h, s in self.heads.items()},
            "chemistry": {
                parameter: [m.as_dict() for m in serie]
                for parameter, serie in self.chemistry.items()
            },
        }

    async def async_save(self) -> None:
        await self._store.async_save(self._data())
        self.notify()

    @callback
    def async_delay_save(self) -> None:
        """Save a bit later (frequent changes: samples, daily volumes)."""
        self._store.async_delay_save(self._data, 60)
        self.notify()

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def _remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _remove

    def notify(self) -> None:
        for listener in list(self._listeners):
            listener()


# =============================================================================
# Home Assistant wiring
# =============================================================================


# Settings changing the proposal of the assisted mode
_PROPOSAL_SETTINGS: Final[frozenset[str]] = frozenset(
    {
        "target",
        "potency",
        "tolerance",
        "tank_volume",
        "max_change_pct",
        "correction_days",
        "parameter",
    }
)


class DoseRegulator:
    """Regulation of the heads of one ReefDose coordinator."""

    def __init__(
        self, hass: HomeAssistant, device: Any, store: RegulationStore
    ) -> None:
        self.hass = hass
        self.device = device
        self.store = store
        self._unsubs: list[CALLBACK_TYPE] = []
        self._last_day: date | None = None
        # Supplement uid of each head, as last seen on the doser
        self._supplements: dict[int, Any] = {}

    # ---- lifecycle -------------------------------------------------------

    async def async_start(self) -> None:
        """Read the dosed volumes, then sample the sensors every few minutes."""
        await self.async_sync_daily_log()
        defaulted = False
        for head in self.store.heads:
            self._supplements[head] = self._supplement_uid(head)
            defaulted = self._supplement_potency(head) or defaulted
            self.refresh_status(head)
        if defaulted:
            await self.store.async_save()
        self._unsubs.append(
            async_track_time_interval(self.hass, self._async_tick, SAMPLE_INTERVAL)
        )
        self._unsubs.append(self.device.async_add_listener(self._device_updated))
        # Tests recorded in reeftank (the canonical home of a test) reach the
        # regulation as soon as their chemistry sensor changes
        self._unsubs.append(
            self.hass.bus.async_listen(
                EVENT_STATE_CHANGED,
                self._reeftank_changed,
                event_filter=_is_chemistry_change,
            )
        )
        if await self.async_sync_reeftank():
            await self.store.async_save()

    def _supplement_uid(self, head: int) -> Any:
        return self.device.get_data(
            f"$.sources[?(@.name=='/head/{head}/settings')].data.supplement.uid",
            True,
        )

    @callback
    def _device_updated(self) -> None:
        """The doser was read: a head whose supplement changed (brine put
        on or taken off) offers other modes, its status follows at once
        rather than at the next change of the regulation."""
        changed = False
        for head in self.store.heads:
            uid = self._supplement_uid(head)
            if uid != self._supplements.get(head):
                self._supplements[head] = uid
                if self._supplement_potency(head):
                    self.hass.async_create_task(self.store.async_save())
                self.refresh_status(head)
                changed = True
        if changed:
            self.store.notify()

    def supplement_potency(self, head: int) -> tuple[str, float] | None:
        """The parameter the supplement of a head raises and its potency, for
        the supplements whose label tells them (verified catalog data)."""
        return supplement_potency(self.hass, str(self._supplement_uid(head)))

    def _supplement_potency(self, head: int) -> bool:
        """Give a head regulated on what its supplement raises the potency of
        the supplement, while none is set; a new proposal follows. Whether it
        was given."""
        settings = self.store.heads[head].settings
        known = self.supplement_potency(head)
        if (
            known is None
            or settings.mode != "assisted"
            or settings.potency > 0
            or settings.parameter != known[0]
        ):
            return False
        settings.potency = known[1]
        _LOGGER.debug(
            "%s head %s: potency of the supplement, %s", self.device.title, head, known
        )
        self._propose(head)
        return True

    @callback
    def async_stop(self) -> None:
        while self._unsubs:
            self._unsubs.pop()()

    def now(self) -> datetime:
        return dt_util.now()

    # ---- device ----------------------------------------------------------

    def head_state(self, head: int) -> HeadState:
        return self.store.heads[head]

    def series(self, head: int) -> list[Measurement]:
        """The shared chemistry series of the head's regulated parameter."""
        return self.store.series(self.head_state(head).settings.parameter)

    def measured_value(self, head: int) -> tuple[float | None, str | None]:
        """Latest reading of the head's chemistry and where it comes from.

        Single entry point for the card and the proposal. The reeftank
        per-chemistry sensor of the doser's aquarium wins (the canonical
        home of a test); else the shared manual-test series kept here;
        None when nothing was tested.
        """
        parameter = self.head_state(head).settings.parameter
        reeftank = self.reeftank_measurement(parameter)
        if reeftank is not None:
            return reeftank, "reeftank"
        serie = self.series(head)
        if serie:
            return serie[-1].value, "manual"
        return None, None

    def bundled(self) -> bool:
        return bool(
            self.device.get_data(
                "$.sources[?(@.name=='/dashboard')].data.bundled_heads", True
            )
        )

    def current_dose(self, head: int) -> float:
        """Daily dose set on the head (mL), 0 if unknown."""
        value = self.device.get_data(
            f"$.sources[?(@.name=='/head/{head}/settings')].data.schedule.dd", True
        )
        return float(value) if isinstance(value, (int, float)) else 0.0

    def is_brine_head(self, head: int) -> bool:
        """Whether the head holds the brine supplement."""
        return self._supplement_uid(head) == BRINE_SUPPLEMENT_UID

    def is_regulated_supplement(self, head: int) -> bool:
        """Whether a test can drive the supplement of a head: not a nutrient
        reducer (NO3PO4-X lowers what it acts on) nor a food."""
        uid = self._supplement_uid(head)
        return supplement_regulated(self.hass, uid if isinstance(uid, str) else None)

    def modes(self, head: int) -> list[str]:
        """Regulation modes offered by a head, after its supplement: the
        brine head is regulated on the salinity, the others on a test, but
        for the supplements no test drives."""
        if self.is_brine_head(head):
            return ["off", "brine"]
        return ["off", "assisted"] if self.is_regulated_supplement(head) else ["off"]

    def scheduled_dose(self, head: int) -> float:
        """Daily dose the head doses by itself (0 when its schedule is off)."""
        enabled = self.device.get_data(
            f"$.sources[?(@.name=='/head/{head}/settings')].data.schedule_enabled",
            True,
        )
        return self.current_dose(head) if enabled is not False else 0.0

    async def async_sync_daily_log(self) -> None:
        """Merge the doser's last 7 days of dosed volumes into the store."""
        await self.device.my_api.fetch_config(DAILY_LOG)
        payload = self.device.get_data(
            f"$.sources[?(@.name=='{DAILY_LOG}')].data", True
        )
        if not isinstance(payload, dict):
            _LOGGER.debug("%s: %s unavailable", self.device.title, DAILY_LOG)
            return
        volumes = daily_log_volumes(payload, self.store.heads)
        now = self.now()
        for head, days in volumes.items():
            state = self.store.heads[head]
            state.daily.update(days)
            state.prune(now)
        self.store.prune_series(now)
        await self.store.async_save()

    async def _async_stop_schedule(self, head: int) -> None:
        """Switch the head's own schedule off: in brine mode Home Assistant
        doses the whole plan with manual doses, nothing else doses the brine.
        Leaving the brine mode does not switch it back on, that is the user's
        call."""
        path = f"$.sources[?(@.name=='/head/{head}/settings')].data.schedule_enabled"
        if self.device.get_data(path, True) is False:
            return
        self.device.set_data(path, False)
        await self.device.push_values(source="/configuration", head=head)
        await self.device.async_request_refresh()

    async def async_apply_dose(self, head: int, dose: float) -> None:
        """Set the head's daily dose on the doser."""
        self.device.set_data(
            f"$.sources[?(@.name=='/head/{head}/settings')].data.schedule.dd",
            int(dose) if float(dose).is_integer() else dose,
        )
        await self.device.push_values(source="/configuration", head=head)
        await self.device.async_request_refresh()

    # ---- tank volume -----------------------------------------------------

    def volume(self, head: int) -> tuple[float | None, str | None]:
        """Water volume (L) and where it comes from.

        The user's value wins; else the volume of the reeftank aquarium of
        the doser; else the net water volume of its ReefBeat cloud aquarium.
        """
        settings = self.store.heads[head].settings
        if settings.tank_volume > 0:
            return settings.tank_volume, "user"
        aquarium = self._cloud_aquarium()
        reeftank = self.reeftank_volume(aquarium)
        if reeftank is not None:
            return reeftank, "reeftank"
        cloud = cloud_volume_l(aquarium) if aquarium is not None else None
        if cloud is not None:
            return cloud, "cloud"
        return None, None

    def reeftank_volume(self, aquarium: dict[str, Any] | None) -> float | None:
        """Volume (L) of the reeftank aquarium holding the doser.

        Read from the ``water_volume`` sensors of the reeftank integration
        (an optional integration: nothing is imported from it). An
        aquarium holds the doser when the doser or one of its heads is
        placed on its views, or when it is linked to the doser's ReefBeat
        cloud aquarium.
        """
        devices = self._tank_devices()
        cloud_uid = aquarium.get("uid") if aquarium else None
        for entity in er.async_get(self.hass).entities.values():
            if entity.platform != REEFTANK_DOMAIN or not str(entity.unique_id).endswith(
                f"_{REEFTANK_VOLUME_KEY}"
            ):
                continue
            state = self.hass.states.get(entity.entity_id)
            if state is None:
                continue
            try:
                value = float(state.state)
            except ValueError:
                continue
            if not math.isfinite(value) or value <= 0:
                continue
            placed = _as_list(state.attributes.get("device_ids"))
            cloud = _as_dict(state.attributes.get("cloud")) or {}
            linked = (
                cloud_uid is not None
                and cloud.get("provider") == DOMAIN
                and cloud.get("uid") == cloud_uid
            )
            if linked or devices.intersection(placed):
                return round(value, 1)
        return None

    def _tank_devices(self) -> set[str]:
        """Device ids of the doser and of its heads."""
        return {
            entry.id
            for entry in (
                self._device_entry(self.device.model_id),
                *(
                    self._device_entry(f"{self.device.model_id}_head_{head}")
                    for head in self.store.heads
                ),
            )
            if entry is not None
        }

    def reeftank_chemistry(self, parameter: str) -> State | None:
        """The reeftank sensor of a chemistry in the doser's aquarium.

        Matched to the aquarium as the volume is, whatever its value (an
        aquarium whose last test was deleted reads unknown, and has no
        result left to sync).
        """
        aquarium = self._cloud_aquarium()
        cloud = (DOMAIN, aquarium["uid"]) if aquarium and aquarium.get("uid") else None
        devices = self._tank_devices()
        for entity in er.async_get(self.hass).entities.values():
            if entity.platform != REEFTANK_DOMAIN:
                continue
            state = self.hass.states.get(entity.entity_id)
            if state is None or state.attributes.get("reef_parameter") != parameter:
                continue
            if reeftank_linked(state.attributes, devices, cloud):
                return state
        return None

    def _regulated_heads(self, parameter: str) -> list[int]:
        """Heads in assisted mode regulated on a chemistry."""
        return [
            head
            for head, state in self.store.heads.items()
            if state.settings.mode == "assisted"
            and state.settings.parameter == parameter
            and state.settings.mode in self.modes(head)
        ]

    @callback
    def _reeftank_changed(self, event: Event[EventStateChangedData]) -> None:
        """A reeftank chemistry sensor changed: sync the tests if it is the
        one of a regulated chemistry of this doser's aquarium."""
        new_state = event.data["new_state"]
        assert new_state is not None  # see _is_chemistry_change
        parameter = new_state.attributes.get("reef_parameter")
        if not isinstance(parameter, str) or not self._regulated_heads(parameter):
            return
        own = self.reeftank_chemistry(parameter)
        if own is None or own.entity_id != event.data["entity_id"]:
            return
        self.hass.async_create_task(self._async_reeftank_sync_one(parameter, own))

    async def _async_reeftank_sync_one(self, parameter: str, state: State) -> None:
        if self._sync_reeftank(parameter, state):
            await self.store.async_save()
            self.store.notify()

    async def async_sync_reeftank(self) -> bool:
        """Sync every regulated chemistry from reeftank; whether any changed."""
        changed = False
        for parameter in {
            state.settings.parameter for state in self.store.heads.values()
        }:
            if not self._regulated_heads(parameter):
                continue
            own = self.reeftank_chemistry(parameter)
            if own is not None:
                changed = self._sync_reeftank(parameter, own) or changed
        return changed

    def _sync_reeftank(self, parameter: str, state: State) -> bool:
        """Bring the series of a chemistry in line with reeftank's results.

        Reeftank is the canonical home of a test: a result found there and
        not here is recorded (checked against the consumption, as one typed
        on the head, and proposing a new dose); one corrected there is
        corrected here; one coming from reeftank and gone from it (within
        the results it lists) is removed. Results typed on the head stay.
        Whether anything changed.
        """
        heads = self._regulated_heads(parameter)
        if not heads:
            return False
        changed, new = follow_reeftank(
            self.store.series(parameter),
            listed_tests(state.attributes, parameter, _own_unit(parameter)),
        )
        for at, value in new:
            # One head records it (the series is shared): its suspect check
            # and its proposal
            self._record_test(heads[0], value, parameter, at, REEFTANK_SOURCE)
        recorded = bool(new)
        changed = changed or recorded
        if changed:
            for head in heads:
                if not recorded or head != heads[0]:
                    self._propose(head)
                self.refresh_status(head)
        return changed

    def reeftank_measurement(self, parameter: str) -> float | None:
        """Latest value of a chemistry from the reeftank aquarium, if any.

        Read from the reeftank per-chemistry sensors (an optional
        integration: nothing is imported from it), matched to the doser's
        aquarium exactly as the volume is. The sensor marks itself with a
        ``reef_parameter`` attribute, so a short key (``i``, ``k``) is never
        confused with another entity. Given in the unit the regulation
        counts the parameter in (reeftank has the trace elements in ppb).
        """
        aquarium = self._cloud_aquarium()
        devices = self._tank_devices()
        cloud_uid = aquarium.get("uid") if aquarium else None
        for entity in er.async_get(self.hass).entities.values():
            if entity.platform != REEFTANK_DOMAIN:
                continue
            state = self.hass.states.get(entity.entity_id)
            if state is None or state.attributes.get("reef_parameter") != parameter:
                continue
            try:
                value = float(state.state)
            except ValueError:
                continue
            if not math.isfinite(value):
                continue
            placed = _as_list(state.attributes.get("device_ids"))
            cloud = _as_dict(state.attributes.get("cloud")) or {}
            linked = (
                cloud_uid is not None
                and cloud.get("provider") == DOMAIN
                and cloud.get("uid") == cloud_uid
            )
            if linked or devices.intersection(placed):
                factor = reeftank_factor(state.attributes, _own_unit(parameter))
                return round(value * factor, 9)
        return None

    def _cloud_aquarium(self) -> dict[str, Any] | None:
        """The ReefBeat cloud aquarium holding the doser, if any."""
        from .websocket import cloud_aquariums

        entry = self._device_entry(self.device.model_id)
        if entry is None:
            return None
        for aquarium in cloud_aquariums(self.hass):
            if entry.id in aquarium.get("device_ids", []):
                return aquarium
        return None

    def _device_entry(self, ident: str) -> dr.DeviceEntry | None:
        """Device registry entry of the doser or of one of its heads."""
        dev_reg = dr.async_get(self.hass)
        identifier = (DOMAIN, ident)
        config_entry = getattr(self.device, "_entry", None)
        lookup = getattr(dev_reg, "async_get_device_by_identifier", None)
        if lookup is None:  # pragma: no cover - Home Assistant < 2026.10
            return dev_reg.async_get_device(identifiers={identifier})
        if config_entry is None:
            return None
        return lookup(identifier, config_entry.entry_id)

    # ---- settings --------------------------------------------------------

    async def async_set(self, head: int, key: str, value: Any) -> None:
        """Change a setting of a head, then recompute its state."""
        state = self.store.heads[head]
        if key == "mode" and value not in self.modes(head):
            raise ValueError(
                "brine mode needs the brine supplement on the head"
                if value == "brine"
                else f"{value} mode is not available with the head's supplement"
            )
        bundled = self.bundled()
        if bundled:
            self._check_bundle(head, key, value)
        elif key in ("mode", "parameter"):
            self._check_single_regulator(head, key, value)
        state.settings.set(key, value)
        if bundled and key == "mode" and value == "assisted":
            state.settings.set("parameter", BUNDLE_PARAMETER)
        elif key == "mode" and value == "assisted" and state.settings.potency <= 0:
            # A Red Sea supplement: regulated on what it raises
            known = self.supplement_potency(head)
            if known is not None and known[0] != state.settings.parameter:
                state.settings.set("parameter", known[0])
        if key == "mode":
            state.proposal = None
            state.carry = 0.0
            state.next_slot = None
            state.deviation = None
            state.deviation_since = None
        if key in ("mode", "parameter", "potency"):
            self._supplement_potency(head)
        if key in _PROPOSAL_SETTINGS and state.settings.mode == "assisted":
            self._propose(head)
        if key == "mode" and value == "brine":
            await self._async_stop_schedule(head)
        if key == "salinity_source":
            # Another sensor: the samples of the former one mean nothing
            state.samples = []
        if key in ("test_kit", "reagent_ml", "parameter"):
            # The syringe reading gives the test result to record
            measured = state.settings.kit_measurement()
            if measured is not None:
                state.settings.measurement = measured
        if key in ("mode", "salinity_source") and self._brine_runs(head):
            # First sample now rather than at the next tick
            self._sample(head, self.now())
        if key != "measurement":
            self.refresh_status(head)
        await self.store.async_save()

    @staticmethod
    def _check_bundle(head: int, key: str, value: Any) -> None:
        """Bundled heads: only head 1 (Part 1) is set, in assisted mode on
        the calcium; the doser derives the other heads from the bundle
        ratios.

        @raise ValueError: a setting a bundle does not allow
        """
        if key == "mode" and value != "off":
            if head != BUNDLE_HEAD:
                raise ValueError(f"bundled heads: only head {BUNDLE_HEAD} is regulated")
            if value != "assisted":
                raise ValueError("bundled heads: assisted mode only")
        if key == "parameter" and value != BUNDLE_PARAMETER:
            raise ValueError("bundled heads: the calcium is regulated")

    def _effective_regulation(self, head: int, key: str, value: Any) -> tuple[str, str]:
        """The (mode, parameter) the head would regulate after this change.

        Mirrors the auto-parameter of ``async_set``: entering assisted mode
        on a Red Sea supplement adopts the parameter that supplement raises.
        """
        settings = self.store.heads[head].settings
        mode = value if key == "mode" else settings.mode
        parameter = value if key == "parameter" else settings.parameter
        if mode == "assisted" and key == "mode" and settings.potency <= 0:
            known = self.supplement_potency(head)
            if known is not None:
                parameter = known[0]
        return mode, parameter

    def _check_single_regulator(self, head: int, key: str, value: Any) -> None:
        """Only one head may regulate a given chemistry in assisted mode.

        @raise ValueError: another head already regulates that chemistry
        """
        mode, parameter = self._effective_regulation(head, key, value)
        if mode != "assisted":
            return
        for other, state in self.store.heads.items():
            if other == head or state.settings.mode != "assisted":
                continue
            if state.settings.parameter == parameter:
                raise ValueError(f"{parameter} is already regulated by head {other}")

    def _bundle_allows(self, head: int) -> bool:
        """Whether a head's regulation runs while the heads are bundled."""
        settings = self.store.heads[head].settings
        return (
            head == BUNDLE_HEAD
            and settings.mode == "assisted"
            and settings.parameter == BUNDLE_PARAMETER
        )

    # ---- measurements ----------------------------------------------------

    async def async_record(
        self,
        head: int,
        value: float | None = None,
        parameter: str | None = None,
        at: datetime | None = None,
        test: str | None = None,
        amount: float | None = None,
    ) -> dict[str, Any]:
        """Record a test result for a head and react to it.

        The result is ``value``, or worked out from the ``amount`` of reagent
        used with a catalog water test (``test``, the one selected on the head
        by default); otherwise the one prepared on the head is recorded.

        - assisted mode: the consumption is estimated again and a new dose
          proposed;
        - brine mode, salinity: a refractometer check of the probe.
        """
        state = self.store.heads[head]
        settings = state.settings
        source = "manual"
        if value is not None and amount is not None:
            raise ValueError("give either a value or an amount of reagent")
        if amount is not None:
            test = test or settings.test_kit
            if test == MANUAL:
                raise ValueError("an amount of reagent needs a water test")
            if test not in WATER_TESTS:
                raise ValueError(f"unknown water test {test!r}")
            parameter = parameter or WATER_TESTS[test].parameter
            if WATER_TESTS[test].parameter != parameter:
                raise ValueError(f"water test {test!r} does not test {parameter}")
            if parameter not in PARAMETERS:
                raise ValueError(f"unknown parameter {parameter!r}")
            low, high = SETTING_BOUNDS["measurement"]
            value = min(
                max(
                    round(
                        test_value(test, float(amount)) or 0.0,
                        decimals(PARAMETERS[parameter].step),
                    ),
                    low,
                ),
                high,
            )
            source = test
            settings.last_tests[parameter] = test
        elif value is None:
            value = settings.measurement
            # Read on the syringe of a kit, typed in otherwise
            source = settings.test_kit
        parameter = parameter or settings.parameter
        if parameter not in PARAMETERS:
            raise ValueError(f"unknown parameter {parameter!r}")
        at = at or self.now()
        await self.async_sync_daily_log()

        if parameter == "salinity" and settings.mode == "brine":
            result = self._check_refractometer(head, float(value), at)
        else:
            result = self._record_test(head, float(value), parameter, at, source)
        state.prune(self.now())
        self.store.prune_series(self.now())
        self.refresh_status(head)
        await self.store.async_save()
        if result.get("checked") and result.get("within"):
            await self._async_reset_probe_check()
        return result

    def _record_test(
        self,
        head: int,
        value: float,
        parameter: str,
        at: datetime,
        source: str = "manual",
    ) -> dict[str, Any]:
        state = self.store.heads[head]
        settings = state.settings
        measurement = Measurement(
            at=at, parameter=parameter, value=value, source=source
        )
        result: dict[str, Any] = {"recorded": True, "suspect": False}
        serie = self.store.series(parameter)
        same = list(serie)
        volume, _ = self.volume(head)
        regulated = settings.mode == "assisted" and parameter == settings.parameter
        previous = max(same, key=lambda m: m.at) if same else None
        # A back-dated result is not checked against a later one
        if (
            regulated
            and previous is not None
            and previous.at < at
            and volume
            and settings.potency > 0
        ):
            effect = effect_per_ml(settings.potency, volume)
            dosed = self._dosed_fn(head)
            if previous.suspect and abs(previous.value - value) <= settings.tolerance:
                # Confirmed by a second test: the jump is real
                previous.suspect = False
            else:
                consumption = estimate_consumption(same, dosed, effect)
                measurement.suspect = is_suspect(
                    previous,
                    value,
                    at,
                    consumption,
                    dosed(previous.at, at),
                    effect,
                    settings.tolerance,
                )
        result["suspect"] = measurement.suspect
        serie.append(measurement)
        serie.sort(key=lambda m: m.at)
        if regulated:
            self._propose(head)
        return result

    def _dosed_fn(self, head: int) -> Callable[[datetime, datetime], float]:
        state = self.store.heads[head]
        fallback = self.current_dose(head)
        now = self.now()

        def dosed(start: datetime, end: datetime) -> float:
            return dosed_between(start, end, state.daily, fallback, now)

        return dosed

    def _propose(self, head: int) -> None:
        """Propose a new daily dose from the last valid measurement."""
        state = self.store.heads[head]
        settings = state.settings
        volume, _ = self.volume(head)
        if not volume or settings.potency <= 0 or settings.mode not in self.modes(head):
            state.proposal = None
            return
        tested = self.store.series(settings.parameter)
        same = [m for m in tested if not m.suspect]
        # The last test is in doubt: wait for the retest
        if not same or tested[-1].suspect:
            state.proposal = None
            return
        effect = effect_per_ml(settings.potency, volume)
        consumption = estimate_consumption(same, self._dosed_fn(head), effect)
        proposal = compute_proposal(
            settings,
            same[-1].value,
            self.current_dose(head),
            consumption,
            effect,
            self.now(),
            usual_interval(same),
        )
        state.proposal = (
            proposal if proposal_worth_it(proposal) else confirmation(proposal)
        )
        state.details = {"last_proposal": proposal.as_dict()}

    async def async_apply(self, head: int) -> float | None:
        """Send the pending proposal to the doser."""
        state = self.store.heads[head]
        proposal = state.proposal
        if proposal is None:
            return None
        # A confirmation keeps the dose: nothing to send to the doser
        if not proposal.confirmed:
            await self.async_apply_dose(head, proposal.dose)
        state.history.append(
            {
                "at": self.now().isoformat(),
                "from": proposal.current,
                "to": proposal.dose,
                "action": "confirmed" if proposal.confirmed else "applied",
            }
        )
        state.proposal = None
        self.refresh_status(head)
        await self.store.async_save()
        return proposal.dose

    # ---- dose advice for reeftank ---------------------------------------

    def _supplement_name(self, head: int) -> str | None:
        """What the head doses, as the doser names it."""
        name = self.device.get_data(
            f"$.sources[?(@.name=='/head/{head}/settings')].data.supplement.name",
            True,
        )
        return name if isinstance(name, str) and name else None

    def _repropose_if_moved(self, head: int) -> bool:
        """Work the pending proposal of a head out again when the dose set
        on the doser is no longer the one it started from; whether it was."""
        if not dose_moved(self.store.heads[head].proposal, self.current_dose(head)):
            return False
        self._propose(head)
        self.refresh_status(head)
        return True

    async def async_advise(
        self, aquarium_id: str, parameter: str
    ) -> list[dict[str, Any]]:
        """What the heads regulated on a chemistry make of its last test in
        a reeftank aquarium: the dose proposed, confirmed, or a test to do
        again (reeftank's dose advisors; ids are ``<head>:<token>``).

        Nothing when the doser is not in that aquarium. Reeftank asks right
        after recording a test: it is taken in here if the change of the
        sensor has not brought it yet, the answer does not depend on which
        comes first.
        """
        heads = self._regulated_heads(parameter)
        if not heads:
            return []
        own = self.reeftank_chemistry(parameter)
        if own is None or own.attributes.get("aquarium") != aquarium_id:
            return []
        changed = self._sync_reeftank(parameter, own)
        for head in heads:
            # A dose changed on the doser since the proposal: it is worked
            # out again, from the dose the head has now
            changed = self._repropose_if_moved(head) or changed
        if changed:
            await self.store.async_save()
        advices: list[dict[str, Any]] = []
        for head in heads:
            state = self.store.heads[head]
            advice = dose_advice(
                str(head),
                state.status,
                state.proposal,
                self.current_dose(head),
                str(self.device.title),
                head,
                self._supplement_name(head),
            )
            if advice is not None:
                advices.append(advice)
        return advices

    async def async_apply_advice(self, advice_id: str) -> dict[str, Any]:
        """Send the dose an advice proposed to the doser, if it is still the
        pending proposal of its head (``stale`` otherwise: nothing sent)."""
        ident, token = split_advice_id(advice_id)
        head = int(ident) if ident.isdigit() else 0
        state = self.store.heads.get(head)
        if state is None:
            return {"applied": False, "status": "unknown"}
        proposal = state.proposal
        refused = apply_verdict(state.status, proposal, token, self.current_dose(head))
        if refused is not None or proposal is None:
            # Not the dose the user was shown: nothing is sent
            if self._repropose_if_moved(head):
                await self.store.async_save()
            return {"applied": False, "status": refused or "stale"}
        dose = await self.async_apply(head)
        if proposal.confirmed:
            # Nothing to send: the current dose was the right one
            return {"applied": False, "status": "confirmed", "dose": dose}
        return {"applied": True, "status": "applied", "dose": dose}

    # ---- measurement history --------------------------------------------

    def _find_measurement(
        self, head: int, at: datetime, parameter: str | None
    ) -> Measurement:
        """The measurement of a head taken at ``at`` (to the second).

        @raise ValueError: no such measurement
        """
        parameter = parameter or self.store.heads[head].settings.parameter
        stamp = at.replace(microsecond=0)
        for measurement in self.store.series(parameter):
            if measurement.at.replace(microsecond=0) == stamp:
                return measurement
        raise ValueError(f"no {parameter} measurement at {at.isoformat()}")

    async def async_update_measurement(
        self,
        head: int,
        at: datetime,
        value: float | None = None,
        new_at: datetime | None = None,
        parameter: str | None = None,
    ) -> dict[str, Any]:
        """Correct a measurement of the history (its value, its date).

        A corrected value is the user's: it is no longer suspect. The
        consumption and the proposal follow.

        @raise ValueError: no such measurement
        """
        measurement = self._find_measurement(head, at, parameter)
        old_at = measurement.at
        if value is not None:
            measurement.value = float(value)
            measurement.suspect = False
        if new_at is not None:
            measurement.at = new_at
        self.store.series(measurement.parameter).sort(key=lambda m: m.at)
        # Changed here first: the sync the forwarded change triggers finds
        # both sides alike
        changes: dict[str, Any] = {}
        if value is not None:
            changes["value"] = float(value)
        if new_at is not None:
            changes["new_at"] = new_at
        if changes:
            await self._async_forward_to_reeftank(
                measurement, old_at, "water_test_update", changes
            )
        return await self._async_history_changed(head, measurement.parameter)

    async def async_delete_measurement(
        self, head: int, at: datetime, parameter: str | None = None
    ) -> dict[str, Any]:
        """Remove a measurement from the history (a test done wrong).

        @raise ValueError: no such measurement
        """
        measurement = self._find_measurement(head, at, parameter)
        self.store.series(measurement.parameter).remove(measurement)
        await self._async_forward_to_reeftank(
            measurement, measurement.at, "water_test_delete", {}
        )
        return await self._async_history_changed(head, measurement.parameter)

    async def _async_forward_to_reeftank(
        self,
        measurement: Measurement,
        at: datetime,
        service: str,
        data: dict[str, Any],
    ) -> None:
        """A result that came from reeftank is changed there too, or the next
        sync would bring it back as it was (``at``: its date there)."""
        if measurement.source != REEFTANK_DOMAIN:
            return
        if not self.hass.services.has_service(REEFTANK_DOMAIN, service):
            return
        own = self.reeftank_chemistry(measurement.parameter)
        aquarium = own.attributes.get("aquarium") if own is not None else None
        if own is None or not aquarium:
            return
        if "value" in data:
            # Back in the unit reeftank counts the parameter in
            factor = reeftank_factor(own.attributes, _own_unit(measurement.parameter))
            data = {**data, "value": round(data["value"] / factor, 9)}
        await self.hass.services.async_call(
            REEFTANK_DOMAIN,
            service,
            {
                "aquarium": aquarium,
                "parameter": measurement.parameter,
                "at": at,
                **data,
            },
            blocking=True,
        )

    async def _async_history_changed(self, head: int, parameter: str) -> dict[str, Any]:
        state = self.store.heads[head]
        settings = state.settings
        if settings.mode == "assisted" and parameter == settings.parameter:
            self._propose(head)
        self.refresh_status(head)
        await self.store.async_save()
        return {"ok": True, "measurements": len(self.store.series(parameter))}

    async def async_dismiss(self, head: int) -> None:
        """Forget the pending proposal."""
        state = self.store.heads[head]
        if state.proposal is not None:
            state.history.append(
                {
                    "at": self.now().isoformat(),
                    "from": state.proposal.current,
                    "to": state.proposal.dose,
                    "action": "dismissed",
                }
            )
        state.proposal = None
        self.refresh_status(head)
        await self.store.async_save()

    # ---- brine: refractometer check -------------------------------------

    def _check_refractometer(
        self, head: int, value: float, at: datetime
    ) -> dict[str, Any]:
        state = self.store.heads[head]
        settings = state.settings
        probe = self.read_salinity(head)
        measurement = Measurement(
            at=at,
            parameter="salinity",
            value=value,
            source="refractometer",
            probe_value=None if probe is None else round(probe, 2),
        )
        serie = self.store.series("salinity")
        serie.append(measurement)
        serie.sort(key=lambda m: m.at)
        if probe is None:
            return {"recorded": True, "checked": False}
        gap = probe - value
        within = abs(gap) <= settings.salinity_check_tolerance
        if within:
            state.last_check = at
            state.recal_since = None
        else:
            state.recal_since = at
        return {
            "recorded": True,
            "checked": True,
            "within": within,
            "probe": round(probe, 2),
            "gap": round(gap, 2),
        }

    def _probe_of_source(self, head: int) -> tuple[Any, int] | None:
        """RSCONTROL coordinator and probe sub_id behind the source sensor."""
        from .coordinator import ReefControlCoordinator
        from .maintenance import probe_sub_id

        source = self.store.heads[head].settings.salinity_source
        entry = er.async_get(self.hass).async_get(source) if source else None
        if entry is None or entry.platform != DOMAIN or not entry.unique_id:
            return None
        for coordinator in self.hass.data.get(DOMAIN, {}).values():
            if not isinstance(coordinator, ReefControlCoordinator):
                continue
            prefix = f"{coordinator.serial}_probe_ec_"
            if not entry.unique_id.startswith(prefix):
                continue
            probes = coordinator.get_data(
                "$.sources[?(@.name=='/dashboard')].data.probes", True
            )
            for item in _as_list(probes):
                probe = _as_dict(item) or {}
                uid = probe.get("uid")
                if not isinstance(uid, str) or probe.get("type") != "ec":
                    continue
                key = "".join(c for c in uid.lower() if c.isalnum())
                if entry.unique_id.startswith(f"{prefix}{key}_"):
                    try:
                        return coordinator, probe_sub_id(uid)
                    except ValueError:
                        return None
        return None

    async def _async_reset_probe_check(self) -> None:
        """Mark the refractometer check of the source probe done."""
        from .maintenance import REFRACTOMETER_TASK

        for head, state in self.store.heads.items():
            if state.settings.mode != "brine" or state.last_check is None:
                continue
            found = self._probe_of_source(head)
            store = getattr(found[0], "maintenance", None) if found else None
            if found is None or store is None:
                continue
            await store.async_record_reset(
                found[0].serial, found[1], REFRACTOMETER_TASK, state.last_check
            )

    def _probe_calibrated_since(self, head: int, since: datetime) -> bool:
        """Whether the source probe was calibrated after ``since``."""
        from .maintenance import CALIBRATION_TASKS

        found = self._probe_of_source(head)
        store = getattr(found[0], "maintenance", None) if found else None
        if found is None or store is None:
            return False
        last = store.get_last_reset(found[0].serial, found[1], CALIBRATION_TASKS["ec"])
        return last is not None and last > since

    # ---- brine: sampling and dosing -------------------------------------

    def read_salinity(self, head: int) -> float | None:
        """Current salinity (ppt) of the head's source sensor."""
        source = self.store.heads[head].settings.salinity_source
        state = self.hass.states.get(source) if source else None
        if state is None:
            return None
        ppt = to_ppt(state.state, state.attributes.get("unit_of_measurement"))
        if ppt is None or not SALINITY_RANGE[0] <= ppt <= SALINITY_RANGE[1]:
            return None
        return ppt

    def average(self, head: int) -> float | None:
        samples = self.store.heads[head].samples
        if len(samples) < MIN_SAMPLES:
            return None
        return statistics.fmean(ppt for _, ppt in samples)

    def _sample(self, head: int, now: datetime) -> None:
        state = self.store.heads[head]
        ppt = self.read_salinity(head)
        horizon = (now - AVERAGE_WINDOW).timestamp()
        state.samples = [s for s in state.samples if s[0] >= horizon]
        if ppt is None:
            return
        current = self.average(head)
        if current is not None and abs(ppt - current) > MAX_JUMP_PPT:
            _LOGGER.debug("Head %s: salinity glitch %.2f ignored", head, ppt)
            return
        state.samples.append((now.timestamp(), ppt))
        state.last_good_sample = now
        day = now.date().isoformat()
        total, count = state.day_sums.get(day, (0.0, 0))
        state.day_sums[day] = (total + ppt, count + 1)

    def loss(self, head: int) -> float | None:
        state = self.store.heads[head]
        volume, _ = self.volume(head)
        if not volume:
            return None
        today = self.now().date().isoformat()
        avgs = {
            day: total / count
            for day, (total, count) in state.day_sums.items()
            if count and day != today
        }
        return estimate_loss(
            avgs, state.daily, volume, state.settings.brine_concentration
        )

    def prudent(self, head: int) -> bool:
        last = self.store.heads[head].last_check
        return last is None or self.now() - last > timedelta(days=PRUDENT_AFTER_DAYS)

    async def _async_tick(self, _now: Any = None) -> None:
        """Every few minutes: sample, roll the day over, dose when due."""
        now = self.now()
        if self._last_day is not None and now.date() != self._last_day:
            await self.async_sync_daily_log()
        self._last_day = now.date()
        changed = False
        for head, state in self.store.heads.items():
            if state.settings.mode == "assisted":
                # The cloud volume may only be known once set up
                self.refresh_status(head)
                continue
            if not self._brine_runs(head):
                self.refresh_status(head)
                continue
            self._sample(head, now)
            changed = True
            self.refresh_status(head)
            # Unable to catch up: keep dosing at the cap all the same
            if state.status in ("regulating", "cannot_compensate") and (
                state.next_slot is None or now >= state.next_slot
            ):
                await self._async_dose_slot(head, now)
        if changed:
            self.store.async_delay_save()

    def _brine_runs(self, head: int) -> bool:
        """Whether the brine regulation of a head runs."""
        return (
            self.store.heads[head].settings.mode == "brine"
            and not self.bundled()
            and self.is_brine_head(head)
        )

    async def _async_dose_slot(self, head: int, now: datetime) -> None:
        state = self.store.heads[head]
        settings = state.settings
        plan = state.details.get("plan_ml_day", 0.0)
        # Doses of the head's own schedule are already on their way
        remaining = max(plan - self.scheduled_dose(head), 0.0)
        dose, carry = slot_dose(remaining, settings.brine_doses_per_day, state.carry)
        state.next_slot = now + timedelta(hours=24.0 / settings.brine_doses_per_day)
        if dose <= 0:
            state.carry = carry
            return
        ok = await self.device.manual_dose(head, dose)
        if ok:
            state.carry = carry
            state.details["last_dose"] = {"at": now.isoformat(), "ml": dose}
            _LOGGER.debug("Head %s: brine dose %.1f mL", head, dose)
        else:
            # Not dosed: keep it for the next slot
            state.carry = carry + dose
            _LOGGER.warning("%s head %s: brine dose refused", self.device.title, head)

    # ---- status ----------------------------------------------------------

    def refresh_status(self, head: int) -> None:
        """Compute the status, the alarm and the details of a head."""
        state = self.store.heads[head]
        previous_alarm = state.alarm
        if state.settings.mode == "off":
            status, alarm, details = "off", None, {}
        elif self.bundled() and not self._bundle_allows(head):
            status, alarm, details = "bundle", None, {}
        elif state.settings.mode not in self.modes(head):
            # The supplement changed under the regulation (brine removed,
            # or put on a head regulated on a test)
            status, alarm, details = "not_configured", None, {"missing": ["supplement"]}
        elif state.settings.mode == "assisted":
            status, alarm, details = self._assisted_status(head)
        else:
            status, alarm, details = self._brine_status(head)
        state.status = status
        state.alarm = alarm
        state.details = {
            **details,
            **{k: v for k, v in state.details.items() if k == "last_dose"},
        }
        if alarm is not None and alarm != previous_alarm:
            self.hass.bus.async_fire(
                EVENT_ALARM,
                {
                    "device": self.device.title,
                    "serial": self.device.serial,
                    "head": head,
                    "alarm": alarm,
                },
            )

    def _missing(self, head: int) -> list[str]:
        settings = self.store.heads[head].settings
        missing: list[str] = []
        if self.volume(head)[0] is None:
            missing.append("tank_volume")
        if settings.mode == "assisted" and settings.potency <= 0:
            missing.append("potency")
        if settings.mode == "brine" and not settings.salinity_source:
            missing.append("salinity_source")
        return missing

    def _assisted_status(self, head: int) -> tuple[str, str | None, dict[str, Any]]:
        state = self.store.heads[head]
        missing = self._missing(head)
        if missing:
            return "not_configured", None, {"missing": missing}
        same = self.store.series(state.settings.parameter)
        details = {k: v for k, v in state.details.items() if k == "last_proposal"}
        if not same:
            return "waiting_data", None, details
        if same[-1].suspect:
            return "retest_suggested", None, details
        if state.proposal is not None:
            if state.proposal.confirmed:
                return "dose_confirmed", None, details
            return "proposal", None, details
        return "in_range", None, details

    def _brine_status(self, head: int) -> tuple[str, str | None, dict[str, Any]]:
        state = self.store.heads[head]
        settings = state.settings
        now = self.now()
        missing = self._missing(head)
        if missing:
            return "not_configured", None, {"missing": missing}
        prudent = self.prudent(head)
        details: dict[str, Any] = {"prudent": prudent}
        if state.recal_since is not None:
            if self._probe_calibrated_since(head, state.recal_since):
                state.recal_since = None
            else:
                return "recalibration_required", "recalibration_required", details
        alive = (
            state.last_good_sample is not None
            and now - state.last_good_sample <= SOURCE_TIMEOUT
        )
        # Lost after working, or never readable
        if not alive and (state.samples or self.read_salinity(head) is None):
            since = self._deviation(state, "source_unavailable", now)
            alarm = "source_unavailable" if now - since >= SOURCE_ALARM_AFTER else None
            return "source_unavailable", alarm, details
        average = self.average(head)
        if average is None:
            details.update(
                {"samples": len(state.samples), "samples_needed": MIN_SAMPLES}
            )
            return "waiting_data", None, details
        volume, _ = self.volume(head)
        assert volume is not None  # checked by _missing
        loss = self.loss(head)
        plan = brine_plan(settings, average, loss, volume, prudent)
        details.update(
            {
                "average": round(average, 2),
                "loss_ppt_day": None if loss is None else round(loss, 3),
                "need_ppt_day": round(plan.need_ppt, 3),
                "plan_ml_day": round(plan.ml_per_day, 1),
                "capped": plan.capped,
            }
        )
        error = settings.target - average
        if error < -settings.tolerance:
            since = self._deviation(state, "too_salty", now)
            alarm = "too_salty" if now - since >= TOO_SALTY_ALARM_AFTER else None
            return "too_salty", alarm, details
        if error > settings.tolerance:
            since = self._deviation(state, "too_low", now)
            if now - since >= CANNOT_COMPENSATE_AFTER:
                return "cannot_compensate", "cannot_compensate", details
            return "regulating", None, details
        state.deviation = None
        state.deviation_since = None
        return "regulating", None, details

    @staticmethod
    def _deviation(state: HeadState, kind: str, now: datetime) -> datetime:
        """Since when the deviation ``kind`` lasts (starts it if new)."""
        if state.deviation != kind or state.deviation_since is None:
            state.deviation = kind
            state.deviation_since = now
        return state.deviation_since


# =============================================================================
# Dose advisor (reeftank asks what dose a test leads to)
# =============================================================================


def _regulators(hass: HomeAssistant) -> dict[str, DoseRegulator]:
    """The regulators of the dosers set up, by config entry id."""
    found: dict[str, DoseRegulator] = {}
    for entry_id, coordinator in (hass.data.get(DOMAIN) or {}).items():
        regulator = getattr(coordinator, "regulation", None)
        if isinstance(regulator, DoseRegulator):
            found[str(entry_id)] = regulator
    return found


@callback
def async_register_advisor(hass: HomeAssistant) -> None:
    """Offer the dose advice of the ReefDose heads to reeftank.

    Reeftank (optional, nothing imported from it) asks the advisors
    registered in ``hass.data[DOSE_ADVISORS]`` what to make of a test it
    records, and sends back the advice the user accepted. Ids are
    ``<entry id>:<head>:<token>``.
    """

    async def advise(aquarium_id: str, parameter: str) -> list[dict[str, Any]]:
        advices: list[dict[str, Any]] = []
        for entry_id, regulator in _regulators(hass).items():
            for advice in await regulator.async_advise(aquarium_id, parameter):
                advices.append({**advice, "id": f"{entry_id}:{advice['id']}"})
        return advices

    async def apply(advice_id: str) -> dict[str, Any]:
        entry_id, _sep, own = advice_id.partition(":")
        regulator = _regulators(hass).get(entry_id)
        if regulator is None:
            return {"applied": False, "status": "unknown"}
        return await regulator.async_apply_advice(own)

    hass.data.setdefault(DOSE_ADVISORS, {})[DOMAIN] = {
        "advise": advise,
        "apply": apply,
    }


@callback
def async_unregister_advisor(hass: HomeAssistant) -> None:
    """Withdraw the advisor once no doser is left."""
    advisors = hass.data.get(DOSE_ADVISORS)
    if isinstance(advisors, dict) and not _regulators(hass):
        cast(dict[str, Any], advisors).pop(DOMAIN, None)
