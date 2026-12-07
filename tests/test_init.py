"""Tests of reading the monitor, persons, events and statistics."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
import time
from typing import Any
from unittest.mock import AsyncMock, patch

from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from bleak.exc import BleakError
import pytest

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.components.recorder import Recorder
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
)
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.microlife_bp.const import (
    CONF_PERSON_ENTITIES,
    CONF_PERSONS,
    DOMAIN,
    EVENT_MEASUREMENT,
    LOCAL_NAME,
    NOTIFY_UUID,
    SERVICE_UUID,
    WRITE_UUID,
)
from custom_components.microlife_bp.protocol import (
    CMD_DISCONNECT,
    CMD_GET_MEASUREMENTS,
    COMMAND_SET_CLOCK,
)

from .conftest import ADDRESS, build_frame, chunked

HISTORY = [
    (135, 89, 83, datetime(2026, 2, 9, 0, 20)),
    (131, 85, 80, datetime(2026, 2, 9, 0, 40)),
    (150, 81, 61, datetime(2026, 3, 1, 21, 23)),
]
NEW = (122, 77, 92, datetime(2026, 12, 5, 11, 27))


@pytest.fixture(autouse=True)
def _recorder_and_custom_integrations(
    recorder_mock: Recorder, enable_custom_integrations: None
) -> None:
    """Start the recorder first, then allow custom integrations."""


def service_info(connectable: bool = True) -> BluetoothServiceInfoBleak:
    """Return what a scanner reports when it hears the monitor."""
    device = BLEDevice(ADDRESS, LOCAL_NAME, {})
    advertisement = AdvertisementData(
        local_name=LOCAL_NAME,
        manufacturer_data={},
        service_data={},
        service_uuids=[SERVICE_UUID],
        tx_power=None,
        rssi=-60,
        platform_data=(),
    )
    return BluetoothServiceInfoBleak(
        name=LOCAL_NAME,
        address=ADDRESS,
        rssi=-60,
        manufacturer_data={},
        service_data={},
        service_uuids=[SERVICE_UUID],
        source="local",
        device=device,
        advertisement=advertisement,
        connectable=connectable,
        time=time.monotonic(),
        tx_power=None,
    )


def ack_frame() -> bytes:
    """Return the monitor's confirmation of a "set" command."""
    frame = bytes([0x4D, 0x31, 0x00, 0x02, 0x81])
    return frame + bytes([sum(frame) & 0xFF])


class FakeClient:
    """A monitor that answers the commands it understands."""

    def __init__(
        self,
        frame: bytes = b"",
        *,
        fail: Exception | None = None,
        clock_answer: bytes | None = None,
        reject_disconnect: bool = False,
    ) -> None:
        """Initialize the fake."""
        self.frame = frame
        self.fail = fail
        self.clock_answer = ack_frame() if clock_answer is None else clock_answer
        self.reject_disconnect = reject_disconnect
        self.written: list[bytes] = []
        self.disconnected = False
        self._callback: Callable[[Any, bytearray], None] | None = None

    async def start_notify(self, uuid: str, callback: Callable[..., None]) -> None:
        assert uuid == NOTIFY_UUID
        self._callback = callback

    async def write_gatt_char(self, uuid: str, data: bytes, response: bool) -> None:
        assert uuid == WRITE_UUID
        assert response is True
        if self.fail is not None:
            raise self.fail
        data = bytes(data)
        self.written.append(data)
        assert self._callback is not None
        if data == CMD_DISCONNECT:
            if self.reject_disconnect:
                raise BleakError("not connected")
            return
        answer = self.clock_answer if data[4] == COMMAND_SET_CLOCK else self.frame
        for chunk in chunked(answer):
            self._callback(None, bytearray(chunk))

    async def disconnect(self) -> None:
        self.disconnected = True


async def setup_entry(hass: HomeAssistant, persons: list[str]) -> MockConfigEntry:
    """Set up the integration."""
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


def hear_monitor(hass: HomeAssistant) -> None:
    """Simulate a scanner hearing the monitor."""
    bluetooth.async_get_advertisement_callback(hass)(service_info())


@contextmanager
def patch_connection(client: FakeClient) -> Iterator[AsyncMock]:
    """Make the integration connect to the fake monitor."""
    with (
        patch(
            "custom_components.microlife_bp.device.bluetooth"
            ".async_ble_device_from_address",
            return_value=BLEDevice(ADDRESS, LOCAL_NAME, {}),
        ),
        patch(
            "custom_components.microlife_bp.device.establish_connection",
            return_value=client,
        ) as connect,
    ):
        yield connect


def state(hass: HomeAssistant, entity_id: str) -> str:
    """Return the state of an entity."""
    entity_state = hass.states.get(entity_id)
    assert entity_state is not None, entity_id
    return entity_state.state


async def stats(hass: HomeAssistant, statistic_id: str) -> list[dict[str, Any]]:
    """Return all hourly rows of a statistics series."""
    await async_wait_recording_done(hass)
    result = await hass.async_add_executor_job(
        statistics_during_period,
        hass,
        dt_util.utc_from_timestamp(0),
        None,
        {statistic_id},
        "hour",
        None,
        {"mean", "min", "max"},
    )
    return result.get(statistic_id, [])


SYSTOLIC = "sensor.microlife_bp_a6_bt_systolic"
STAT = f"{DOMAIN}:18_7a_93_00_00_01"


async def test_read_on_advertisement(
    recorder_mock: Recorder, hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """Hearing the monitor reads it; history is imported without events."""
    entry = await setup_entry(hass, ["Ana", "Ion"])
    device = entry.runtime_data
    events = async_capture_events(hass, EVENT_MEASUREMENT)
    assert state(hass, SYSTOLIC) == "unknown"

    client = FakeClient(build_frame(HISTORY))
    with patch_connection(client):
        hear_monitor(hass)
        await hass.async_block_till_done(wait_background_tasks=True)

    # the read command, then the end-of-session command
    assert client.written == [CMD_GET_MEASUREMENTS, CMD_DISCONNECT]
    assert client.disconnected
    assert state(hass, SYSTOLIC) == "150"
    assert state(hass, "sensor.microlife_bp_a6_bt_diastolic") == "81"
    assert state(hass, "sensor.microlife_bp_a6_bt_pulse") == "61"
    assert state(hass, "sensor.microlife_bp_a6_bt_measurements_in_memory") == "3"
    last = hass.states.get("sensor.microlife_bp_a6_bt_last_measurement")
    assert last is not None
    zone = dt_util.get_default_time_zone()
    assert dt_util.parse_datetime(last.state) == datetime(
        2026, 3, 1, 21, 23, tzinfo=zone
    )
    assert len(last.attributes["recent"]) == 3
    assert last.attributes["recent"][0]["evaluation"] == "hypertension_stage_2"
    assert state(hass, "sensor.microlife_bp_a6_bt_evaluation") == (
        "hypertension_stage_2"
    )
    # history belongs to nobody and raises no events
    assert events == []
    assert state(hass, "sensor.microlife_bp_a6_bt_ana_systolic") == "unknown"
    assert state(hass, "select.microlife_bp_a6_bt_person_of_last_measurement") == (
        "unassigned"
    )

    # two readings in the same hour become one row with mean/min/max
    rows = await stats(hass, f"{STAT}_systolic")
    assert len(rows) == 2
    assert rows[0]["start"] == datetime(2026, 2, 9, 0, 0, tzinfo=zone).timestamp()
    assert (rows[0]["mean"], rows[0]["min"], rows[0]["max"]) == (133, 131, 135)
    assert rows[1]["mean"] == 150
    assert await stats(hass, f"{STAT}_ana_systolic") == []

    # while the monitor keeps advertising it is not read again straight away
    with patch_connection(FakeClient(build_frame(HISTORY))) as connect:
        hear_monitor(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    connect.assert_not_called()
    # hearing the monitor again must not reload the integration
    assert entry.runtime_data is device
    assert device.initialized


async def test_new_reading_person_and_reassign(
    recorder_mock: Recorder, hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """A new reading goes to the current person and can be moved."""
    entry = await setup_entry(hass, ["Ana", "Ion"])
    device = entry.runtime_data
    with patch_connection(FakeClient(build_frame(HISTORY))):
        assert await device.async_sync() == 3
    events: list[Event] = async_capture_events(hass, EVENT_MEASUREMENT)

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.microlife_bp_a6_bt_current_person", "option": "Ana"},
        blocking=True,
    )
    with patch_connection(FakeClient(build_frame([*HISTORY, NEW]))):
        assert await device.async_sync() == 1
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data["person"] == "Ana"
    assert events[0].data["systolic"] == 122
    assert state(hass, SYSTOLIC) == "122"
    assert state(hass, "sensor.microlife_bp_a6_bt_ana_systolic") == "122"
    assert state(hass, "sensor.microlife_bp_a6_bt_ion_systolic") == "unknown"
    assert len(await stats(hass, f"{STAT}_systolic")) == 3
    assert [row["mean"] for row in await stats(hass, f"{STAT}_ana_pulse")] == [92]

    # reading the same memory again changes nothing
    with patch_connection(FakeClient(build_frame([*HISTORY, NEW]))):
        assert await device.async_sync() == 0
    assert len(events) == 1

    # the reading was taken by Ion after all
    await hass.services.async_call(
        "select",
        "select_option",
        {
            "entity_id": "select.microlife_bp_a6_bt_person_of_last_measurement",
            "option": "Ion",
        },
        blocking=True,
    )
    assert state(hass, "sensor.microlife_bp_a6_bt_ana_systolic") == "unknown"
    assert state(hass, "sensor.microlife_bp_a6_bt_ion_systolic") == "122"
    assert await stats(hass, f"{STAT}_ana_pulse") == []
    assert [row["mean"] for row in await stats(hass, f"{STAT}_ion_pulse")] == [92]
    assert len(await stats(hass, f"{STAT}_systolic")) == 3


async def test_memory_wraps_around(
    recorder_mock: Recorder, hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """Readings dropped by the monitor stay known; they are not new again."""
    entry = await setup_entry(hass, [])
    device = entry.runtime_data
    with patch_connection(FakeClient(build_frame(HISTORY))):
        assert await device.async_sync() == 3
    # the monitor dropped its oldest reading and stored a new one
    with patch_connection(FakeClient(build_frame([*HISTORY[1:], NEW]))):
        assert await device.async_sync() == 1
    assert len(device.records) == 4
    assert state(hass, "sensor.microlife_bp_a6_bt_measurements_in_memory") == "3"
    # without persons there are no selectors
    assert hass.states.get("select.microlife_bp_a6_bt_current_person") is None


async def test_readings_survive_restart(
    recorder_mock: Recorder, hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """Stored readings and the current person are restored after a reload."""
    entry = await setup_entry(hass, ["Ana"])
    device = entry.runtime_data
    with patch_connection(FakeClient(build_frame(HISTORY))):
        await device.async_sync()
    device.async_set_current_person("Ana")

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, SYSTOLIC) == "150"
    assert state(hass, "select.microlife_bp_a6_bt_current_person") == "Ana"
    assert entry.runtime_data.initialized


async def test_failures(
    recorder_mock: Recorder, hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """Errors are reported and the connection is always closed."""
    entry = await setup_entry(hass, [])
    device = entry.runtime_data

    # not in range of a connectable scanner
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": "button.microlife_bp_a6_bt_read_now"},
            blocking=True,
        )

    # the write fails
    client = FakeClient(b"", fail=BleakError("write failed"))
    with patch_connection(client), pytest.raises(HomeAssistantError):
        await device.async_sync()
    assert client.disconnected

    # a corrupted answer
    frame = bytearray(build_frame(HISTORY))
    frame[-1] ^= 0xFF
    client = FakeClient(bytes(frame))
    with patch_connection(client), pytest.raises(HomeAssistantError):
        await device.async_sync()
    assert client.disconnected
    assert device.records == []
    assert state(hass, SYSTOLIC) == "unknown"


async def test_removed_person_device_is_cleaned_up(
    recorder_mock: Recorder, hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """Removing a person removes that person's device."""
    entry = await setup_entry(hass, ["Ana", "Ion"])
    registry = dr.async_get(hass)
    assert len(dr.async_entries_for_config_entry(registry, entry.entry_id)) == 3

    hass.config_entries.async_update_entry(entry, options={CONF_PERSONS: ["Ana"]})
    await hass.async_block_till_done()
    names = {
        device.name
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id)
    }
    assert names == {"Microlife BP A6 BT", "Microlife BP A6 BT Ana"}


def test_resync_interval_is_sane() -> None:
    """The interval must be longer than one read session."""
    from custom_components.microlife_bp.const import RESPONSE_TIMEOUT, RESYNC_INTERVAL

    assert RESYNC_INTERVAL > RESPONSE_TIMEOUT
    assert timedelta(seconds=RESYNC_INTERVAL) < timedelta(minutes=10)


async def test_end_of_session_command_may_fail(
    hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """A monitor that rejects the end-of-session command is still read."""
    entry = await setup_entry(hass, [])
    client = FakeClient(build_frame(HISTORY), reject_disconnect=True)
    with patch_connection(client):
        assert await entry.runtime_data.async_sync() == 3
    assert client.disconnected
    assert state(hass, SYSTOLIC) == "150"


async def test_set_clock(hass: HomeAssistant, enable_bluetooth: None) -> None:
    """The clock button sends Home Assistant's local time and wants an answer."""
    await setup_entry(hass, [])
    press = {"entity_id": "button.microlife_bp_a6_bt_set_clock"}

    client = FakeClient()
    with patch_connection(client):
        await hass.services.async_call("button", "press", press, blocking=True)
    command = client.written[0]
    now = dt_util.now()
    assert command[:5] == bytes([0x4D, 0xFF, 0x00, 0x08, COMMAND_SET_CLOCK])
    assert command[5:8] == bytes([now.year - 2000, now.month, now.day])
    assert command[8] == now.hour
    assert command[-1] == sum(command[:-1]) & 0xFF
    assert len(command) == 12
    assert client.written[1] == CMD_DISCONNECT
    assert client.disconnected

    # an answer that is not the confirmation is reported
    client = FakeClient(clock_answer=build_frame(HISTORY))
    with patch_connection(client), pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call("button", "press", press, blocking=True)
    assert err.value.translation_key == "clock_not_confirmed"

    # not reachable
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call("button", "press", press, blocking=True)
    assert err.value.translation_key == "clock_failed"


async def test_linked_person_and_services(
    hass: HomeAssistant, enable_bluetooth: None
) -> None:
    """Linked persons show up in the event; actions read and move readings."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=ADDRESS,
        data={CONF_ADDRESS: ADDRESS},
        options={
            CONF_PERSONS: ["Ana", "Ion"],
            CONF_PERSON_ENTITIES: {"Ana": "person.ana", "Gone": "person.gone"},
        },
        title="Microlife BP A6 BT",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    device = entry.runtime_data
    # links of names that are not configured are ignored
    assert device.person_entities == {"Ana": "person.ana"}

    with patch_connection(FakeClient(build_frame(HISTORY))):
        await device.async_sync()
    device.async_set_current_person("Ana")
    events = async_capture_events(hass, EVENT_MEASUREMENT)
    with patch_connection(FakeClient(build_frame([*HISTORY, NEW]))):
        await device.async_sync()
    await hass.async_block_till_done()
    assert events[0].data["person_entity_id"] == "person.ana"
    ana_last = hass.states.get("sensor.microlife_bp_a6_bt_ana_last_measurement")
    assert ana_last is not None
    assert ana_last.attributes["person_entity_id"] == "person.ana"
    assert state(hass, "sensor.microlife_bp_a6_bt_ana_evaluation") == "elevated"

    device_id = device.device_id
    response = await hass.services.async_call(
        DOMAIN,
        "get_measurements",
        {"device_id": device_id},
        blocking=True,
        return_response=True,
    )
    assert [m["systolic"] for m in response["measurements"]] == [122, 150, 131, 135]
    assert response["measurements"][0]["person"] == "Ana"
    assert response["measurements"][0]["evaluation"] == "elevated"

    response = await hass.services.async_call(
        DOMAIN,
        "get_measurements",
        {"device_id": device_id, "person": "Ana", "limit": 5},
        blocking=True,
        return_response=True,
    )
    assert len(response["measurements"]) == 1

    response = await hass.services.async_call(
        DOMAIN,
        "get_measurements",
        {"device_id": device_id, "start": "2026-02-09 00:30:00", "end": "2026-03-02"},
        blocking=True,
        return_response=True,
    )
    assert [m["systolic"] for m in response["measurements"]] == [150, 131]

    # move an old reading to Ion
    await hass.services.async_call(
        DOMAIN,
        "assign_measurement",
        {"device_id": device_id, "measured_at": "2026-03-01 21:23:00", "person": "Ion"},
        blocking=True,
    )
    assert state(hass, "sensor.microlife_bp_a6_bt_ion_systolic") == "150"
    assert state(hass, "sensor.microlife_bp_a6_bt_ana_systolic") == "122"
    assert [row["mean"] for row in await stats(hass, f"{STAT}_ion_systolic")] == [150]

    # and back to nobody
    await hass.services.async_call(
        DOMAIN,
        "assign_measurement",
        {"device_id": device_id, "measured_at": "2026-03-01 21:23:00"},
        blocking=True,
    )
    assert state(hass, "sensor.microlife_bp_a6_bt_ion_systolic") == "unknown"
    assert await stats(hass, f"{STAT}_ion_systolic") == []

    for data, key in (
        (
            {"device_id": device_id, "measured_at": "2020-01-01 00:00:00"},
            "measurement_not_found",
        ),
        (
            {
                "device_id": device_id,
                "measured_at": "2026-03-01 21:23:00",
                "person": "X",
            },
            "unknown_person",
        ),
        (
            {"device_id": "nope", "measured_at": "2026-03-01 21:23:00"},
            "device_not_found",
        ),
    ):
        with pytest.raises(ServiceValidationError) as err:
            await hass.services.async_call(
                DOMAIN, "assign_measurement", data, blocking=True
            )
        assert err.value.translation_key == key
