"""Config flow."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
)
from homeassistant.util import slugify

from .const import CONF_PERSONS, DOMAIN, LOCAL_NAME, SERVICE_UUID, UNASSIGNED

DEFAULT_TITLE = "Microlife BP A6 BT"

_PERSONS_SELECTOR = TextSelector(TextSelectorConfig(multiple=True))


def clean_persons(raw: list[str] | None) -> list[str]:
    """Strip the names and drop empty ones and duplicates."""
    persons: list[str] = []
    seen = {slugify(UNASSIGNED)}
    for raw_name in raw or []:
        name = raw_name.strip()
        slug = slugify(name)
        if not name or not slug or slug in seen:
            continue
        seen.add(slug)
        persons.append(name)
    return persons


def _is_supported(info: BluetoothServiceInfoBleak) -> bool:
    return info.name == LOCAL_NAME and SERVICE_UUID in info.service_uuids


class MicrolifeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a monitor."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._address: str | None = None
        self._discovered: dict[str, str] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> MicrolifeOptionsFlow:
        """Return the options flow."""
        return MicrolifeOptionsFlow()

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """A scanner found a monitor."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self._address = discovery_info.address
        self.context["title_placeholders"] = {"name": DEFAULT_TITLE}
        return await self.async_step_persons()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick one of the monitors currently in range."""
        if user_input is not None:
            self._address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(self._address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return await self.async_step_persons()

        configured = self._async_current_ids(include_ignore=False)
        self._discovered = {
            info.address: f"{info.name} ({info.address})"
            for info in async_discovered_service_info(self.hass, connectable=True)
            if info.address not in configured and _is_supported(info)
        }
        if not self._discovered:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                {"value": address, "label": label}
                                for address, label in self._discovered.items()
                            ]
                        )
                    )
                }
            ),
        )

    async def async_step_persons(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm and optionally name the people who use the monitor."""
        if user_input is not None:
            assert self._address is not None
            return self.async_create_entry(
                title=DEFAULT_TITLE,
                data={CONF_ADDRESS: self._address},
                options={CONF_PERSONS: clean_persons(user_input.get(CONF_PERSONS))},
            )
        return self.async_show_form(
            step_id="persons",
            data_schema=vol.Schema({vol.Optional(CONF_PERSONS): _PERSONS_SELECTOR}),
            description_placeholders={"name": DEFAULT_TITLE},
        )


class MicrolifeOptionsFlow(OptionsFlow):
    """Change the people who use the monitor."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the persons."""
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_PERSONS: clean_persons(user_input.get(CONF_PERSONS))}
            )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Optional(CONF_PERSONS): _PERSONS_SELECTOR}),
                {CONF_PERSONS: self.config_entry.options.get(CONF_PERSONS, [])},
            ),
        )
