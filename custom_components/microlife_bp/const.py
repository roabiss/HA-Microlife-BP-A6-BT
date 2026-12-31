"""Constants for the Microlife Blood Pressure integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "microlife_bp"

MANUFACTURER: Final = "Microlife"
MODEL: Final = "BP A6 BT"

LOCAL_NAME: Final = "A6 BT"
SERVICE_UUID: Final = "0000fff0-0000-1000-8000-00805f9b34fb"
NOTIFY_UUID: Final = "0000fff1-0000-1000-8000-00805f9b34fb"
WRITE_UUID: Final = "0000fff2-0000-1000-8000-00805f9b34fb"

CONF_PERSONS: Final = "persons"
# Optional link from a person's name to a Home Assistant person entity.
CONF_PERSON_ENTITIES: Final = "person_entities"
# When set, only administrators can move measurements between persons.
CONF_ADMIN_ONLY_MOVE: Final = "admin_only_move"

# Option value of the person selectors meaning "nobody".
UNASSIGNED: Final = "unassigned"

EVENT_MEASUREMENT: Final = "microlife_bp_measurement"

# While the monitor keeps advertising after a reading, read it again at most
# this often (seconds). A new reading taken in the meantime is picked up then.
RESYNC_INTERVAL: Final = 90.0
# Wait this long (seconds) after a failed attempt before trying again.
RETRY_BACKOFF: Final = 10.0
# Maximum time (seconds) to wait for the complete answer after the command.
RESPONSE_TIMEOUT: Final = 30.0

# Maximum time (seconds) to wait for the confirmation of a "set" command.
ACK_TIMEOUT: Final = 10.0

# Readings kept in the integration's own storage (the monitor keeps 99).
MAX_STORED: Final = 5000
# Readings listed in the attributes of the "last measurement" sensor.
RECENT_COUNT: Final = 10
# Readings offered when moving readings to another person from the UI.
HISTORY_CHOICES: Final = 300

METRICS: Final = ("systolic", "diastolic", "pulse")

# A reading dated later than this after the present means the monitor's clock
# is wrong.
CLOCK_TOLERANCE: Final = timedelta(minutes=15)

# Names the dashboard card uses for "everyone" and "nobody".
RESERVED_PERSONS: Final = frozenset({"__all__", "__none__"})
