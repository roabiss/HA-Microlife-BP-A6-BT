"""Person selectors."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import UNASSIGNED
from .device import MicrolifeConfigEntry, MicrolifeDevice
from .entity import MicrolifeEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MicrolifeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the selectors; they only make sense with persons configured."""
    device = entry.runtime_data
    if device.persons:
        async_add_entities(
            [CurrentPersonSelect(device), LastMeasurementPersonSelect(device)]
        )


class _PersonSelect(MicrolifeEntity, SelectEntity):
    def __init__(self, device: MicrolifeDevice, key: str) -> None:
        super().__init__(device, key)
        self._attr_options = [UNASSIGNED, *device.persons]

    @staticmethod
    def _to_person(option: str) -> str | None:
        return None if option == UNASSIGNED else option


class CurrentPersonSelect(_PersonSelect):
    """Who the next readings belong to."""

    def __init__(self, device: MicrolifeDevice) -> None:
        """Initialize the selector."""
        super().__init__(device, "current_person")

    @property
    def current_option(self) -> str:
        """Return the selected person."""
        return self._device.current_person or UNASSIGNED

    async def async_select_option(self, option: str) -> None:
        """Select a person."""
        self._device.async_set_current_person(self._to_person(option))


class LastMeasurementPersonSelect(_PersonSelect):
    """Who the newest reading belongs to; changing it moves the reading."""

    def __init__(self, device: MicrolifeDevice) -> None:
        """Initialize the selector."""
        super().__init__(device, "last_measurement_person")

    @property
    def available(self) -> bool:
        """Only available once there is a reading."""
        return self._device.latest() is not None

    @property
    def current_option(self) -> str | None:
        """Return the person of the newest reading."""
        if (record := self._device.latest()) is None:
            return None
        person = record.get("person")
        return person if person in self._device.persons else UNASSIGNED

    async def async_select_option(self, option: str) -> None:
        """Move the newest reading to a person."""
        await self._device.async_check_can_move(self._context)
        self._device.async_reassign_latest(self._to_person(option))
