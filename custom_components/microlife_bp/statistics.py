"""Import the readings into Home Assistant's long-term statistics.

The readings are written as *external* statistics (``microlife_bp:...``), one
series per value and per person. External statistics belong to the integration
alone, so the real time of each reading can be used and a series can be
rebuilt at any moment. They are hourly: readings taken within the same hour
show up as mean, minimum and maximum of that hour.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.core import callback
from homeassistant.util import slugify

from .const import DOMAIN, METRICS
from .records import record_time

if TYPE_CHECKING:
    from .device import MicrolifeDevice

_FIELD = {"systolic": "s", "diastolic": "d", "pulse": "p"}
_UNIT = {"systolic": "mmHg", "diastolic": "mmHg", "pulse": "bpm"}
_UNIT_CLASS = {"systolic": "pressure", "diastolic": "pressure", "pulse": None}
_LABEL = {
    "en": {"systolic": "Systolic", "diastolic": "Diastolic", "pulse": "Pulse"},
    "ro": {"systolic": "Sistolică", "diastolic": "Diastolică", "pulse": "Puls"},
}


def statistic_id(device: MicrolifeDevice, metric: str, person: str | None) -> str:
    """Return the id of the statistics series of one value."""
    parts = [slugify(device.address)]
    if person is not None:
        parts.append(slugify(person))
    parts.append(metric)
    return f"{DOMAIN}:{'_'.join(parts)}"


def _hour(record: dict[str, Any]) -> datetime:
    return record_time(record).replace(minute=0, second=0, microsecond=0)


@callback
def async_update_statistics(
    device: MicrolifeDevice,
    *,
    person: str | None,
    changed: list[dict[str, Any]] | None = None,
    rebuild: bool = False,
) -> None:
    """Write the statistics of the common series or of one person.

    With ``changed`` only the hours of those readings are written again; with
    ``rebuild`` the series is cleared and written from scratch.
    """
    hass = device.hass
    if "recorder" not in hass.config.components:
        return

    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.models import (
        StatisticData,
        StatisticMeanType,
        StatisticMetaData,
    )
    from homeassistant.components.recorder.statistics import (
        async_add_external_statistics,
    )

    records = [
        record
        for record in device.records
        if person is None or record.get("person") == person
    ]
    hours: set[datetime] | None = None
    if not rebuild and changed is not None:
        hours = {_hour(record) for record in changed}

    by_hour: dict[datetime, list[dict[str, Any]]] = {}
    for record in records:
        hour = _hour(record)
        if hours is None or hour in hours:
            by_hour.setdefault(hour, []).append(record)

    labels = _LABEL.get(hass.config.language, _LABEL["en"])
    if rebuild:
        get_instance(hass).async_clear_statistics(
            [statistic_id(device, metric, person) for metric in METRICS]
        )
    if not by_hour:
        return

    for metric in METRICS:
        field = _FIELD[metric]
        name = " ".join(part for part in (device.name, person, labels[metric]) if part)
        metadata = StatisticMetaData(
            mean_type=StatisticMeanType.ARITHMETIC,
            has_sum=False,
            name=name,
            source=DOMAIN,
            statistic_id=statistic_id(device, metric, person),
            unit_class=_UNIT_CLASS[metric],
            unit_of_measurement=_UNIT[metric],
        )
        statistics = []
        for hour in sorted(by_hour):
            values = [record[field] for record in by_hour[hour]]
            statistics.append(
                StatisticData(
                    start=hour,
                    mean=sum(values) / len(values),
                    min=min(values),
                    max=max(values),
                )
            )
        async_add_external_statistics(hass, metadata, statistics)


@callback
def async_clear_statistics(device: MicrolifeDevice, person: str) -> None:
    """Delete the statistics series of a person that no longer exists."""
    hass = device.hass
    if "recorder" not in hass.config.components:
        return

    from homeassistant.components.recorder import get_instance

    get_instance(hass).async_clear_statistics(
        [statistic_id(device, metric, person) for metric in METRICS]
    )
