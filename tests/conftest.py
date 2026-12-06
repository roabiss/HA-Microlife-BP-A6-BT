"""Shared test helpers.

The frames used in the tests are generated; they are not real readings.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

pytest_plugins = "pytest_homeassistant_custom_component"

ADDRESS = "18:7A:93:00:00:01"


def encode_record(
    systolic: int, diastolic: int, pulse: int, when: datetime, flag: bool = False
) -> bytes:
    """Encode one reading the way the BP A6 BT stores it."""
    b3 = ((when.month & 0x03) << 6) | when.day
    b4 = ((when.month >> 2) << 6) | when.hour
    b6 = (when.year - 2000) | (0x80 if flag else 0)
    return bytes([systolic, diastolic, pulse, b3, b4, when.minute, b6])


def build_frame(readings: Iterable[tuple[int, int, int, datetime]]) -> bytes:
    """Build a complete "get measurements" answer."""
    records = b"".join(encode_record(*reading) for reading in readings)
    count = len(records) // 7
    body = bytes([0x00, 0x00, 0x01, count, 0x01, 0x01]) + bytes(23) + records
    length = len(body) + 1
    frame = bytes([0x4D, 0x31, length >> 8, length & 0xFF]) + body
    return frame + bytes([sum(frame) & 0xFF])


def chunked(frame: bytes, size: int = 20) -> list[bytes]:
    """Split a frame into notification-sized chunks."""
    return [frame[i : i + size] for i in range(0, len(frame), size)]
