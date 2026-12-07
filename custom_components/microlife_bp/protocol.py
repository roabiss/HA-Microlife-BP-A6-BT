"""Microlife BP A6 BT Bluetooth protocol.

Pure Python, no Home Assistant imports, so it can be tested on its own.

Frames in both directions look like this::

    4D xx LH LL <LEN bytes ... last one is the checksum>

``LH LL`` is the big-endian length of everything after the length field, so a
complete frame is ``4 + length`` bytes long. The checksum is the sum of all
preceding bytes modulo 256.

Answer to the "get measurements" command (BP A6 BT)::

    byte 7      number of stored measurements
    byte 33...  7-byte records, oldest first
    last byte   checksum

Record layout::

    [systolic][diastolic][pulse][b3][b4][minute][b6]
    day   = b3 & 0x1F
    hour  = b4 & 0x1F
    month = ((b4 >> 6) << 2) | (b3 >> 6)
    year  = 2000 + (b6 & 0x7F)
    bit 7 of b6 is a flag whose meaning is not known

The monitor has a single memory and no notion of users.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

FRAME_START = 0x4D
REQUEST_MARKER = 0xFF
HEADER_LENGTH = 4

RECORDS_OFFSET = 33
RECORD_LENGTH = 7
COUNT_OFFSET = 7

COMMAND_GET_MEASUREMENTS = 0x00
COMMAND_DISCONNECT = 0x04
COMMAND_SET_CLOCK = 0x0D

# Payload of the frame the monitor answers a successful "set" command with.
ACK = 0x81


class ProtocolError(Exception):
    """The monitor sent something that is not a valid frame."""


def checksum(data: bytes) -> int:
    """Return the checksum of data: the sum of all bytes modulo 256."""
    return sum(data) & 0xFF


def build_command(command: int, payload: bytes = b"") -> bytes:
    """Build a request frame for the monitor."""
    length = 1 + len(payload) + 1  # command + payload + checksum
    frame = bytes([FRAME_START, REQUEST_MARKER, length >> 8, length & 0xFF, command])
    frame += payload
    return frame + bytes([checksum(frame)])


# 4D FF 00 09 00 00 00 00 00 00 00 FD 52
CMD_GET_MEASUREMENTS = build_command(
    COMMAND_GET_MEASUREMENTS, bytes([0, 0, 0, 0, 0, 0, 0xFD])
)


# 4D FF 00 02 04 52. Tells the monitor the session is over. Taken from the
# protocol of a sibling model (BP3GY1-2N); the BP A6 BT uses the same framing.
CMD_DISCONNECT = build_command(COMMAND_DISCONNECT)


def build_set_clock_command(now: datetime) -> bytes:
    """Build the command that sets the monitor's clock to now (local time).

    Like CMD_DISCONNECT this comes from the sibling model's protocol.
    """
    return build_command(
        COMMAND_SET_CLOCK,
        bytes([now.year - 2000, now.month, now.day, now.hour, now.minute, now.second]),
    )


def is_ack(frame: bytes) -> bool:
    """Return True if frame is the monitor's confirmation of a "set" command."""
    return len(frame) == HEADER_LENGTH + 2 and frame[HEADER_LENGTH] == ACK


class FrameAssembler:
    """Collect notification chunks until one complete, valid frame arrived."""

    def __init__(self) -> None:
        """Initialize the assembler."""
        self._buffer = bytearray()

    def reset(self) -> None:
        """Drop everything received so far."""
        self._buffer.clear()

    def feed(self, chunk: bytes) -> bytes | None:
        """Add a chunk. Return the frame once it is complete, else None."""
        if not self._buffer and (not chunk or chunk[0] != FRAME_START):
            # A frame always starts with 0x4D; anything else is stray data.
            return None
        self._buffer.extend(chunk)
        if len(self._buffer) < HEADER_LENGTH:
            return None
        total = HEADER_LENGTH + ((self._buffer[2] << 8) | self._buffer[3])
        if len(self._buffer) < total:
            return None
        frame = bytes(self._buffer[:total])
        self._buffer.clear()
        if checksum(frame[:-1]) != frame[-1]:
            raise ProtocolError(
                f"checksum mismatch: computed {checksum(frame[:-1]):02X}, "
                f"received {frame[-1]:02X}"
            )
        return frame


@dataclass(frozen=True, slots=True)
class Measurement:
    """One blood pressure reading stored in the monitor."""

    systolic: int
    diastolic: int
    pulse: int
    # Local time of the monitor's clock, without time zone.
    measured_at: datetime
    # Bit 7 of the last record byte; meaning unknown.
    flag: bool = False


@dataclass(frozen=True, slots=True)
class MeasurementsResponse:
    """Decoded answer to the "get measurements" command."""

    # Number of stored measurements as reported in the header.
    reported_count: int
    # Valid measurements, oldest first.
    measurements: list[Measurement]
    # Records that could not be decoded (impossible date or values).
    invalid_records: int


def _parse_record(record: bytes) -> Measurement | None:
    systolic, diastolic, pulse, b3, b4, minute_byte, b6 = record
    day = b3 & 0x1F
    hour = b4 & 0x1F
    month = ((b4 >> 6) << 2) | (b3 >> 6)
    minute = minute_byte & 0x3F
    year = 2000 + (b6 & 0x7F)
    if not systolic or not diastolic or not pulse or diastolic >= systolic:
        return None
    try:
        measured_at = datetime(year, month, day, hour, minute)
    except ValueError:
        return None
    return Measurement(systolic, diastolic, pulse, measured_at, bool(b6 & 0x80))


def parse_measurements(frame: bytes) -> MeasurementsResponse:
    """Decode a complete, checksum-verified "get measurements" answer."""
    if len(frame) < RECORDS_OFFSET + 1 or frame[0] != FRAME_START:
        raise ProtocolError(f"unexpected answer of {len(frame)} bytes")
    reported = frame[COUNT_OFFSET]
    available = (len(frame) - RECORDS_OFFSET - 1) // RECORD_LENGTH
    measurements: list[Measurement] = []
    invalid = 0
    for index in range(available):
        start = RECORDS_OFFSET + index * RECORD_LENGTH
        measurement = _parse_record(frame[start : start + RECORD_LENGTH])
        if measurement is None:
            invalid += 1
        else:
            measurements.append(measurement)
    return MeasurementsResponse(reported, measurements, invalid)
