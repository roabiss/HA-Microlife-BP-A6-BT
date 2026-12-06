"""Button to read the monitor now."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .device import MicrolifeConfigEntry, MicrolifeDevice
from .entity import MicrolifeEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MicrolifeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the button."""
    async_add_entities([SyncButton(entry.runtime_data)])


class SyncButton(MicrolifeEntity, ButtonEntity):
    """Read the monitor now; it has to be awake (Bluetooth symbol shown)."""

    def __init__(self, device: MicrolifeDevice) -> None:
        """Initialize the button."""
        super().__init__(device, "sync")

    async def async_press(self) -> None:
        """Read the monitor."""
        await self._device.async_sync()
