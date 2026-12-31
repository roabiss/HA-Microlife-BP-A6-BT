"""Reading the monitor and keeping its measurements."""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging
import time
from typing import Any

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.auth.models import User
from homeassistant.core import CALLBACK_TYPE, Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.util import slugify
from homeassistant.util import dt as dt_util

from .const import (
    ACK_TIMEOUT,
    CLOCK_TOLERANCE,
    CONF_ADMIN_ONLY_MOVE,
    CONF_PERSONS,
    CONF_PERSON_ENTITIES,
    DOMAIN,
    EVENT_MEASUREMENT,
    MAX_STORED,
    NOTIFY_UUID,
    RESPONSE_TIMEOUT,
    RESYNC_INTERVAL,
    RETRY_BACKOFF,
    WRITE_UUID,
)
from .protocol import (
    CMD_DISCONNECT,
    CMD_GET_MEASUREMENTS,
    FrameAssembler,
    Measurement,
    ProtocolError,
    build_set_clock_command,
    is_ack,
    parse_measurements,
)
from .records import Record, record_key, record_time, to_record
from .statistics import async_clear_statistics, async_update_statistics

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1

type MicrolifeConfigEntry = ConfigEntry[MicrolifeDevice]


class MicrolifeDevice:
    """One Microlife monitor: triggers, Bluetooth session and stored readings."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the device."""
        self.hass = hass
        self.entry = entry
        self.address: str = entry.data[CONF_ADDRESS]
        self.name: str = entry.title
        self.persons: list[str] = list(entry.options.get(CONF_PERSONS, []))
        # name -> entity id of the Home Assistant person it is linked to
        self.person_entities: dict[str, str] = {
            name: entity_id
            for name, entity_id in entry.options.get(CONF_PERSON_ENTITIES, {}).items()
            if name in self.persons and entity_id
        }

        self.admin_only_move: bool = entry.options.get(CONF_ADMIN_ONLY_MOVE, False)

        self.records: list[Record] = []
        self.current_person: str | None = None
        self.last_sync: datetime | None = None
        self.memory_count: int | None = None
        self.initialized = False
        # Id of the monitor in the device registry, set during setup.
        self.device_id: str | None = None
        # Set when the entry is unloaded; listeners are told once more.
        self.stopped = False

        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._listeners: set[CALLBACK_TYPE] = set()
        self._sync_lock = asyncio.Lock()
        self._last_success = 0.0
        self._last_failure = 0.0
        self._failures = 0
        self._cancel_advertisement: CALLBACK_TYPE | None = None

    # ------------------------------------------------------------------ setup

    async def async_start(self) -> None:
        """Load stored readings and start listening for the monitor."""
        if (data := await self._store.async_load()) is not None:
            self.records = data.get("records", [])
            self.current_person = data.get("current_person")
            self.memory_count = data.get("memory_count")
            self.initialized = data.get("initialized", False)
            if last_sync := data.get("last_sync"):
                self.last_sync = dt_util.parse_datetime(last_sync)
        if self.current_person not in self.persons:
            self.current_person = None
        self._async_reconcile_persons()
        self._cancel_advertisement = bluetooth.async_register_advertisement_callback(
            self.hass, self._async_on_advertisement, self.address
        )

    @callback
    def async_set_admin_only_move(self, value: bool) -> None:
        """Apply the option and tell the entities and the dashboard cards."""
        if value != self.admin_only_move:
            self.admin_only_move = value
            self._async_notify()

    def can_move(self, user: User | None) -> bool:
        """Return whether this user may move measurements between persons.

        Without a user the call comes from Home Assistant itself (an
        automation or a script), which the administrator wrote.
        """
        return not self.admin_only_move or user is None or user.is_admin

    async def async_check_can_move(self, context: Context | None) -> None:
        """Raise when the user behind a call may not move measurements."""
        if not self.admin_only_move or context is None or context.user_id is None:
            return
        user = await self.hass.auth.async_get_user(context.user_id)
        if user is None or not user.is_admin:
            raise Unauthorized(context=context, permission="move measurements")

    @callback
    def _async_reconcile_persons(self) -> None:
        """Bring the stored readings in line with the configured persons.

        Readings of a person that was removed become unassigned and that
        person's statistics are deleted. A name that only changed its spelling
        (same slug, for example other capitals) keeps its readings.
        """
        by_slug = {slugify(person): person for person in self.persons}
        removed: set[str] = set()
        renamed: set[str] = set()
        for record in self.records:
            person = record.get("person")
            if person is None or person in self.persons:
                continue
            if (new_name := by_slug.get(slugify(person))) is not None:
                record["person"] = new_name
                renamed.add(new_name)
            else:
                record["person"] = None
                removed.add(person)
        if not removed and not renamed:
            return
        _LOGGER.debug(
            "%s: persons changed; unassigned the readings of %s, renamed to %s",
            self.name,
            sorted(removed),
            sorted(renamed),
        )
        for person in removed:
            async_clear_statistics(self, person)
        for person in renamed:
            async_update_statistics(self, person=person, rebuild=True)
        self._async_save()

    @callback
    def _async_check_clock(self, new_records: list[Record]) -> None:
        """Raise a repair issue while the monitor's clock is ahead."""
        issue_id = f"clock_ahead_{self.entry.entry_id}"
        limit = dt_util.now() + CLOCK_TOLERANCE
        ahead = [record for record in new_records if record_time(record) > limit]
        if not ahead:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        newest = max(record_time(record) for record in ahead)
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="clock_ahead",
            translation_placeholders={
                "name": self.name,
                "measured_at": f"{newest:%d.%m.%Y %H:%M}",
            },
        )

    @callback
    def async_stop(self) -> None:
        """Stop listening for the monitor."""
        if self._cancel_advertisement is not None:
            self._cancel_advertisement()
            self._cancel_advertisement = None
        self.stopped = True
        # The entities are gone by now; this tells the dashboard cards.
        self._async_notify()

    async def async_flush(self) -> None:
        """Write the readings to disk now."""
        await self._store.async_save(self._data_to_save())

    async def async_remove_storage(self) -> None:
        """Delete the stored readings."""
        await self._store.async_remove()

    def _async_save(self) -> None:
        self._store.async_delay_save(self._data_to_save, 1.0)

    @callback
    def _data_to_save(self) -> dict[str, Any]:
        return {
            "records": self.records,
            "current_person": self.current_person,
            "memory_count": self.memory_count,
            "initialized": self.initialized,
            "last_sync": self.last_sync.isoformat() if self.last_sync else None,
        }

    # -------------------------------------------------------------- listeners

    @callback
    def async_add_listener(self, update_callback: CALLBACK_TYPE) -> CALLBACK_TYPE:
        """Call update_callback whenever the data changes."""
        self._listeners.add(update_callback)

        @callback
        def remove() -> None:
            self._listeners.discard(update_callback)

        return remove

    @callback
    def _async_notify(self) -> None:
        for update_callback in list(self._listeners):
            update_callback()

    # ---------------------------------------------------------------- queries

    def latest(self, person: str | None = None) -> Record | None:
        """Return the newest reading, optionally of one person."""
        for record in reversed(self.records):
            if person is None or record.get("person") == person:
                return record
        return None

    def recent(self, count: int, person: str | None = None) -> list[Record]:
        """Return the newest readings, newest first."""
        result: list[Record] = []
        for record in reversed(self.records):
            if person is None or record.get("person") == person:
                result.append(record)
                if len(result) == count:
                    break
        return result

    # ---------------------------------------------------------------- persons

    @callback
    def async_set_current_person(self, person: str | None) -> None:
        """Choose who the next readings belong to."""
        self.current_person = person
        self._async_save()
        self._async_notify()

    @callback
    def async_reassign_latest(self, person: str | None) -> None:
        """Move the newest reading to another person."""
        if (record := self.latest()) is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="no_measurements"
            )
        self.async_assign([record], person)

    @callback
    def async_assign(self, records: list[Record], person: str | None) -> int:
        """Move stored readings to a person (None: nobody). Return how many moved."""
        affected: set[str] = set()
        moved = 0
        for record in records:
            previous = record.get("person")
            if previous == person:
                continue
            record["person"] = person
            moved += 1
            affected.update(name for name in (previous, person) if name is not None)
        if not moved:
            return 0
        self._async_save()
        # Rebuild the statistics of everybody involved from the stored readings.
        for name in affected:
            async_update_statistics(self, person=name, rebuild=True)
        self._async_notify()
        return moved

    def find(self, measured_at: datetime) -> list[Record]:
        """Return the readings taken at a given minute (local time)."""
        wanted = measured_at.replace(tzinfo=None).isoformat(timespec="minutes")
        return [record for record in self.records if record["t"] == wanted]

    # ---------------------------------------------------------------- trigger

    @callback
    def _async_on_advertisement(self, service_info: BluetoothServiceInfoBleak) -> None:
        """Start a read when a scanner hears the monitor.

        The monitor only advertises for a while after a measurement, so an
        advertisement means there is probably something new to read.
        """
        if not service_info.connectable or self._sync_lock.locked():
            return
        now = time.monotonic()
        if self._last_success and now - self._last_success < RESYNC_INTERVAL:
            return
        if self._last_failure and now - self._last_failure < RETRY_BACKOFF:
            return
        self.entry.async_create_background_task(
            self.hass,
            self._async_triggered_sync(service_info.device),
            f"{DOMAIN} sync {self.address}",
        )

    async def _async_triggered_sync(self, ble_device: BLEDevice) -> None:
        try:
            await self.async_sync(ble_device)
        except HomeAssistantError as err:
            # The monitor often stops advertising before a connection is made;
            # the next advertisement triggers another attempt.
            level = logging.WARNING if self._failures == 3 else logging.DEBUG
            _LOGGER.log(level, "Could not read %s: %s", self.name, err)

    # ------------------------------------------------------------------- sync

    async def async_sync(self, ble_device: BLEDevice | None = None) -> int:
        """Connect to the monitor, read its memory, return the new readings.

        ble_device is the device as reported by the scanner that just heard
        the monitor; it is used when Home Assistant has no better one.
        """
        if self._sync_lock.locked():
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="sync_in_progress"
            )
        async with self._sync_lock:
            try:
                frame = await self._async_request(
                    CMD_GET_MEASUREMENTS, RESPONSE_TIMEOUT, ble_device
                )
                response = parse_measurements(frame)
            except (BleakError, TimeoutError, ProtocolError) as err:
                self._last_failure = time.monotonic()
                self._failures += 1
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="sync_failed",
                    translation_placeholders={"error": str(err) or type(err).__name__},
                ) from err
            self._last_success = time.monotonic()
            self._last_failure = 0.0
            self._failures = 0
            if response.invalid_records:
                _LOGGER.warning(
                    "%s sent %d record(s) that could not be decoded",
                    self.name,
                    response.invalid_records,
                )
            return self._async_process(response.reported_count, response.measurements)

    def _best_ble_device(self, fallback: BLEDevice | None) -> BLEDevice | None:
        """Return the monitor through the connectable scanner hearing it best."""
        return (
            bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            or fallback
        )

    async def async_set_clock(self) -> None:
        """Set the monitor's clock to Home Assistant's local time."""
        if self._sync_lock.locked():
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="sync_in_progress"
            )
        async with self._sync_lock:
            command = build_set_clock_command(dt_util.now().replace(tzinfo=None))
            try:
                frame = await self._async_request(command, ACK_TIMEOUT, None)
            except (BleakError, TimeoutError, ProtocolError) as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="clock_failed",
                    translation_placeholders={"error": str(err) or type(err).__name__},
                ) from err
            if not is_ack(frame):
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="clock_not_confirmed",
                    translation_placeholders={"answer": frame.hex(" ").upper()},
                )
            _LOGGER.debug("%s: clock set, confirmed by the monitor", self.name)

    async def _async_request(
        self, command: bytes, timeout: float, fallback: BLEDevice | None
    ) -> bytes:
        """Connect, send one command, return the answer frame, disconnect."""
        ble_device = self._best_ble_device(fallback)
        if ble_device is None:
            raise BleakError("the monitor is not in range of a connectable scanner")

        assembler = FrameAssembler()
        loop = asyncio.get_running_loop()
        result: asyncio.Future[bytes] = loop.create_future()

        def on_notification(_sender: Any, data: bytearray) -> None:
            if result.done():
                return
            try:
                frame = assembler.feed(bytes(data))
            except ProtocolError as err:
                result.set_exception(err)
                return
            if frame is not None:
                result.set_result(frame)

        client = await establish_connection(
            BleakClientWithServiceCache,
            ble_device,
            self.name,
            max_attempts=3,
            ble_device_callback=lambda: self._best_ble_device(ble_device),
        )
        try:
            await client.start_notify(NOTIFY_UUID, on_notification)
            await client.write_gatt_char(WRITE_UUID, command, response=True)
            async with asyncio.timeout(timeout):
                frame = await result
            await self._async_end_session(client)
            return frame
        finally:
            if not result.done():
                result.cancel()
            try:
                await client.disconnect()
            except (BleakError, TimeoutError) as err:
                # The answer, if any, is already in hand.
                _LOGGER.debug("%s: disconnect failed: %s", self.name, err)

    async def _async_end_session(self, client: BleakClientWithServiceCache) -> None:
        """Tell the monitor we are done, so it does not wait for more.

        The answer is already in hand; if the monitor does not like or does not
        answer this command, nothing is lost.
        """
        try:
            async with asyncio.timeout(3):
                await client.write_gatt_char(WRITE_UUID, CMD_DISCONNECT, response=True)
        except (BleakError, TimeoutError) as err:
            _LOGGER.debug("%s: end-of-session command not accepted: %s", self.name, err)

    @callback
    def _async_process(
        self, reported_count: int, measurements: list[Measurement]
    ) -> int:
        """Store readings not seen before and publish them."""
        known = {record_key(record) for record in self.records}
        # Everything found at the very first read is history: it is imported,
        # but belongs to nobody and raises no events.
        first_read = not self.initialized
        person = None if first_read else self.current_person

        new_records: list[Record] = []
        for measurement in measurements:
            record = to_record(measurement, person)
            if record_key(record) in known:
                continue
            known.add(record_key(record))
            new_records.append(record)

        self.memory_count = reported_count
        self.last_sync = dt_util.utcnow()
        self.initialized = True

        if new_records:
            self._async_check_clock(new_records)
            self.records.extend(new_records)
            self.records.sort(key=lambda record: record["t"])
            del self.records[:-MAX_STORED]
            async_update_statistics(self, person=None, changed=new_records)
            if person is not None:
                async_update_statistics(self, person=person, changed=new_records)
            if not first_read:
                for record in new_records:
                    self.hass.bus.async_fire(
                        EVENT_MEASUREMENT,
                        {
                            "device_id": self.device_id,
                            "address": self.address,
                            "systolic": record["s"],
                            "diastolic": record["d"],
                            "pulse": record["p"],
                            "measured_at": record_time(record).isoformat(),
                            "person": record["person"],
                            "person_entity_id": self.person_entities.get(
                                record["person"]
                            ),
                        },
                    )
            _LOGGER.debug(
                "%s: %d new reading(s), %d in the monitor's memory",
                self.name,
                len(new_records),
                reported_count,
            )

        self._async_save()
        self._async_notify()
        return len(new_records)
