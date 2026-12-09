"""Blueprints shipped with the integration (blueprint_install.py).

Shared, identical, by the integrations of the ReefTech ecosystem but for the
import of the integration's own copy below.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant, ServiceCall

from custom_components.redsea import blueprint_install as B

DOMAIN = "redsea"
KEY = f"{DOMAIN}_blueprints"
SOURCE = b"source_url: https://github.com/Elwinmage/ha-reefbeat-component\n"


def _shipped(tmp_path: Path, files: dict[str, bytes]) -> Path:
    folder = tmp_path / "shipped"
    folder.mkdir(exist_ok=True)
    for name, data in files.items():
        (folder / name).write_bytes(data)
    return folder


def _sync(
    tmp_path: Path,
    shipped: Path,
    record: dict[str, str] | None = None,
    language: str = "fr",
) -> B.Plan:
    return B.sync(
        str(tmp_path),
        DOMAIN,
        language,
        record or {},
        ["ha-reefbeat-component"],
        shipped,
    )


def test_every_shipped_blueprint_is_named_by_language() -> None:
    """The files shipped are ``<name>.<lang>.yaml``, English always there."""
    names = [path.name for path in B.SHIPPED.glob("*.yaml")]
    assert names
    by_name: dict[str, set[str]] = {}
    for file_name in names:
        name, lang = B.split_name(file_name)
        assert lang, file_name
        by_name.setdefault(name, set()).add(lang)
    assert all(B.FALLBACK_LANGUAGE in langs for langs in by_name.values())


def test_split_and_pick_language() -> None:
    assert B.split_name("a.fr.yaml") == ("a", "fr")
    assert B.split_name("a.yaml") == ("a", "")
    files = {
        "a.en.yaml": b"A en",
        "a.fr.yaml": b"A fr",
        "b.en.yaml": b"B en",
        "c.de.yaml": b"C de",
    }
    assert B.pick_language(files, "fr") == {
        "a.yaml": b"A fr",
        "b.yaml": b"B en",
        "c.yaml": b"C de",
    }
    # A region is ignored, any case
    assert B.pick_language(files, "FR-ca")["a.yaml"] == b"A fr"
    assert B.pick_language(files, "pt_BR")["a.yaml"] == b"A en"


def test_install_update_edit_delete(tmp_path: Path) -> None:
    shipped = _shipped(tmp_path, {"a.en.yaml": b"v1 en", "a.fr.yaml": b"v1 fr"})
    target = tmp_path / "blueprints" / "automation" / DOMAIN
    # First setup: installed in the language of Home Assistant
    result = _sync(tmp_path, shipped)
    assert result.write == ("a.yaml",) and not result.replaces
    assert (target / "a.yaml").read_bytes() == b"v1 fr"
    record = result.record
    # Nothing new: nothing written
    again = _sync(tmp_path, shipped, record)
    assert again.write == () and again.record == record
    # A new release: replaced, automations to reload
    (shipped / "a.fr.yaml").write_bytes(b"v2 fr")
    result = _sync(tmp_path, shipped, record)
    assert result.write == ("a.yaml",) and result.replaces
    assert (target / "a.yaml").read_bytes() == b"v2 fr"
    # Another language for Home Assistant: follows
    result = _sync(tmp_path, shipped, result.record, language="de")
    assert (target / "a.yaml").read_bytes() == b"v1 en"
    record = result.record
    # Edited by hand: left alone, now and after the next release
    (target / "a.yaml").write_bytes(b"mine")
    (shipped / "a.en.yaml").write_bytes(b"v3 en")
    result = _sync(tmp_path, shipped, record, language="en")
    assert result.write == () and (target / "a.yaml").read_bytes() == b"mine"
    assert result.record == record
    # Deleted: stays deleted
    (target / "a.yaml").unlink()
    result = _sync(tmp_path, shipped, record, language="en")
    assert result.write == () and not (target / "a.yaml").exists()
    # A file already alike, without a record: taken over without a write
    (target / "a.yaml").write_bytes(b"v3 en")
    result = _sync(tmp_path, shipped, {}, language="en")
    assert result.write == () and result.record == {"a.yaml": B.digest(b"v3 en")}


def test_imported_copies_are_updated_never_created(tmp_path: Path) -> None:
    new = b"v2 fr\n" + SOURCE
    shipped = _shipped(tmp_path, {"a.en.yaml": b"v2 en\n" + SOURCE, "a.fr.yaml": new})
    imported = tmp_path / "blueprints" / "automation" / B.GITHUB_USER
    imported.mkdir(parents=True)
    # Ours, imported in French before; another repository's of the same name
    (imported / "a.fr.yaml").write_bytes(b"v1 fr\n" + SOURCE)
    (imported / "a.en.yaml").write_bytes(b"source_url: github.com/Elwinmage/other\n")
    result = _sync(tmp_path, shipped)
    assert (imported / "a.fr.yaml").read_bytes() == new
    assert (imported / "a.en.yaml").read_bytes().endswith(b"other\n")
    assert result.replaces
    assert f"{B.IMPORTED_PREFIX}a.fr.yaml" in result.write
    assert set(result.record) == {"a.yaml", f"{B.IMPORTED_PREFIX}a.fr.yaml"}
    # Edited by hand afterwards: left alone
    (imported / "a.fr.yaml").write_bytes(b"mine\n" + SOURCE)
    again = _sync(tmp_path, shipped, result.record)
    assert again.write == () and again.record == result.record


def test_nothing_shipped(tmp_path: Path) -> None:
    result = _sync(tmp_path, tmp_path / "none", {"x": "1"})
    assert result == B.Plan(write=(), replaces=False, record={"x": "1"})
    empty = _shipped(tmp_path, {})
    assert _sync(tmp_path, empty).write == ()


@pytest.fixture
def config_dir(hass: HomeAssistant, tmp_path: Path) -> Path:
    """Blueprints go to this test's own configuration folder."""
    hass.config.config_dir = str(tmp_path)
    hass.config.language = "en"
    return tmp_path


async def test_async_install_installs_and_reloads(
    hass: HomeAssistant, hass_storage: dict[str, Any], config_dir: Path
) -> None:
    await B.async_install(hass, DOMAIN, ["ha-reefbeat-component"])
    target = config_dir / "blueprints" / "automation" / DOMAIN
    expected = B.pick_language(
        {path.name: path.read_bytes() for path in B.SHIPPED.glob("*.yaml")}, "en"
    )
    assert sorted(path.name for path in target.glob("*.yaml")) == sorted(expected)
    assert set(hass_storage[KEY]["data"]) == set(expected)

    # A file of an older release, recorded: replaced, automations reloaded
    name = min(expected)
    (target / name).write_bytes(b"old")
    hass_storage[KEY]["data"][name] = B.digest(b"old")
    await hass.async_block_till_done()
    reloads: list[ServiceCall] = []
    hass.services.async_register("automation", "reload", reloads.append)
    await B.async_install(hass, DOMAIN, ["ha-reefbeat-component"])
    await hass.async_block_till_done()
    assert (target / name).read_bytes() == expected[name]
    assert len(reloads) == 1


async def test_async_install_survives_a_read_only_folder(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    config_dir: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with patch.object(B, "sync", side_effect=PermissionError("read-only")):
        await B.async_install(hass, DOMAIN, ["ha-reefbeat-component"])
    assert f"Could not install the {DOMAIN} blueprints" in caplog.text
    assert KEY not in hass_storage


def test_shipped_copies_match_the_repository_ones() -> None:
    """The blueprints of the repository (imported by URL) and the ones the
    integration installs are the same files."""
    root = Path(__file__).parents[1] / "blueprints" / "automation"
    for path in root.glob("*.yaml"):
        assert (B.SHIPPED / path.name).read_bytes() == path.read_bytes(), path.name
