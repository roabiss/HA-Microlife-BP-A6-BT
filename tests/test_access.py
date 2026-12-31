"""Tests of the option that lets only administrators move measurements."""

from __future__ import annotations

import pytest

from homeassistant.auth.models import User
from homeassistant.components.recorder import Recorder
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import Unauthorized
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.microlife_bp.const import (
    CONF_ADMIN_ONLY_MOVE,
    CONF_PERSONS,
    DOMAIN,
)

from .conftest import build_frame
from .test_init import HISTORY, FakeClient, hear_monitor, patch_connection, setup_entry

LAST = "select.microlife_bp_a6_bt_person_of_last_measurement"


@pytest.fixture(autouse=True)
def _recorder_and_custom_integrations(
    recorder_mock: Recorder, enable_custom_integrations: None
) -> None:
    """Start the recorder first, then allow custom integrations."""


async def test_admin_only_move(
    hass: HomeAssistant,
    enable_bluetooth: None,
    hass_ws_client: WebSocketGenerator,
    hass_read_only_access_token: str,
    hass_read_only_user: User,
    hass_admin_user: User,
) -> None:
    """With the option on, only administrators can move measurements."""
    entry = await setup_entry(hass, ["Ana", "Ion"])
    with patch_connection(FakeClient(build_frame(HISTORY))):
        hear_monitor(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    device = entry.runtime_data
    assert hass.states.get(LAST) is not None

    user_ws = await hass_ws_client(hass, hass_read_only_access_token)
    await user_ws.send_json_auto_id({"type": "microlife_bp/subscribe"})
    assert (await user_ws.receive_json())["success"]
    assert (await user_ws.receive_json())["event"]["can_move"] is True

    # the administrator turns the option on; nothing is reloaded
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "access"}
    )
    assert result["step_id"] == "access"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_ADMIN_ONLY_MOVE: True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data is device
    assert entry.options[CONF_PERSONS] == ["Ana", "Ion"]
    assert device.admin_only_move is True

    # the card of a normal user is told at once, and its commands are refused
    assert (await user_ws.receive_json())["event"]["can_move"] is False
    await user_ws.send_json_auto_id(
        {
            "type": "microlife_bp/assign",
            "entry_id": entry.entry_id,
            "keys": ["2026-02-09T00:20"],
            "person": "Ion",
        }
    )
    answer = await user_ws.receive_json()
    assert not answer["success"]
    assert answer["error"]["code"] == "unauthorized"
    assert device.records[0]["person"] is None

    # an administrator still can
    admin_ws = await hass_ws_client(hass)
    await admin_ws.send_json_auto_id({"type": "microlife_bp/subscribe"})
    assert (await admin_ws.receive_json())["success"]
    assert (await admin_ws.receive_json())["event"]["can_move"] is True
    await admin_ws.send_json_auto_id(
        {
            "type": "microlife_bp/assign",
            "entry_id": entry.entry_id,
            "keys": ["2026-02-09T00:20"],
            "person": "Ion",
        }
    )
    messages = [await admin_ws.receive_json(), await admin_ws.receive_json()]
    assert next(m for m in messages if m["type"] == "result")["result"] == {"moved": 1}
    assert device.records[0]["person"] == "Ion"

    # the action and the selector follow the same rule
    user = Context(user_id=hass_read_only_user.id)
    move = {
        "device_id": device.device_id,
        "measured_at": "2026-02-09 00:40:00",
        "person": "Ana",
    }
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN, "assign_measurement", move, blocking=True, context=user
        )
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": LAST, "option": "Ana"},
            blocking=True,
            context=user,
        )
    assert [r["person"] for r in device.records] == ["Ion", None, None]

    # an automation (no user) and an administrator are allowed
    await hass.services.async_call(DOMAIN, "assign_measurement", move, blocking=True)
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": LAST, "option": "Ana"},
        blocking=True,
        context=Context(user_id=hass_admin_user.id),
    )
    assert [r["person"] for r in device.records] == ["Ion", "Ana", "Ana"]
