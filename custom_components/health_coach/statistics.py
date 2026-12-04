"""Rolling baselines read from Home Assistant's long-term statistics."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)

Rows = Iterable[Mapping[str, Any]]


def summarise_mean(rows: Rows) -> float | None:
    """Return the average of the rows' 'mean' values, ignoring gaps."""
    values = [row["mean"] for row in rows if row.get("mean") is not None]
    if not values:
        return None
    return sum(values) / len(values)


def summarise_peak(rows: Rows) -> float | None:
    """Return the highest 'state' value in the rows (a daily running total)."""
    values = [row["state"] for row in rows if row.get("state") is not None]
    if not values:
        return None
    return max(values)


async def _fetch(
    hass: HomeAssistant,
    start: datetime,
    end: datetime,
    entity_ids: set[str],
    period: str,
    types: set[str],
) -> dict[str, list[Mapping[str, Any]]]:
    """Fetch statistics through the recorder's own executor."""
    if "recorder" not in hass.config.components:
        return {}
    try:
        return await get_instance(hass).async_add_executor_job(
            statistics_during_period,
            hass,
            start,
            end,
            entity_ids,
            period,
            None,
            types,
        )
    except Exception:
        _LOGGER.debug("Could not read statistics for %s", entity_ids, exc_info=True)
        return {}


async def async_mean_baselines(
    hass: HomeAssistant, entity_ids: Mapping[str, str], days: int
) -> dict[str, float | None]:
    """Return the mean of daily means over the last ``days`` days.

    ``entity_ids`` maps a caller key to an entity id. Keys whose entity has no
    statistics (new sensor, or a sensor without a mean) map to None.
    """
    result: dict[str, float | None] = dict.fromkeys(entity_ids)
    if not entity_ids:
        return result
    end = dt_util.utcnow()
    start = end - timedelta(days=days)
    stats = await _fetch(hass, start, end, set(entity_ids.values()), "day", {"mean"})
    for key, entity_id in entity_ids.items():
        result[key] = summarise_mean(stats.get(entity_id, []))
    return result


async def async_previous_day_peak(hass: HomeAssistant, entity_id: str) -> float | None:
    """Return the highest running total seen in the last 24 hours.

    Daily totals (steps, exercise minutes) reset at midnight. Reading the peak
    over the last 24 hours lets a morning review still see yesterday's total.
    """
    end = dt_util.utcnow()
    start = end - timedelta(hours=24)
    stats = await _fetch(hass, start, end, {entity_id}, "hour", {"state"})
    return summarise_peak(stats.get(entity_id, []))


async def async_history_days(hass: HomeAssistant, entity_id: str, days: int = 60) -> int:
    """Return how many of the last ``days`` days have statistics for ``entity_id``.

    This is how long the data has really been collected, which can be much
    longer than the time since this integration was installed.
    """
    end = dt_util.utcnow()
    start = end - timedelta(days=days)
    stats = await _fetch(hass, start, end, {entity_id}, "day", {"mean"})
    return sum(1 for row in stats.get(entity_id, []) if row.get("mean") is not None)
