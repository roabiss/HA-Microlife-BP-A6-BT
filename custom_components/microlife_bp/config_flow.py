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
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
)
from homeassistant.util import slugify

from .const import (
    CONF_ADMIN_ONLY_MOVE,
    CONF_PERSONS,
    CONF_PERSON_ENTITIES,
    DOMAIN,
    HISTORY_CHOICES,
    LOCAL_NAME,
    RESERVED_PERSONS,
    SERVICE_UUID,
    UNASSIGNED,
)
from .records import Record, record_key, record_time

DEFAULT_TITLE = "Microlife BP A6 BT"

CONF_MEASUREMENTS = "measurements"
CONF_PERSON = "person"

_PERSONS_SELECTOR = TextSelector(TextSelectorConfig(multiple=True))
_PERSON_ENTITY_SELECTOR = EntitySelector(EntitySelectorConfig(domain="person"))


def clean_persons(raw: list[str] | None) -> list[str]:
    """Strip the names and drop empty, unusable and duplicate ones."""
    return _split_persons(raw)[0]


def rejected_persons(raw: list[str] | None) -> list[str]:
    """Return the names that cannot be used, for the error message.

    A name is refused when it is reserved or when another name before it
    gives the same entity name (for example "Ana" and "ana").
    """
    return _split_persons(raw)[1]


def _split_persons(raw: list[str] | None) -> tuple[list[str], list[str]]:
    persons: list[str] = []
    rejected: list[str] = []
    seen = {slugify(UNASSIGNED): None}
    for raw_name in raw or []:
        name = raw_name.strip()
        if not name or name in persons:
            continue
        slug = slugify(name)
        if not slug or slug in seen or name in RESERVED_PERSONS:
            if name not in rejected:
                rejected.append(name)
            continue
        seen[slug] = name
        persons.append(name)
    return persons, rejected


def clean_person_entities(
    persons: list[str], raw: dict[str, Any] | None
) -> dict[str, str]:
    """Keep the links of configured persons that have an entity chosen."""
    return {name: entity_id for name in persons if (entity_id := (raw or {}).get(name))}


def _has_person_entities(hass: HomeAssistant) -> bool:
    return bool(hass.states.async_entity_ids("person"))


def _link_schema(persons: list[str]) -> vol.Schema:
    """One optional Home Assistant person per configured name."""
    return vol.Schema({vol.Optional(name): _PERSON_ENTITY_SELECTOR for name in persons})


def _is_supported(info: BluetoothServiceInfoBleak) -> bool:
    return info.name == LOCAL_NAME and SERVICE_UUID in info.service_uuids


def _record_id(record: Record) -> str:
    return "|".join(str(part) for part in record_key(record))


def _record_label(record: Record) -> str:
    label = (
        f"{record_time(record):%d.%m.%Y %H:%M} — "
        f"{record['s']}/{record['d']} mmHg, {record['p']} bpm"
    )
    if person := record.get("person"):
        label += f" — {person}"
    return label


class MicrolifeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a monitor."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._address: str | None = None
        self._discovered: dict[str, str] = {}
        self._persons: list[str] = []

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
        errors: dict[str, str] = {}
        placeholders = {"name": DEFAULT_TITLE, "names": ""}
        if user_input is not None:
            if rejected := rejected_persons(user_input.get(CONF_PERSONS)):
                errors[CONF_PERSONS] = "invalid_persons"
                placeholders["names"] = ", ".join(rejected)
            else:
                self._persons = clean_persons(user_input.get(CONF_PERSONS))
                if self._persons and _has_person_entities(self.hass):
                    return await self.async_step_link()
                return self._async_finish({})
        return self.async_show_form(
            step_id="persons",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Optional(CONF_PERSONS): _PERSONS_SELECTOR}),
                user_input or {},
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_link(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Optionally link each name to a Home Assistant person."""
        if user_input is not None:
            return self._async_finish(user_input)
        return self.async_show_form(
            step_id="link", data_schema=_link_schema(self._persons)
        )

    def _async_finish(self, links: dict[str, Any]) -> ConfigFlowResult:
        assert self._address is not None
        return self.async_create_entry(
            title=DEFAULT_TITLE,
            data={CONF_ADDRESS: self._address},
            options={
                CONF_PERSONS: self._persons,
                CONF_PERSON_ENTITIES: clean_person_entities(self._persons, links),
            },
        )


class MicrolifeOptionsFlow(OptionsFlow):
    """Change the people who use the monitor, or who took which measurement."""

    def __init__(self) -> None:
        """Initialize the flow."""
        self._persons: list[str] = []

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose what to change."""
        return self.async_show_menu(
            step_id="init", menu_options=["persons", "history", "access"]
        )

    async def async_step_persons(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the names."""
        errors: dict[str, str] = {}
        placeholders = {"names": ""}
        if user_input is not None:
            if rejected := rejected_persons(user_input.get(CONF_PERSONS)):
                errors[CONF_PERSONS] = "invalid_persons"
                placeholders["names"] = ", ".join(rejected)
            else:
                self._persons = clean_persons(user_input.get(CONF_PERSONS))
                if self._persons and _has_person_entities(self.hass):
                    return await self.async_step_link()
                return self._async_finish({})
        return self.async_show_form(
            step_id="persons",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Optional(CONF_PERSONS): _PERSONS_SELECTOR}),
                user_input
                or {CONF_PERSONS: self.config_entry.options.get(CONF_PERSONS, [])},
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_link(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Optionally link each name to a Home Assistant person."""
        if user_input is not None:
            return self._async_finish(user_input)
        return self.async_show_form(
            step_id="link",
            data_schema=self.add_suggested_values_to_schema(
                _link_schema(self._persons),
                self.config_entry.options.get(CONF_PERSON_ENTITIES, {}),
            ),
        )

    def _async_finish(self, links: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(
            data={
                **self.config_entry.options,
                CONF_PERSONS: self._persons,
                CONF_PERSON_ENTITIES: clean_person_entities(self._persons, links),
            }
        )

    async def async_step_access(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose whether only administrators can move measurements."""
        if user_input is not None:
            return self.async_create_entry(
                data={
                    **self.config_entry.options,
                    CONF_ADMIN_ONLY_MOVE: user_input[CONF_ADMIN_ONLY_MOVE],
                }
            )
        return self.async_show_form(
            step_id="access",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_ADMIN_ONLY_MOVE): BooleanSelector()}),
                {
                    CONF_ADMIN_ONLY_MOVE: self.config_entry.options.get(
                        CONF_ADMIN_ONLY_MOVE, False
                    )
                },
            ),
        )

    async def async_step_history(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Move stored measurements to another person."""
        device = getattr(self.config_entry, "runtime_data", None)
        if device is None:
            return self.async_abort(reason="not_loaded")
        if not device.persons:
            return self.async_abort(reason="no_persons")
        records: list[Record] = device.recent(HISTORY_CHOICES)
        if not records:
            return self.async_abort(reason="no_measurements")

        if user_input is not None:
            chosen = set(user_input[CONF_MEASUREMENTS])
            person = user_input[CONF_PERSON]
            device.async_assign(
                [record for record in records if _record_id(record) in chosen],
                None if person == UNASSIGNED else person,
            )
            # Nothing in the options changed; this only closes the dialog.
            return self.async_create_entry(data=dict(self.config_entry.options))

        return self.async_show_form(
            step_id="history",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_MEASUREMENTS): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                {
                                    "value": _record_id(record),
                                    "label": _record_label(record),
                                }
                                for record in records
                            ],
                            multiple=True,
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Required(CONF_PERSON): SelectSelector(
                        SelectSelectorConfig(
                            options=[UNASSIGNED, *device.persons],
                            translation_key="person",
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                }
            ),
        )
