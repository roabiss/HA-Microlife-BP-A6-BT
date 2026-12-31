"""Dashboard card: its file and the websocket commands it uses."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.auth.models import User
from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN
from .device import MicrolifeConfigEntry, MicrolifeDevice
from .records import record_time

STATIC_URL = "/microlife_bp_static"
CARD_FILE = "microlife-bp-card.js"
_DATA_READY = f"{DOMAIN}_frontend_ready"


async def async_setup_frontend(hass: HomeAssistant, version: str) -> None:
    """Serve the card, load it in the frontend and register its commands."""
    if hass.data.get(_DATA_READY):
        return
    hass.data[_DATA_READY] = True
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_assign)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), False)]
    )
    frontend.add_extra_js_url(hass, f"{STATIC_URL}/{CARD_FILE}?v={version}")


def _entry(hass: HomeAssistant, entry_id: str | None) -> MicrolifeConfigEntry | None:
    """Return the requested monitor, or the first one when none is requested."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is not ConfigEntryState.LOADED:
            continue
        if entry_id is None or entry.entry_id == entry_id:
            return entry
    return None


def _payload(entry: MicrolifeConfigEntry, user: User) -> dict[str, Any]:
    device: MicrolifeDevice = entry.runtime_data
    return {
        "entry_id": entry.entry_id,
        "can_move": device.can_move(user),
        "name": device.name,
        "persons": device.persons,
        "records": [
            {
                # "k" identifies the reading; "t" is its time with the zone.
                "k": record["t"],
                "t": record_time(record).isoformat(),
                "s": record["s"],
                "d": record["d"],
                "p": record["p"],
                "person": record.get("person"),
            }
            for record in device.records
        ],
    }


@websocket_api.websocket_command(
    {
        vol.Required("type"): "microlife_bp/subscribe",
        vol.Optional("entry_id"): vol.Any(None, cv.string),
    }
)
@callback
def ws_subscribe(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send the stored readings now and again whenever they change."""
    entry = _entry(hass, msg.get("entry_id"))
    if entry is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No monitor")
        return

    device: MicrolifeDevice = entry.runtime_data

    @callback
    def send() -> None:
        if device.stopped:
            # The entry is being reloaded or removed: the card subscribes again.
            payload: dict[str, Any] = {"unloaded": True}
        else:
            payload = _payload(entry, connection.user)
        connection.send_message(websocket_api.event_message(msg["id"], payload))

    connection.subscriptions[msg["id"]] = device.async_add_listener(send)
    connection.send_result(msg["id"])
    send()


@websocket_api.websocket_command(
    {
        vol.Required("type"): "microlife_bp/assign",
        vol.Required("entry_id"): cv.string,
        vol.Required("keys"): vol.All(cv.ensure_list, [cv.string], vol.Length(min=1)),
        vol.Optional("person"): vol.Any(None, cv.string),
    }
)
@callback
def ws_assign(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Move readings to a person (None: nobody)."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No monitor")
        return
    device: MicrolifeDevice = entry.runtime_data
    if not device.can_move(connection.user):
        connection.send_error(
            msg["id"], websocket_api.ERR_UNAUTHORIZED, "Only administrators can move"
        )
        return
    person = msg.get("person") or None
    if person is not None and person not in device.persons:
        connection.send_error(
            msg["id"], websocket_api.ERR_INVALID_FORMAT, "Unknown person"
        )
        return
    keys = set(msg["keys"])
    records = [record for record in device.records if record["t"] in keys]
    connection.send_result(msg["id"], {"moved": device.async_assign(records, person)})
