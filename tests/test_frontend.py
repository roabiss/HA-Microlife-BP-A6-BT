"""Tests of the dashboard card's file and websocket commands."""

from __future__ import annotations

from http import HTTPStatus

import pytest

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.components.recorder import Recorder
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.typing import (
    ClientSessionGenerator,
    WebSocketGenerator,
)

from custom_components.microlife_bp.frontend import CARD_FILE, STATIC_URL

from .conftest import build_frame
from .test_init import (
    HISTORY,
    NEW,
    FakeClient,
    hear_monitor,
    patch_connection,
    setup_entry,
)


@pytest.fixture(autouse=True)
def _recorder_and_custom_integrations(
    recorder_mock: Recorder, enable_custom_integrations: None
) -> None:
    """Start the recorder first, then allow custom integrations."""


async def test_card_is_served_and_loaded(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    enable_bluetooth: None,
    hass_client: ClientSessionGenerator,
) -> None:
    """The card file is reachable and added to the frontend's modules."""
    await setup_entry(hass, [])
    urls = hass.data[DATA_EXTRA_MODULE_URL].urls
    assert any(url.startswith(f"{STATIC_URL}/{CARD_FILE}?v=") for url in urls)

    client = await hass_client()
    response = await client.get(f"{STATIC_URL}/{CARD_FILE}")
    assert response.status == HTTPStatus.OK
    assert "microlife-bp-card" in await response.text()


async def test_subscribe_and_assign(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    enable_bluetooth: None,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """The card gets the readings, their changes, and can move them."""
    entry = await setup_entry(hass, ["Ana", "Ion"])
    with patch_connection(FakeClient(build_frame(HISTORY))):
        hear_monitor(hass)
        await hass.async_block_till_done(wait_background_tasks=True)

    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "microlife_bp/subscribe"})
    assert (await ws.receive_json())["success"]
    data = (await ws.receive_json())["event"]
    assert data["entry_id"] == entry.entry_id
    assert data["persons"] == ["Ana", "Ion"]
    assert [r["s"] for r in data["records"]] == [135, 131, 150]
    assert data["records"][0]["k"] == "2026-02-09T00:20"
    assert data["records"][0]["person"] is None

    # moving two readings is pushed to the card
    await ws.send_json_auto_id(
        {
            "type": "microlife_bp/assign",
            "entry_id": entry.entry_id,
            "keys": ["2026-02-09T00:20", "2026-03-01T21:23"],
            "person": "Ion",
        }
    )
    messages = [await ws.receive_json(), await ws.receive_json()]
    result = next(m for m in messages if m["type"] == "result")
    event = next(m for m in messages if m["type"] == "event")
    assert result["result"] == {"moved": 2}
    assert [r["person"] for r in event["event"]["records"]] == ["Ion", None, "Ion"]

    # a new reading is pushed too
    entry.runtime_data._last_success = 0.0
    with patch_connection(FakeClient(build_frame([*HISTORY, NEW]))):
        hear_monitor(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    pushed = (await ws.receive_json())["event"]
    assert len(pushed["records"]) == 4

    # unknown person and unknown monitor are refused
    await ws.send_json_auto_id(
        {
            "type": "microlife_bp/assign",
            "entry_id": entry.entry_id,
            "keys": ["2026-02-09T00:20"],
            "person": "Nobody",
        }
    )
    assert not (await ws.receive_json())["success"]
    await ws.send_json_auto_id({"type": "microlife_bp/subscribe", "entry_id": "nope"})
    assert not (await ws.receive_json())["success"]

    # unloading tells the card to subscribe again
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert (await ws.receive_json())["event"] == {"unloaded": True}
