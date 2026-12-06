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
    CONF_PERSONS,
    DOMAIN,
    LOCAL_NAME,
    SERVICE_UUID,
)

from .conftest import ADDRESS
from .test_init import service_info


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
    assert result["options"] == {CONF_PERSONS: ["Ana", "Ion"]}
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


async def test_options_flow(hass: HomeAssistant, enable_bluetooth: None) -> None:
    """The persons can be changed later."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=ADDRESS,
        data={CONF_ADDRESS: ADDRESS},
        options={CONF_PERSONS: ["Ana"]},
        title="Microlife BP A6 BT",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_PERSONS: ["Ana", "Ion"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options == {CONF_PERSONS: ["Ana", "Ion"]}
    assert hass.states.get("sensor.microlife_bp_a6_bt_ion_systolic") is not None


def test_supported_device_matcher() -> None:
    """The manifest matcher and the flow agree on what a monitor looks like."""
    info: BluetoothServiceInfoBleak = service_info()
    assert info.name == LOCAL_NAME
    assert SERVICE_UUID in info.service_uuids
