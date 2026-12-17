"""Identity of a device in the device registry, and the devices left aside.

Issue #166: a ReefDose that answered without giving its hardware id on a setup
was named after the entry title instead, which made a second set of devices
(the doser and its heads). The id is now kept in the config entry, and the
devices left under an earlier identifier are removed.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from conftest import read_device_endpoint
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from pytest_homeassistant_custom_component.common import MockConfigEntry

import custom_components.redsea as integration
from custom_components.redsea.const import (
    CONF_HWID,
    CONFIG_FLOW_HW_MODEL,
    CONFIG_FLOW_IP_ADDRESS,
    DOMAIN,
)
from custom_components.redsea.coordinator import (
    ReefBeatCloudCoordinator,
    ReefBeatCoordinator,
    ReefVirtualLedCoordinator,
)
from custom_components.redsea.reefbeat.api import ReefBeatAPI

_DEVICE_INFO_HWID = "$.sources[?(@.name=='/device-info')].data.hwid"
_ROOT_UUID = "$.sources[?(@.name=='/')].data.uuid"


@pytest.fixture(scope="session")
def dose_hwid(devices_dir: Path) -> str:
    info = cast(
        dict[str, Any], read_device_endpoint(devices_dir, "DOSE4", "/device-info")
    )
    return str(info["hwid"])


def _identifiers(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, str]:
    """Identifier -> device id of the devices of an entry."""
    return {
        ident: device.id
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        for _domain, ident in device.identifiers
    }


def _refuse_device_info(monkeypatch: pytest.MonkeyPatch) -> None:
    """The device answers, but refuses `/device-info` (a 503 or a 4xx)."""
    answer = ReefBeatAPI._http_get

    async def _http_get(
        self: ReefBeatAPI, session: Any, source: Any, timeout_s: Any = None
    ) -> bool | None:
        if source.value.get("name") == "/device-info":
            return None
        return await answer(self, session, source, timeout_s)

    monkeypatch.setattr(ReefBeatAPI, "_http_get", _http_get)


class _FakeAPI:
    """What `model_id` reads of the device."""

    def __init__(self, values: dict[str, Any]) -> None:
        self._values = values

    def get_data(self, name: str, *_args: Any) -> Any:
        return self._values.get(name)


def _coordinator(
    hass: HomeAssistant, values: dict[str, Any], stored: str | None = None
) -> ReefBeatCoordinator:
    data: dict[str, Any] = {
        CONFIG_FLOW_IP_ADDRESS: "192.0.2.10",
        CONFIG_FLOW_HW_MODEL: "RSDOSE4",
    }
    if stored is not None:
        data[CONF_HWID] = stored
    entry = MockConfigEntry(domain=DOMAIN, title="My doser", data=data)
    entry.add_to_hass(hass)
    coordinator = ReefBeatCoordinator(hass, cast(Any, entry))
    coordinator.my_api = cast(Any, _FakeAPI(values))
    return coordinator


# =============================================================================
# Identity
# =============================================================================


async def test_model_id_is_what_the_device_gives(hass: HomeAssistant) -> None:
    coordinator = _coordinator(hass, {_DEVICE_INFO_HWID: "hw-new"}, stored="hw-old")

    assert coordinator.device_hwid == "hw-new"
    assert coordinator.model_id == "hw-new"


@pytest.mark.parametrize("hwid", [None, "null", ""])
async def test_model_id_falls_back_to_the_kept_id(
    hass: HomeAssistant, hwid: str | None
) -> None:
    coordinator = _coordinator(hass, {_DEVICE_INFO_HWID: hwid}, stored="hw-kept")

    assert coordinator.device_hwid is None
    assert coordinator.model_id == "hw-kept"


async def test_model_id_falls_back_to_the_title(hass: HomeAssistant) -> None:
    coordinator = _coordinator(hass, {})

    assert coordinator.device_hwid is None
    assert coordinator.model_id == "My doser"


async def test_hwid_is_kept_in_the_entry(
    hass: HomeAssistant, dose_hwid: str, local_dose_config_entry: MockConfigEntry
) -> None:
    entry = local_dose_config_entry
    entry.add_to_hass(hass)
    assert CONF_HWID not in entry.data

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.data[CONF_HWID] == dose_hwid

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_devices_survive_a_refused_device_info(
    hass: HomeAssistant,
    dose_hwid: str,
    local_dose_config_entry: MockConfigEntry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Issue #166: no second set of devices named after the entry title."""
    entry = local_dose_config_entry
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    before = _identifiers(hass, entry)
    assert set(before) == {dose_hwid} | {f"{dose_hwid}_head_{n}" for n in range(1, 5)}
    ent_reg = er.async_get(hass)
    entities = {
        ent.entity_id: ent.device_id
        for ent in er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    }

    _refuse_device_info(monkeypatch)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert _identifiers(hass, entry) == before
    assert {
        ent.entity_id: ent.device_id
        for ent in er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    } == entities

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


# =============================================================================
# Devices left under an earlier identifier
# =============================================================================


async def test_stale_devices_are_removed_at_setup(
    hass: HomeAssistant, dose_hwid: str, local_dose_config_entry: MockConfigEntry
) -> None:
    """The duplicates of issue #166 go away, with their leftover entities."""
    entry = local_dose_config_entry
    entry.add_to_hass(hass)
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)
    stale = [
        dev_reg.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, f"{entry.title}{suffix}")},
            name=f"{entry.title}{name}",
        )
        for suffix, name in (("", ""), ("_head_1", " head 1"))
    ]
    leftover = ent_reg.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.title}_no_longer_provided",
        config_entry=cast(Any, entry),
        device_id=stale[1].id,
    )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert set(_identifiers(hass, entry)) == {dose_hwid} | {
        f"{dose_hwid}_head_{n}" for n in range(1, 5)
    }
    assert ent_reg.async_get(leftover.entity_id) is None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_heads_made_before_v2_are_removed_at_setup(
    hass: HomeAssistant, dose_hwid: str, local_dose_config_entry: MockConfigEntry
) -> None:
    """Issue #166 as reported: each head in double, impossible to delete.

    Before v2.0.0 a head was `(DOMAIN, <hwid>, "head_<n>")`. Those devices
    stayed, renamed as the current ones are, with the entities that no longer
    exist - here the container volume, a sensor then and a number since.
    """
    entry = local_dose_config_entry
    entry.add_to_hass(hass)
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)
    old_heads = [
        dev_reg.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={cast(Any, (DOMAIN, dose_hwid, f"head_{n}"))},
            name=f"{entry.title}_head_{n}",
        )
        for n in range(1, 5)
    ]
    leftovers = [
        ent_reg.async_get_or_create(
            "sensor",
            DOMAIN,
            f"{entry.title}_save_initial_container_volume_head_{n}",
            config_entry=cast(Any, entry),
            device_id=old_heads[n - 1].id,
        )
        for n in range(1, 5)
    ]

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    devices = dr.async_entries_for_config_entry(dev_reg, entry.entry_id)
    assert {next(iter(device.identifiers)) for device in devices} == {
        (DOMAIN, dose_hwid)
    } | {(DOMAIN, f"{dose_hwid}_head_{n}") for n in range(1, 5)}
    assert all(ent_reg.async_get(ent.entity_id) is None for ent in leftovers)
    # The number that replaced the sensor is on the current head
    number = ent_reg.async_get_entity_id(
        "number", DOMAIN, f"{entry.title}_save_initial_container_volume_head_1"
    )
    assert number is not None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


def _stale_setup(
    hass: HomeAssistant, stored: str | None = "hw-1"
) -> tuple[MockConfigEntry, Any, dr.DeviceEntry, er.RegistryEntry]:
    """An entry whose device is `hw-1`, with a device left under its title."""
    data = {CONF_HWID: stored} if stored else {}
    entry = MockConfigEntry(domain=DOMAIN, title="doser", data=data)
    entry.add_to_hass(hass)
    coordinator = SimpleNamespace(
        device_hwid=None,
        device_info=DeviceInfo(identifiers={(DOMAIN, stored or entry.title)}),
    )
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "old_head_1")}
    )
    entity = er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        "old_head_1_state",
        config_entry=cast(Any, entry),
        device_id=device.id,
    )
    return entry, coordinator, device, entity


def _provide(monkeypatch: pytest.MonkeyPatch, *entity_ids: str) -> None:
    """Entities the integration provides right now."""
    platform = SimpleNamespace(entities=dict.fromkeys(entity_ids))
    monkeypatch.setattr(integration, "async_get_platforms", lambda *_: [platform])


async def test_stale_device_in_use_is_kept(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry, coordinator, device, entity = _stale_setup(hass)
    _provide(monkeypatch, entity.entity_id)

    integration._purge_stale_devices(hass, cast(Any, entry), coordinator)

    assert dr.async_get(hass).async_get(device.id) is not None


async def test_current_devices_are_kept(hass: HomeAssistant) -> None:
    entry, coordinator, stale, _entity = _stale_setup(hass)
    dev_reg = dr.async_get(hass)
    current = [
        dev_reg.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={(DOMAIN, ident)}
        )
        for ident in ("hw-1", "hw-1_head_1")
    ]
    # Not named by the integration: not its to judge
    foreign = dev_reg.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("other", "old_head_1")}
    )

    integration._purge_stale_devices(hass, cast(Any, entry), coordinator)

    assert dev_reg.async_get(stale.id) is None
    for device in (*current, foreign):
        assert dev_reg.async_get(device.id) is not None


async def test_nothing_removed_without_a_hardware_id(hass: HomeAssistant) -> None:
    """Named after its title for want of an id: the others may be the real ones."""
    entry, coordinator, device, _entity = _stale_setup(hass, stored=None)

    integration._purge_stale_devices(hass, cast(Any, entry), coordinator)

    assert dr.async_get(hass).async_get(device.id) is not None


@pytest.mark.parametrize("cls", [ReefBeatCloudCoordinator, ReefVirtualLedCoordinator])
async def test_cloud_account_and_group_are_left_alone(
    hass: HomeAssistant, cls: type[ReefBeatCoordinator]
) -> None:
    """They are named after their entry title, not after a hardware id."""
    entry, _fake, device, _entity = _stale_setup(hass)
    coordinator = cls.__new__(cls)
    before = dict(entry.data)

    integration._remember_hwid(hass, cast(Any, entry), coordinator)
    integration._purge_stale_devices(hass, cast(Any, entry), coordinator)

    assert entry.data == before
    assert dr.async_get(hass).async_get(device.id) is not None


async def test_identifier_in_three_parts_is_stale(hass: HomeAssistant) -> None:
    """The heads and pumps made before v2.0.0, whatever their id."""
    entry, coordinator, _stale, _entity = _stale_setup(hass)
    old_head = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={cast(Any, (DOMAIN, "hw-1", "head_1"))},
    )

    assert integration._is_stale_device(coordinator, old_head)


async def test_device_without_identifiers_is_not_stale(hass: HomeAssistant) -> None:
    _entry, coordinator, device, _entity = _stale_setup(hass)
    unnamed = SimpleNamespace(device_info=DeviceInfo(name="no identifier"))

    assert integration._is_stale_device(coordinator, device)
    assert not integration._is_stale_device(unnamed, device)


# =============================================================================
# Deleting a device from the UI
# =============================================================================


async def test_stale_device_can_be_deleted_with_its_leftovers(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry, _fake, device, entity = _stale_setup(hass)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = _coordinator(
        hass, {_DEVICE_INFO_HWID: "hw-1"}
    )

    assert await integration.async_remove_config_entry_device(
        hass, cast(Any, entry), device
    )

    # An entity still provided keeps the device
    _provide(monkeypatch, entity.entity_id)
    assert not await integration.async_remove_config_entry_device(
        hass, cast(Any, entry), device
    )


async def test_current_device_with_entities_cannot_be_deleted(
    hass: HomeAssistant,
) -> None:
    entry, _fake, _stale, _entity = _stale_setup(hass)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = _coordinator(
        hass, {_DEVICE_INFO_HWID: "hw-1"}
    )
    head = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "hw-1_head_1")}
    )
    er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        "doser_state_head_1",
        config_entry=cast(Any, entry),
        device_id=head.id,
        disabled_by=er.RegistryEntryDisabler.USER,
    )

    assert not await integration.async_remove_config_entry_device(
        hass, cast(Any, entry), head
    )
