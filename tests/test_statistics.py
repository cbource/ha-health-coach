"""Tests for the statistics helpers."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant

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


async def test_fetch_without_recorder_returns_empty(hass: HomeAssistant) -> None:
    from homeassistant.util import dt as dt_util

    now = dt_util.utcnow()
    assert await stats._fetch(hass, now, now, {"sensor.x"}, "day", {"mean"}) == {}


async def test_mean_baselines_maps_keys(hass: HomeAssistant) -> None:
    fake = {
        "sensor.hr": [{"mean": 60.0}, {"mean": 70.0}],
        "sensor.hrv": [],
    }
    with patch.object(stats, "_fetch", AsyncMock(return_value=fake)) as fetch:
        result = await stats.async_mean_baselines(
            hass, {"rhr": "sensor.hr", "hrv": "sensor.hrv", "weight": "sensor.w"}, 7
        )
    assert result == {"rhr": 65.0, "hrv": None, "weight": None}
    args = fetch.await_args.args
    assert args[3] == {"sensor.hr", "sensor.hrv", "sensor.w"}
    assert args[4] == "day"
    assert args[5] == {"mean"}


async def test_mean_baselines_empty_mapping(hass: HomeAssistant) -> None:
    with patch.object(stats, "_fetch", AsyncMock()) as fetch:
        assert await stats.async_mean_baselines(hass, {}, 7) == {}
    fetch.assert_not_awaited()


async def test_previous_day_peak(hass: HomeAssistant) -> None:
    fake = {"sensor.ex": [{"state": 3}, {"state": 46}, {"state": 12}]}
    with patch.object(stats, "_fetch", AsyncMock(return_value=fake)) as fetch:
        assert await stats.async_previous_day_peak(hass, "sensor.ex") == 46
    assert fetch.await_args.args[4] == "hour"
    assert fetch.await_args.args[5] == {"state"}


async def test_previous_day_peak_no_data(hass: HomeAssistant) -> None:
    with patch.object(stats, "_fetch", AsyncMock(return_value={})):
        assert await stats.async_previous_day_peak(hass, "sensor.ex") is None


@pytest.mark.parametrize("loaded", [True])
async def test_fetch_swallows_recorder_errors(hass: HomeAssistant, loaded: bool) -> None:
    from homeassistant.util import dt as dt_util

    hass.config.components.add("recorder")
    now = dt_util.utcnow()
    with patch.object(stats, "get_instance", side_effect=RuntimeError("boom")):
        assert await stats._fetch(hass, now, now, {"sensor.x"}, "day", {"mean"}) == {}


async def test_history_days_counts_days_with_data(hass: HomeAssistant) -> None:
    fake = {"sensor.s": [{"mean": 400.0}, {"mean": None}, {"mean": 450.0}, {"mean": 0.0}]}
    with patch.object(stats, "_fetch", AsyncMock(return_value=fake)) as fetch:
        assert await stats.async_history_days(hass, "sensor.s") == 3
    assert fetch.await_args.args[4] == "day"


async def test_history_days_without_statistics(hass: HomeAssistant) -> None:
    with patch.object(stats, "_fetch", AsyncMock(return_value={})):
        assert await stats.async_history_days(hass, "sensor.s") == 0
