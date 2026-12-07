"""Tests of the config flow."""

from __future__ import annotations

import pytest

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.microlife_bp.config_flow import clean_persons
from custom_components.microlife_bp.const import (
    CONF_PERSON_ENTITIES,
    CONF_PERSONS,
    DOMAIN,
    LOCAL_NAME,
    SERVICE_UUID,
)

from .conftest import ADDRESS, build_frame
from .test_init import HISTORY, FakeClient, patch_connection, service_info


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from custom_components."""


def test_clean_persons() -> None:
    """Names are stripped; empty, duplicate and reserved names are dropped."""
    assert clean_persons([" Ana ", "", "ana", "Ion", "Unassigned"]) == ["Ana", "Ion"]
    assert clean_persons(None) == []


async def test_bluetooth_discovery(hass: HomeAssistant, enable_bluetooth: None) -> None:
    """A discovered monitor can be added with persons."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "persons"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PERSONS: ["Ana", "Ion"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_ADDRESS: ADDRESS}
    assert result["options"] == {
        CONF_PERSONS: ["Ana", "Ion"],
        CONF_PERSON_ENTITIES: {},
    }
    assert result["result"].unique_id == ADDRESS


async def test_bluetooth_discovery_already_configured(
    hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """A monitor is only set up once."""
    MockConfigEntry(
        domain=DOMAIN, unique_id=ADDRESS, data={CONF_ADDRESS: ADDRESS}
    ).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_user_flow_without_devices(
    hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """Adding by hand without a monitor in range explains what to do."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_bluetooth_discovery_with_link(
    hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """With persons in Home Assistant the names can be linked to them."""
    hass.states.async_set("person.ana_maria", "home")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PERSONS: ["Ana", "Ion"]}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "link"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"Ana": "person.ana_maria"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {
        CONF_PERSONS: ["Ana", "Ion"],
        CONF_PERSON_ENTITIES: {"Ana": "person.ana_maria"},
    }


async def _setup(hass: HomeAssistant, persons: list[str]) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=ADDRESS,
        data={CONF_ADDRESS: ADDRESS},
        options={CONF_PERSONS: persons},
        title="Microlife BP A6 BT",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_options_flow_persons(
    hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """The persons and their links can be changed later."""
    hass.states.async_set("person.ion", "home")
    entry = await _setup(hass, ["Ana"])

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "persons"}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_PERSONS: ["Ana", "Ion"]}
    )
    assert result["step_id"] == "link"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"Ion": "person.ion"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options == {
        CONF_PERSONS: ["Ana", "Ion"],
        CONF_PERSON_ENTITIES: {"Ion": "person.ion"},
    }
    assert hass.states.get("sensor.microlife_bp_a6_bt_ion_systolic") is not None
    assert entry.runtime_data.person_entities == {"Ion": "person.ion"}


async def test_options_flow_history(
    hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """Any stored measurement can be moved to a person from the UI."""
    entry = await _setup(hass, ["Ana", "Ion"])
    device = entry.runtime_data

    # nothing stored yet
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "history"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_measurements"

    with patch_connection(FakeClient(build_frame(HISTORY))):
        await device.async_sync()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "history"}
    )
    assert result["type"] is FlowResultType.FORM
    options = result["data_schema"].schema["measurements"].config["options"]
    # newest first, readable labels
    assert [option["label"] for option in options] == [
        "01.03.2026 21:23 — 150/81 mmHg, 61 bpm",
        "09.02.2026 00:40 — 131/85 mmHg, 80 bpm",
        "09.02.2026 00:20 — 135/89 mmHg, 83 bpm",
    ]
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "measurements": [options[1]["value"], options[2]["value"]],
            "person": "Ion",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    # the integration was not reloaded and the two readings moved
    assert entry.runtime_data is device
    assert [record.get("person") for record in device.records] == ["Ion", "Ion", None]
    ion = hass.states.get("sensor.microlife_bp_a6_bt_ion_systolic")
    assert ion is not None
    assert ion.state == "131"

    # without persons there is nothing to move to
    entry2 = MockConfigEntry(
        domain=DOMAIN,
        unique_id="18:7A:93:00:00:02",
        data={CONF_ADDRESS: "18:7A:93:00:00:02"},
        title="Second",
    )
    entry2.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry2.entry_id)
    result = await hass.config_entries.options.async_init(entry2.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "history"}
    )
    assert result["reason"] == "no_persons"


def test_supported_device_matcher() -> None:
    """The manifest matcher and the flow agree on what a monitor looks like."""
    info: BluetoothServiceInfoBleak = service_info()
    assert info.name == LOCAL_NAME
    assert SERVICE_UUID in info.service_uuids
