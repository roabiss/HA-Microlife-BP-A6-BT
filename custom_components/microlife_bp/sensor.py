"""Sensors."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfPressure
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import METRICS, RECENT_COUNT
from .evaluation import CATEGORIES, classify
from .device import MicrolifeConfigEntry, MicrolifeDevice
from .entity import MicrolifeEntity
from .records import record_time

_FIELD = {"systolic": "s", "diastolic": "d", "pulse": "p"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MicrolifeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    device = entry.runtime_data
    entities: list[SensorEntity] = [
        MemoryCountSensor(device),
        LastSyncSensor(device),
    ]
    for person in (None, *device.persons):
        entities.extend(ValueSensor(device, metric, person) for metric in METRICS)
        entities.append(EvaluationSensor(device, person))
        entities.append(LastMeasurementSensor(device, person))
    async_add_entities(entities)


class ValueSensor(MicrolifeEntity, SensorEntity):
    """Systolic, diastolic or pulse of the newest reading."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(
        self, device: MicrolifeDevice, metric: str, person: str | None
    ) -> None:
        """Initialize the sensor."""
        super().__init__(device, metric, person)
        self._field = _FIELD[metric]
        self._attr_native_unit_of_measurement = (
            "bpm" if metric == "pulse" else UnitOfPressure.MMHG
        )

    @property
    def native_value(self) -> int | None:
        """Return the value of the newest reading."""
        if (record := self._device.latest(self._person)) is None:
            return None
        return record[self._field]


class EvaluationSensor(MicrolifeEntity, SensorEntity):
    """Category of the newest reading."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = CATEGORIES

    def __init__(self, device: MicrolifeDevice, person: str | None) -> None:
        """Initialize the sensor."""
        super().__init__(device, "evaluation", person)

    @property
    def native_value(self) -> str | None:
        """Return the category of the newest reading."""
        if (record := self._device.latest(self._person)) is None:
            return None
        return classify(record["s"], record["d"])


class LastMeasurementSensor(MicrolifeEntity, SensorEntity):
    """When the newest reading was taken, with the most recent readings."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, device: MicrolifeDevice, person: str | None) -> None:
        """Initialize the sensor."""
        super().__init__(device, "last_measurement", person)

    @property
    def native_value(self) -> datetime | None:
        """Return the time of the newest reading."""
        if (record := self._device.latest(self._person)) is None:
            return None
        return record_time(record)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the most recent readings, newest first."""
        attributes: dict[str, Any] = {
            "recent": [
                {
                    "measured_at": record_time(record).isoformat(),
                    "systolic": record["s"],
                    "diastolic": record["d"],
                    "pulse": record["p"],
                    "person": record.get("person"),
                    "evaluation": classify(record["s"], record["d"]),
                }
                for record in self._device.recent(RECENT_COUNT, self._person)
            ]
        }
        if self._person is not None:
            attributes["person_entity_id"] = self._device.person_entities.get(
                self._person
            )
        return attributes


class MemoryCountSensor(MicrolifeEntity, SensorEntity):
    """Number of readings in the monitor's memory."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, device: MicrolifeDevice) -> None:
        """Initialize the sensor."""
        super().__init__(device, "memory_count")

    @property
    def native_value(self) -> int | None:
        """Return the number of stored readings."""
        return self._device.memory_count


class LastSyncSensor(MicrolifeEntity, SensorEntity):
    """When the monitor was last read."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, device: MicrolifeDevice) -> None:
        """Initialize the sensor."""
        super().__init__(device, "last_sync")

    @property
    def native_value(self) -> datetime | None:
        """Return the time of the last successful read."""
        return self._device.last_sync
