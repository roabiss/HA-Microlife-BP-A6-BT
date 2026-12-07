"""Base entity."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.util import slugify

from .const import DOMAIN, MANUFACTURER, MODEL
from .device import MicrolifeDevice


class MicrolifeEntity(Entity):
    """An entity of the monitor itself or of one of its persons."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self, device: MicrolifeDevice, key: str, person: str | None = None
    ) -> None:
        """Initialize the entity."""
        self._device = device
        self._person = person
        self._attr_translation_key = key
        if person is None:
            self._attr_unique_id = f"{device.address}_{key}"
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, device.address)},
                connections={(CONNECTION_BLUETOOTH, device.address)},
                name=device.name,
                manufacturer=MANUFACTURER,
                model=MODEL,
            )
        else:
            slug = slugify(person)
            self._attr_unique_id = f"{device.address}_{slug}_{key}"
            info: dict[str, Any] = {}
            if device.device_id is not None:
                info["via_device_id"] = device.device_id
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, f"{device.address}_{slug}")},
                name=f"{device.name} {person}",
                manufacturer=MANUFACTURER,
                model=MODEL,
                **info,
            )

    async def async_added_to_hass(self) -> None:
        """Update when the device has new data."""
        self.async_on_remove(self._device.async_add_listener(self.async_write_ha_state))
