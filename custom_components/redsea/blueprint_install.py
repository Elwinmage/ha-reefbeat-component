"""Automation blueprints shipped with the integration, installed on setup.

The Marketplace installs only ``custom_components/<domain>``, so the
blueprints travel inside it (``blueprints/<name>.<lang>.yaml``) and are copied
at setup to ``blueprints/automation/<domain>/<name>.yaml`` in the
configuration folder, in the language of Home Assistant (English when the
blueprint has no such translation). They then show under Settings ->
Blueprints without an import, and an update of the integration, or a change
of language, updates them.

A file is replaced only while it is still the one last written: one edited
by hand is left alone from then on, and one deleted stays deleted (its
record is kept). A copy imported by URL before (Home Assistant puts it in
``blueprints/automation/<GitHub user>/``, under the file name of the
repository) is kept up to date as well when it names one of our source
repositories, but never created.

Removing the integration leaves the files: an automation made from one keeps
working without it.

This file is shared, identical, by the integrations of the ReefTech
ecosystem; each one passes its own domain and source repositories.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

_LOGGER = logging.getLogger(__name__)

SHIPPED = Path(__file__).parent / "blueprints"
FALLBACK_LANGUAGE = "en"
# Where Home Assistant saves an import by URL from our repositories
GITHUB_USER = "Elwinmage"
IMPORTED_PREFIX = f"{GITHUB_USER}/"
STORE_VERSION = 1


def digest(data: bytes) -> str:
    """Fingerprint of a file's content."""
    return hashlib.sha256(data).hexdigest()


def split_name(file_name: str) -> tuple[str, str]:
    """``name.lang.yaml`` -> (name, lang); ``name.yaml`` -> (name, "")."""
    stem = file_name.removesuffix(".yaml")
    name, _, lang = stem.rpartition(".")
    return (name, lang) if name else (stem, "")


def pick_language(files: Mapping[str, bytes], language: str) -> dict[str, bytes]:
    """One file per blueprint, ``<name>.yaml``, in ``language``.

    ``language`` may carry a region (``pt-BR``): its language part is used.
    A blueprint without that translation comes in English, else in the first
    language it has.
    """
    wanted = language.split("-")[0].split("_")[0].lower()
    by_name: dict[str, dict[str, bytes]] = {}
    for file_name, data in files.items():
        name, lang = split_name(file_name)
        by_name.setdefault(name, {})[lang] = data
    picked: dict[str, bytes] = {}
    for name, langs in sorted(by_name.items()):
        for lang in (wanted, FALLBACK_LANGUAGE, *sorted(langs)):
            if lang in langs:
                picked[f"{name}.yaml"] = langs[lang]
                break
    return picked


@dataclass(frozen=True)
class Plan:
    """What to write, and what to remember having written."""

    write: tuple[str, ...]
    # An existing file is among them: automations made from it run the old
    # version until they are reloaded.
    replaces: bool
    record: dict[str, str]


def plan(
    shipped: Mapping[str, bytes],
    present: Mapping[str, bytes | None],
    record: Mapping[str, str],
) -> Plan:
    """Which shipped files to write, given what is on disk and was written."""
    write: list[str] = []
    replaces = False
    kept: dict[str, str] = {}
    for name, data in sorted(shipped.items()):
        new = digest(data)
        current = present.get(name)
        if current is None:
            if name in record:
                # Written once and gone: deleted by the user, it stays so
                kept[name] = record[name]
            else:
                write.append(name)
                kept[name] = new
            continue
        found = digest(current)
        if found == new:
            kept[name] = new
        elif name in record and found != record[name]:
            # Changed since written: the user's own version from now on
            kept[name] = record[name]
        else:
            write.append(name)
            replaces = True
            kept[name] = new
    return Plan(write=tuple(write), replaces=replaces, record=kept)


def _read(folder: Path, names: Iterable[str]) -> dict[str, bytes | None]:
    return {
        name: (folder / name).read_bytes() if (folder / name).is_file() else None
        for name in names
    }


def _write(folder: Path, files: Mapping[str, bytes], names: tuple[str, ...]) -> None:
    if not names:
        return
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_bytes(files[name])
    _LOGGER.info("Installed or updated blueprints in %s: %s", folder, ", ".join(names))


def sync(
    config_dir: str,
    domain: str,
    language: str,
    record: Mapping[str, str],
    sources: Iterable[str],
    shipped_dir: Path = SHIPPED,
) -> Plan:
    """Bring the blueprint folders in line with the shipped files (blocking).

    @param sources: repositories whose imported copies are kept up to date
    """
    files = (
        {path.name: path.read_bytes() for path in sorted(shipped_dir.glob("*.yaml"))}
        if shipped_dir.is_dir()
        else {}
    )
    if not files:
        return Plan(write=(), replaces=False, record=dict(record))
    automation = Path(config_dir) / "blueprints" / "automation"

    # Our own folder, in the language of Home Assistant
    own = pick_language(files, language)
    target = automation / domain
    own_record = {k: v for k, v in record.items() if not k.startswith(IMPORTED_PREFIX)}
    mine = plan(own, _read(target, own), own_record)
    _write(target, own, mine.write)

    # Copies imported by URL, each in its own language: updated, never made
    imported = automation / GITHUB_USER
    markers = [f"github.com/{GITHUB_USER}/{repo}".encode() for repo in sources]
    found = {
        name: data
        for name, data in _read(imported, files).items()
        if data is not None and any(marker in data for marker in markers)
    }
    copies = plan(
        {name: files[name] for name in found},
        found,
        {
            key.removeprefix(IMPORTED_PREFIX): value
            for key, value in record.items()
            if key.startswith(IMPORTED_PREFIX)
        },
    )
    _write(imported, files, copies.write)
    return Plan(
        write=mine.write + tuple(IMPORTED_PREFIX + name for name in copies.write),
        replaces=mine.replaces or copies.replaces,
        record={
            **mine.record,
            **{IMPORTED_PREFIX + name: value for name, value in copies.record.items()},
        },
    )


async def async_install(
    hass: HomeAssistant, domain: str, sources: Iterable[str]
) -> None:
    """Install the shipped blueprints, or update the ones installed.

    A replaced file reaches the automations made from it when they reload:
    reloaded now when the automation integration is already up. A folder
    that cannot be written is logged, never fatal.
    """
    store: Store[dict[str, str]] = Store(hass, STORE_VERSION, f"{domain}_blueprints")
    try:
        record = await store.async_load() or {}
        result = await hass.async_add_executor_job(
            sync,
            hass.config.config_dir,
            domain,
            hass.config.language,
            record,
            tuple(sources),
        )
    except OSError as err:
        _LOGGER.warning("Could not install the %s blueprints: %s", domain, err)
        return
    if result.record != record:
        await store.async_save(result.record)
    if result.replaces and hass.services.has_service("automation", "reload"):
        await hass.services.async_call("automation", "reload", blocking=False)
