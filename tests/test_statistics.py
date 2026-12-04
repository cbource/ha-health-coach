"""Tests for the statistics helpers."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.health_coach import statistics as stats


def test_summarise_mean_ignores_gaps() -> None:
    rows = [{"mean": 70.0}, {"mean": None}, {"mean": 80.0}, {}]
    assert stats.summarise_mean(rows) == 75.0


def test_summarise_mean_empty() -> None:
    assert stats.summarise_mean([]) is None
    assert stats.summarise_mean([{"mean": None}]) is None


def test_summarise_peak() -> None:
    rows = [{"state": 5}, {"state": 46}, {"state": None}, {"state": 12}]
    assert stats.summarise_peak(rows) == 46
    assert stats.summarise_peak([]) is None


def test_summarise_daily_totals_excludes_today_and_takes_the_last_days() -> None:
    today = 1_000_000.0
    day = 86_400.0
    rows = [
        {"start": today - 8 * day, "change": 9000},  # too old for days=3
        {"start": today - 3 * day, "change": 6000},
        {"start": today - 2 * day, "change": 8000},
        {"start": today - 1 * day, "change": 10000},
        {"start": today, "change": 123},  # today's partial day: excluded
        {"start": today - 4 * day, "change": None},  # gap: ignored
    ]
    assert stats.summarise_daily_totals(rows, today, 3) == 8000
    assert stats.summarise_daily_totals(rows, today, 30) == pytest.approx(8250)


def test_summarise_daily_totals_accepts_datetimes_and_handles_nothing() -> None:
    before = datetime(2026, 12, 4, tzinfo=UTC).timestamp()
    rows = [{"start": datetime(2026, 12, 3, tzinfo=UTC), "change": 7000}]
    assert stats.summarise_daily_totals(rows, before, 7, min_days=1) == 7000
    assert stats.summarise_daily_totals([], before, 7) is None
    assert stats.summarise_daily_totals([{"change": 5}], before, 7) is None


def test_summarise_daily_totals_needs_enough_days_for_a_usual_day() -> None:
    today = 1_000_000.0
    day = 86_400.0
    two = [
        {"start": today - 2 * day, "change": 6000},
        {"start": today - 1 * day, "change": 8000},
    ]
    assert stats.summarise_daily_totals(two, today, 7) is None
    three = [{"start": today - 3 * day, "change": 7000}, *two]
    assert stats.summarise_daily_totals(three, today, 7) == 7000


async def test_fetch_without_recorder_returns_empty(hass: HomeAssistant) -> None:
    now = dt_util.utcnow()
    assert await stats._fetch(hass, now, now, {"sensor.x"}, "day", {"mean"}) == {}


async def test_fetch_swallows_recorder_errors(hass: HomeAssistant) -> None:
    hass.config.components.add("recorder")
    now = dt_util.utcnow()
    with patch.object(stats, "get_instance", side_effect=RuntimeError("boom")):
        assert await stats._fetch(hass, now, now, {"sensor.x"}, "day", {"mean"}) == {}


async def test_mean_baselines_queries_each_sensor_with_its_own_units(
    hass: HomeAssistant,
) -> None:
    """HRV (ms) and sleep (min) are both durations, so they need separate queries."""

    async def fake(hass_, start, end, ids, period, types, units=None):
        (entity,) = ids
        return {entity: [{"mean": {"sensor.hr": 60.0, "sensor.w": 78.0}.get(entity)}]}

    with patch.object(stats, "_fetch", AsyncMock(side_effect=fake)) as fetch:
        result = await stats.async_mean_baselines(
            hass,
            {"rhr": "sensor.hr", "weight": "sensor.w", "gap": "sensor.gap"},
            7,
            {"weight": {"mass": "kg"}},
        )
    assert result == {"rhr": 60.0, "weight": 78.0, "gap": None}
    calls = {call.args[3].copy().pop(): call.args[6:] for call in fetch.await_args_list}
    assert calls["sensor.w"] == ({"mass": "kg"},)
    assert calls["sensor.hr"] == (None,)
    assert all(call.args[4] == "day" and call.args[5] == {"mean"} for call in fetch.await_args_list)


async def test_mean_baselines_empty_mapping(hass: HomeAssistant) -> None:
    with patch.object(stats, "_fetch", AsyncMock()) as fetch:
        assert await stats.async_mean_baselines(hass, {}, 7) == {}
    fetch.assert_not_awaited()


async def test_daily_total_typical(hass: HomeAssistant) -> None:
    today = dt_util.start_of_local_day().timestamp()
    day = 86_400.0
    fake = {
        "sensor.steps": [
            {"start": today - 3 * day, "change": 7000},
            {"start": today - 2 * day, "change": 6000},
            {"start": today - 1 * day, "change": 8000},
            {"start": today, "change": 500},
        ]
    }
    with patch.object(stats, "_fetch", AsyncMock(return_value=fake)) as fetch:
        assert await stats.async_daily_total_typical(hass, "sensor.steps", 7) == 7000
    assert fetch.await_args.args[4] == "day"
    assert fetch.await_args.args[5] == {"change"}


async def test_daily_total_typical_without_data(hass: HomeAssistant) -> None:
    with patch.object(stats, "_fetch", AsyncMock(return_value={})):
        assert await stats.async_daily_total_typical(hass, "sensor.steps") is None


async def test_previous_day_peak(hass: HomeAssistant) -> None:
    fake = {"sensor.ex": [{"state": 3}, {"state": 46}, {"state": 12}]}
    with patch.object(stats, "_fetch", AsyncMock(return_value=fake)) as fetch:
        assert await stats.async_previous_day_peak(hass, "sensor.ex", {"duration": "min"}) == 46
    assert fetch.await_args.args[4] == "hour"
    assert fetch.await_args.args[5] == {"state"}
    assert fetch.await_args.args[6] == {"duration": "min"}


async def test_previous_day_peak_no_data(hass: HomeAssistant) -> None:
    with patch.object(stats, "_fetch", AsyncMock(return_value={})):
        assert await stats.async_previous_day_peak(hass, "sensor.ex") is None


async def test_history_days_counts_days_with_data(hass: HomeAssistant) -> None:
    fake = {"sensor.s": [{"mean": 400.0}, {"mean": None}, {"mean": 450.0}, {"mean": 0.0}]}
    with patch.object(stats, "_fetch", AsyncMock(return_value=fake)) as fetch:
        assert await stats.async_history_days(hass, "sensor.s") == 3
    assert fetch.await_args.args[4] == "day"


async def test_history_days_without_statistics(hass: HomeAssistant) -> None:
    with patch.object(stats, "_fetch", AsyncMock(return_value={})):
        assert await stats.async_history_days(hass, "sensor.s") == 0
