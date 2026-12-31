"""Actions to read the stored measurements and to move them between persons."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .device import MicrolifeDevice
from .evaluation import classify
from .records import Record, record_time

SERVICE_GET_MEASUREMENTS = "get_measurements"
SERVICE_ASSIGN_MEASUREMENT = "assign_measurement"

ATTR_PERSON = "person"
ATTR_START = "start"
ATTR_END = "end"
ATTR_LIMIT = "limit"
ATTR_MEASURED_AT = "measured_at"

_GET_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Optional(ATTR_PERSON): cv.string,
        vol.Optional(ATTR_START): cv.datetime,
        vol.Optional(ATTR_END): cv.datetime,
        vol.Optional(ATTR_LIMIT, default=100): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=5000)
        ),
    }
)
_ASSIGN_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_MEASURED_AT): cv.datetime,
        vol.Optional(ATTR_PERSON): vol.Any(None, cv.string),
    }
)


def _aware(value: datetime) -> datetime:
    """Read a time without zone as local time."""
    if value.tzinfo is None:
        return value.replace(tzinfo=dt_util.get_default_time_zone())
    return value


def _device(hass: HomeAssistant, call: ServiceCall) -> MicrolifeDevice:
    """Return the monitor a device id belongs to (a person's device works too)."""
    entry_device = dr.async_get(hass).async_get(call.data[ATTR_DEVICE_ID])
    if entry_device is not None and entry_device.config_entry_id is not None:
        entry = hass.config_entries.async_get_entry(entry_device.config_entry_id)
        if (
            entry is not None
            and entry.domain == DOMAIN
            and entry.state is ConfigEntryState.LOADED
        ):
            return entry.runtime_data
    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="device_not_found"
    )


def _person(device: MicrolifeDevice, call: ServiceCall) -> str | None:
    person = call.data.get(ATTR_PERSON) or None
    if person is not None and person not in device.persons:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_person",
            translation_placeholders={
                "person": person,
                "persons": ", ".join(device.persons) or "-",
            },
        )
    return person


def _as_dict(record: Record) -> dict[str, Any]:
    return {
        "measured_at": record_time(record).isoformat(),
        "systolic": record["s"],
        "diastolic": record["d"],
        "pulse": record["p"],
        "person": record.get("person"),
        "evaluation": classify(record["s"], record["d"]),
    }


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""

    @callback
    def get_measurements(call: ServiceCall) -> ServiceResponse:
        device = _device(hass, call)
        person = _person(device, call)
        start = _aware(call.data[ATTR_START]) if ATTR_START in call.data else None
        end = _aware(call.data[ATTR_END]) if ATTR_END in call.data else None
        result: list[dict[str, Any]] = []
        for record in reversed(device.records):
            if person is not None and record.get("person") != person:
                continue
            when = record_time(record)
            if (start is not None and when < start) or (end is not None and when > end):
                continue
            result.append(_as_dict(record))
            if len(result) == call.data[ATTR_LIMIT]:
                break
        return {"measurements": result}

    async def assign_measurement(call: ServiceCall) -> None:
        device = _device(hass, call)
        await device.async_check_can_move(call.context)
        person = _person(device, call)
        measured_at = dt_util.as_local(_aware(call.data[ATTR_MEASURED_AT]))
        records = device.find(measured_at)
        if not records:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="measurement_not_found",
                translation_placeholders={
                    "measured_at": measured_at.strftime("%d.%m.%Y %H:%M")
                },
            )
        device.async_assign(records, person)

    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_MEASUREMENTS,
        get_measurements,
        schema=_GET_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ASSIGN_MEASUREMENT, assign_measurement, schema=_ASSIGN_SCHEMA
    )
