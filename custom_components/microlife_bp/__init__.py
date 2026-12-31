"""Microlife BP A6 BT blood pressure monitor over Bluetooth."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration
from homeassistant.util import slugify

from .const import (
    CONF_ADMIN_ONLY_MOVE,
    CONF_PERSONS,
    CONF_PERSON_ENTITIES,
    DOMAIN,
    MANUFACTURER,
    MODEL,
)
from .device import MicrolifeConfigEntry, MicrolifeDevice
from .frontend import async_setup_frontend
from .services import async_setup_services

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SELECT, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions and the dashboard card."""
    async_setup_services(hass)
    integration = await async_get_integration(hass, DOMAIN)
    await async_setup_frontend(hass, str(integration.version))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MicrolifeConfigEntry) -> bool:
    """Set up a monitor."""
    device = MicrolifeDevice(hass, entry)
    await device.async_start()
    entry.runtime_data = device
    entry.async_on_unload(device.async_stop)

    # Register the monitor itself first: the devices of the persons refer to it.
    device.device_id = (
        dr.async_get(hass)
        .async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, device.address)},
            connections={(dr.CONNECTION_BLUETOOTH, device.address)},
            name=device.name,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )
        .id
    )
    _async_remove_stale_person_devices(hass, entry, device)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MicrolifeConfigEntry) -> bool:
    """Unload a monitor."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_flush()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: MicrolifeConfigEntry) -> None:
    """Delete the stored readings when the monitor is removed."""
    await MicrolifeDevice(hass, entry).async_remove_storage()


async def _async_options_updated(
    hass: HomeAssistant, entry: MicrolifeConfigEntry
) -> None:
    """Reload when the persons or their links change.

    Home Assistant also calls this for changes that are not ours, for example
    when it records that a scanner discovered the monitor again; those must
    not interrupt a read in progress.
    """
    device = entry.runtime_data
    if (
        entry.options.get(CONF_PERSONS, []) != device.persons
        or entry.options.get(CONF_PERSON_ENTITIES, {}) != device.person_entities
    ):
        await hass.config_entries.async_reload(entry.entry_id)
        return
    device.async_set_admin_only_move(entry.options.get(CONF_ADMIN_ONLY_MOVE, False))


def _async_remove_stale_person_devices(
    hass: HomeAssistant, entry: MicrolifeConfigEntry, device: MicrolifeDevice
) -> None:
    """Remove the devices of persons that are no longer configured."""
    valid = {(DOMAIN, device.address)} | {
        (DOMAIN, f"{device.address}_{slugify(person)}") for person in device.persons
    }
    registry = dr.async_get(hass)
    for entry_device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if not entry_device.identifiers & valid:
            registry.async_remove_device(entry_device.id)
