"""Tests of the corrections made after the 1.0.0 review."""

from __future__ import annotations

from datetime import timedelta

from bleak.exc import BleakError
import pytest

from homeassistant.components.recorder import Recorder
from homeassistant.config_entries import SOURCE_BLUETOOTH
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.util import dt as dt_util

from custom_components.microlife_bp.config_flow import clean_persons, rejected_persons
from custom_components.microlife_bp.const import CONF_PERSONS, DOMAIN

from .conftest import build_frame
from .test_init import (
    HISTORY,
    NEW,
    FakeClient,
    hear_monitor,
    patch_connection,
    service_info,
    setup_entry,
    state,
)


@pytest.fixture(autouse=True)
def _recorder_and_custom_integrations(
    recorder_mock: Recorder, enable_custom_integrations: None
) -> None:
    """Start the recorder first, then allow custom integrations."""


async def _read(hass: HomeAssistant, readings: list, **client_args) -> FakeClient:
    client = FakeClient(build_frame(readings), **client_args)
    with patch_connection(client):
        hear_monitor(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    return client


def test_rejected_persons() -> None:
    """Names that clash or are reserved are reported, not silently dropped."""
    raw = [" Ana ", "ana", "Ion", "Ion", "", "__all__", "Unassigned", "😀", "🙂"]
    assert clean_persons(raw) == ["Ana", "Ion", "😀"]
    assert rejected_persons(raw) == ["ana", "__all__", "Unassigned", "🙂"]
    assert rejected_persons(["Ana", "Ion", " Ana "]) == []


async def test_flow_refuses_clashing_names(
    hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """The form comes back with the names that cannot be used."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PERSONS: ["Ana", "ana"]}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_PERSONS: "invalid_persons"}
    assert result["description_placeholders"]["names"] == "ana"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PERSONS: ["Ana", "Ion"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY

    # the same check when the persons are edited later
    entry = result["result"]
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "persons"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_PERSONS: ["Ana", "__none__"]}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_PERSONS: "invalid_persons"}


async def test_removed_and_respelled_persons(
    hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """Readings of a removed person become unassigned; a respelled one keeps them."""
    entry = await setup_entry(hass, ["Ana", "Ion"])
    await _read(hass, HISTORY)
    device = entry.runtime_data
    device.async_assign(device.records[:1], "Ana")
    device.async_assign(device.records[1:], "Ion")
    await hass.async_block_till_done()

    hass.config_entries.async_update_entry(entry, options={CONF_PERSONS: ["ana"]})
    await hass.async_block_till_done(wait_background_tasks=True)

    device = entry.runtime_data
    assert device.persons == ["ana"]
    assert [record["person"] for record in device.records] == ["ana", None, None]
    assert state(hass, "sensor.microlife_bp_a6_bt_ana_systolic") == "135"
    assert hass.states.get("sensor.microlife_bp_a6_bt_ion_systolic") is None

    # the person devices carry no deprecated device info
    names = {
        device_entry.name
        for device_entry in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
    }
    assert names == {"Microlife BP A6 BT", "Microlife BP A6 BT ana"}


async def test_clock_ahead_issue(
    hass: HomeAssistant, enable_bluetooth: None, issue_registry: ir.IssueRegistry
) -> None:
    """A reading dated in the future raises an issue; a correct one clears it."""
    entry = await setup_entry(hass, [])
    issue_id = f"clock_ahead_{entry.entry_id}"
    await _read(hass, HISTORY)
    assert issue_registry.async_get_issue(DOMAIN, issue_id) is None

    now = dt_util.now().replace(tzinfo=None, second=0, microsecond=0)
    ahead = (120, 80, 70, now + timedelta(days=40))
    entry.runtime_data._last_success = 0.0
    await _read(hass, [*HISTORY, ahead])
    issue = issue_registry.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "clock_ahead"

    correct = (118, 76, 66, now - timedelta(minutes=2))
    entry.runtime_data._last_success = 0.0
    await _read(hass, [*HISTORY, ahead, correct])
    assert issue_registry.async_get_issue(DOMAIN, issue_id) is None


async def test_failed_disconnect_keeps_the_reading(
    hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """An error while disconnecting does not undo a successful read."""
    entry = await setup_entry(hass, [])

    class FailingDisconnect(FakeClient):
        async def disconnect(self) -> None:
            raise BleakError("already gone")

    client = FailingDisconnect(build_frame([*HISTORY, NEW]))
    with patch_connection(client):
        hear_monitor(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert len(entry.runtime_data.records) == 4
    assert state(hass, "sensor.microlife_bp_a6_bt_systolic") == "122"
