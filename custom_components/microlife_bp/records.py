"""Stored readings."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.util import dt as dt_util

from .protocol import Measurement

# A stored reading: {"t": ISO local time, "s": int, "d": int, "p": int,
#                    "f": bool, "person": str | None}
type Record = dict[str, Any]


def record_key(record: Record) -> tuple[str, int, int, int]:
    """Identify a reading by its time and values.

    The monitor overwrites its oldest readings when the memory is full, so the
    position in its list cannot be used.
    """
    return (record["t"], record["s"], record["d"], record["p"])


def record_time(record: Record) -> datetime:
    """Return the time of a reading as an aware datetime.

    The monitor's clock has no time zone; it is taken to be in the time zone
    Home Assistant is configured for.
    """
    naive = datetime.fromisoformat(record["t"])
    return naive.replace(tzinfo=dt_util.get_default_time_zone())


def to_record(measurement: Measurement, person: str | None) -> Record:
    """Convert a decoded measurement into a stored reading."""
    return {
        "t": measurement.measured_at.isoformat(timespec="minutes"),
        "s": measurement.systolic,
        "d": measurement.diastolic,
        "p": measurement.pulse,
        "f": measurement.flag,
        "person": person,
    }
