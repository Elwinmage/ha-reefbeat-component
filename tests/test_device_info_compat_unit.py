"""DeviceInfo compatibility helpers (TypedDict before HA 2026.12, dataclass after)."""

from __future__ import annotations

from typing import Any, cast

from homeassistant.helpers.device_registry import DeviceInfo

from custom_components.redsea.const import DOMAIN
from custom_components.redsea.coordinator import device_info_as_dict, sub_device_info


class _DataclassLikeDeviceInfo:
    """Mimic the HA 2026.12+ DeviceInfo: no mapping access, only as_dict()."""

    def __init__(self, **fields: Any) -> None:
        self._fields = fields

    def as_dict(self) -> dict[str, Any]:
        return dict(self._fields)

    def get(self, key: str, default: Any = None) -> Any:  # pragma: no cover
        raise AssertionError("dict-style access is deprecated")


def test_device_info_as_dict_typeddict() -> None:
    di = DeviceInfo(identifiers={(DOMAIN, "SER")}, name="Doser")
    out = device_info_as_dict(di)
    assert out["name"] == "Doser"
    assert out["identifiers"] == {(DOMAIN, "SER")}


def test_device_info_as_dict_dataclass_uses_as_dict() -> None:
    di = cast(DeviceInfo, _DataclassLikeDeviceInfo(name="Doser", model="RSDOSE4"))
    assert device_info_as_dict(di) == {"name": "Doser", "model": "RSDOSE4"}


def test_sub_device_info_copies_string_fields() -> None:
    base = cast(
        DeviceInfo,
        _DataclassLikeDeviceInfo(
            identifiers={(DOMAIN, "SER")},
            name="Doser",
            manufacturer="Red Sea",
            model="RSDOSE4",
            sw_version="1.2",
            hw_version=3,  # not a string: dropped
        ),
    )
    sub = device_info_as_dict(sub_device_info(base, "SER", "_head_2", "Doser head 2"))
    assert sub["identifiers"] == {(DOMAIN, "SER_head_2")}
    assert sub["name"] == "Doser head 2"
    assert sub["manufacturer"] == "Red Sea"
    assert sub["model"] == "RSDOSE4"
    assert sub["sw_version"] == "1.2"
    assert sub["hw_version"] is None
    assert sub["model_id"] is None


def test_sub_device_info_falls_back_to_default_identifier() -> None:
    sub = device_info_as_dict(
        sub_device_info(DeviceInfo(name="x"), "SER", "_pump_1", "Run pump 1")
    )
    assert sub["identifiers"] == {(DOMAIN, "SER_pump_1")}
