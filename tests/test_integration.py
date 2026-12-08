"""Tests for setup, the service, the sensors, scheduling, units and fallbacks."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant, ServiceCall, State, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_mock_service,
    mock_restore_cache,
)

from custom_components.health_coach.const import DOMAIN, EVENT_REVIEW

from .conftest import ENTRY_DATA, SLEEP

LATEST = "sensor.health_coach_latest_review"
SLEEP_REPORT = "sensor.health_coach_sleep_report"
DAY_REPORT = "sensor.health_coach_day_report"
WEEKLY_REPORT = "sensor.health_coach_weekly_report"
BODY_LINE = (
    "Weight 78.7 kg (-0.5 vs 7-day avg 79.2) · Body fat 22.9% · Lean mass 60.8 kg · BMI 23.8"
)


async def _generate(hass: HomeAssistant, **data: Any) -> dict[str, Any]:
    return await hass.services.async_call(
        DOMAIN, "generate_review", data, blocking=True, return_response=True
    )


def _at(hour: int, minute: int, weekday: int | None = None) -> datetime:
    """Return a local datetime today at hour:minute (or on the next given weekday)."""
    moment = dt_util.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
    while weekday is not None and moment.weekday() != weekday:
        moment += timedelta(days=1)
    return moment


def _slot(registered: list[dict[str, Any]], hour: int, minute: int) -> dict[str, Any]:
    matches = [r for r in registered if r["hour"] == hour and r["minute"] == minute]
    assert matches, f"nothing registered for {hour:02d}:{minute:02d}"
    return matches[-1]


# -- setup ------------------------------------------------------------------


async def test_setup_and_unload(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The entry loads, registers the service and four report sensors, then unloads."""
    assert loaded.state is ConfigEntryState.LOADED
    assert hass.services.has_service(DOMAIN, "generate_review")
    for entity_id in (LATEST, SLEEP_REPORT, DAY_REPORT, WEEKLY_REPORT):
        assert hass.states.get(entity_id).state == STATE_UNKNOWN
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert loaded.state is ConfigEntryState.NOT_LOADED


async def test_migration_from_version_1(
    hass: HomeAssistant, sensors: None, baselines: None
) -> None:
    """The version 0.1 daily review becomes the sleep report; the day report stays off."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=dict(ENTRY_DATA),
        unique_id=SLEEP,
        version=1,
        options={
            "daily_enabled": False,
            "daily_time": "08:30:00",
            "weekly_day": "fri",
            "send_notification": False,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.version == 2
    assert entry.options["sleep_enabled"] is False
    assert entry.options["day_enabled"] is False
    assert entry.options["weekly_day"] == "fri"
    assert "daily_enabled" not in entry.options
    assert "daily_time" not in entry.options
    await hass.config_entries.async_unload(entry.entry_id)


async def test_future_entry_versions_are_refused(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data=dict(ENTRY_DATA), version=3)
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.MIGRATION_ERROR


# -- the service ----------------------------------------------------------------


async def test_dry_run_does_not_call_the_model(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
) -> None:
    result = await _generate(hass, dry_run=True)
    assert "text" not in result
    assert result["kind"] == "sleep"
    assert result["ai_configured"] is True
    assert result["body_line"] == BODY_LINE
    assert "ASSESSMENT" in result["prompt"]
    assert any("Deep sleep: 6 min" in line for line in result["assessment"])
    assert "deep_sleep_very_low" in result["flags"]
    assert ai_calls == []
    assert notify_calls == []
    assert hass.states.get(LATEST).state == STATE_UNKNOWN


async def test_sleep_report_end_to_end(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
) -> None:
    events = async_capture_events(hass, EVENT_REVIEW)
    result = await _generate(hass, kind="sleep")

    assert result["kind"] == "sleep"
    assert result["ai_used"] is True
    assert result["ai_error"] is None
    assert result["text"] == f"You slept well.\n\n{BODY_LINE}"
    assert len(ai_calls) == 1
    assert ai_calls[0].data["entity_id"] == "ai_task.test_model"
    assert ai_calls[0].data["task_name"] == "Health report"
    assert "morning review" in ai_calls[0].data["instructions"]
    assert "ELEVATED by 8 bpm" in ai_calls[0].data["instructions"]

    for entity_id in (LATEST, SLEEP_REPORT):
        state = hass.states.get(entity_id)
        assert state.state != STATE_UNKNOWN
        assert state.attributes["text"] == result["text"]
        assert state.attributes["kind"] == "sleep"
        assert state.attributes["ai_used"] is True
        assert "resting_hr_elevated" in state.attributes["flags"]
        assert state.attributes["device_class"] == "timestamp"
    assert hass.states.get(DAY_REPORT).state == STATE_UNKNOWN

    assert len(events) == 1
    assert events[0].data["kind"] == "sleep"
    sent = notify_calls[0].data
    assert sent["title"] == "Sleep report"
    assert sent["message"] == result["summary"]  # the phone gets the short form
    assert sent["message"].startswith("Sleep 7 h 27 · RHR 86 · HRV 29 · 78.7 kg\nCheck: ")
    assert len(sent["message"]) < 180


async def test_day_report_covers_the_whole_day(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
) -> None:
    result = await _generate(hass, kind="day")
    assert result["kind"] == "day"
    assert result["body_line"] == ""
    assert result["text"] == "You slept well."  # no appended body line
    prompt = ai_calls[0].data["instructions"]
    assert "end-of-day review of today's activity" in prompt
    assert "Steps today: 8200 = good; 126% of your usual 6500" in prompt
    assert "Exercise today: 6 min" in prompt
    assert "Distance today: 6.2 km" in prompt
    assert "Floors climbed today: 11" in prompt
    assert notify_calls[0].data["title"] == "Day report"
    assert hass.states.get(DAY_REPORT).attributes["kind"] == "day"
    assert hass.states.get(LATEST).attributes["kind"] == "day"
    assert hass.states.get(SLEEP_REPORT).state == STATE_UNKNOWN


async def test_weekly_report(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
) -> None:
    result = await _generate(hass, kind="weekly")
    assert result["kind"] == "weekly"
    assert "weekly review" in ai_calls[0].data["instructions"]
    assert notify_calls[0].data["title"] == "Weekly report"
    assert hass.states.get(WEEKLY_REPORT).attributes["kind"] == "weekly"


async def test_daily_is_still_accepted_as_the_sleep_report(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    assert (await _generate(hass, kind="daily", dry_run=True))["kind"] == "sleep"


async def test_unknown_kind_is_rejected(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    with pytest.raises(vol.Invalid):
        await _generate(hass, kind="monthly")


async def test_notify_override_and_settings(
    hass: HomeAssistant, loaded: MockConfigEntry, notify_calls: list[ServiceCall]
) -> None:
    await _generate(hass, notify=False)
    assert notify_calls == []
    hass.config_entries.async_update_entry(loaded, options={"send_notification": False})
    await hass.async_block_till_done()
    await _generate(hass)
    assert notify_calls == []
    await _generate(hass, notify=True)
    assert len(notify_calls) == 1


async def test_notification_link_and_tag(
    hass: HomeAssistant, loaded: MockConfigEntry, notify_calls: list[ServiceCall]
) -> None:
    hass.config_entries.async_update_entry(
        loaded, options={"notification_url": "/dashboard-health/today"}
    )
    await hass.async_block_till_done()
    await _generate(hass, kind="day")
    assert notify_calls[0].data["data"] == {
        "url": "/dashboard-health/today",
        "clickAction": "/dashboard-health/today",
        "tag": "health_coach_day",
    }


async def test_notify_failure_does_not_fail_the_report(
    hass: HomeAssistant, loaded: MockConfigEntry, caplog: pytest.LogCaptureFixture
) -> None:
    async def _boom(call: ServiceCall) -> None:
        raise HomeAssistantError("phone unreachable")

    hass.services.async_register("notify", "mobile_app_phone", _boom)
    with caplog.at_level(logging.WARNING):
        result = await _generate(hass)
    assert result["text"].startswith("You slept well.")
    assert "Could not send the report notification" in caplog.text


async def test_service_without_entry_raises(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, DOMAIN, {})
    with pytest.raises(ServiceValidationError, match="not set up"):
        await _generate(hass)


async def test_service_unknown_entry_id(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    with pytest.raises(ServiceValidationError, match="no loaded Health Coach"):
        await _generate(hass, config_entry_id="nope")


async def test_service_needs_entry_id_with_two_entries(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    second = MockConfigEntry(
        domain=DOMAIN,
        data={**ENTRY_DATA, "sleep_duration": "sensor.other_sleep"},
        unique_id="sensor.other_sleep",
        version=2,
    )
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError, match="Pass config_entry_id"):
        await _generate(hass)
    assert "prompt" in await _generate(hass, config_entry_id=second.entry_id, dry_run=True)
    await hass.config_entries.async_unload(second.entry_id)


# -- AI is optional ----------------------------------------------------------------


async def test_reports_work_without_an_ai_entity(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
) -> None:
    data = {k: v for k, v in ENTRY_DATA.items() if k != "ai_task_entity"}
    hass.config_entries.async_update_entry(loaded, data=data)
    assert (await _generate(hass, dry_run=True))["ai_configured"] is False
    result = await _generate(hass, kind="sleep")
    assert ai_calls == []
    assert result["ai_used"] is False
    assert result["ai_error"] is None
    assert "Sleep length: 7 h 27 min" in result["text"]
    assert "What to do:" in result["text"]
    assert "- Deep sleep was very low" in result["text"]
    assert result["text"].endswith("This is not medical advice.")
    assert BODY_LINE not in result["text"]  # the lines already contain the body numbers
    assert notify_calls[0].data["message"] == result["summary"]
    assert hass.states.get(SLEEP_REPORT).attributes["ai_used"] is False


async def test_ai_failure_falls_back_to_the_rule_based_report(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    notify_calls: list[ServiceCall],
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def _boom(call: ServiceCall) -> dict[str, Any]:
        raise HomeAssistantError("model offline")

    hass.services.async_register(
        "ai_task", "generate_data", _boom, supports_response=SupportsResponse.ONLY
    )
    with caplog.at_level(logging.WARNING):
        result = await _generate(hass, kind="day")
    assert result["ai_used"] is False
    assert "model offline" in result["ai_error"]
    assert "Steps today: 8200" in result["text"]
    assert "using the rule-based report" in caplog.text
    assert hass.states.get(DAY_REPORT).attributes["ai_error"] == result["ai_error"]
    assert notify_calls[0].data["message"] == result["summary"]


async def test_empty_ai_response_falls_back_too(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    hass.services.async_remove("ai_task", "generate_data")
    async_mock_service(
        hass,
        "ai_task",
        "generate_data",
        response={"data": "   "},
        supports_response=SupportsResponse.ONLY,
    )
    result = await _generate(hass)
    assert result["ai_used"] is False
    assert "empty" in result["ai_error"]
    assert "Sleep length" in result["text"]


# -- units: Apple Health, Android Health Connect, Google Health -------------------------


async def test_health_connect_style_units_are_converted(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """Weight in grams, distance in metres and sleep in hours, as Android reports them."""
    hass.states.async_set("sensor.test_weight", "77800", {"unit_of_measurement": "g"})
    hass.states.async_set("sensor.test_lean", "60800", {"unit_of_measurement": "g"})
    hass.states.async_set(SLEEP, "7.5", {"unit_of_measurement": "h"})
    hass.states.async_set("sensor.test_distance", "6200", {"unit_of_measurement": "m"})
    hass.states.async_set("sensor.test_hrv", "0.045", {"unit_of_measurement": "s"})
    sleep = await _generate(hass, dry_run=True)
    text = "\n".join(sleep["assessment"])
    assert "Sleep length: 7 h 30 min" in text
    assert "Weight: 77.8 kg" in text
    assert "lean mass 60.8 kg" in text
    assert "HRV: 45 ms" in text
    assert sleep["body_line"].startswith("Weight 77.8 kg")
    day = "\n".join((await _generate(hass, kind="day", dry_run=True))["assessment"])
    assert "Distance today: 6.2 km" in day


async def test_unrecognised_units_are_skipped(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    hass.states.async_set("sensor.test_rhr", "86", {"unit_of_measurement": "Hz"})
    text = "\n".join((await _generate(hass, dry_run=True))["assessment"])
    assert "Resting heart rate" not in text
    assert "Sleep length" in text


# -- choosing sensors ------------------------------------------------------------------


async def test_a_steps_only_setup_still_makes_a_day_report(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """Only the mapped sensors are used; the rest of the report is simply absent."""
    hass.config_entries.async_update_entry(
        loaded, options={"sensors": {"steps": "sensor.test_steps"}}
    )
    assert loaded.runtime_data.sensor_map == {"steps": "sensor.test_steps"}
    text = "\n".join((await _generate(hass, kind="day", dry_run=True))["assessment"])
    assert "Steps today: 8200" in text
    assert "Resting heart rate" not in text
    assert "Sleep length" not in text


# -- restoring ---------------------------------------------------------------------------


async def test_sensors_restore_the_last_reports(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    sensors: None,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
    baselines: None,
) -> None:
    """Reports survive a restart, including one written by version 0.1 (kind 'daily')."""
    generated = dt_util.utcnow().replace(microsecond=0) - timedelta(hours=3)
    mock_restore_cache(
        hass,
        [
            State(
                LATEST,
                generated.isoformat(),
                {"kind": "daily", "text": "Old text", "flags": ["rem_low"], "assessment": ["- x"]},
            ),
            State(
                DAY_REPORT,
                (generated - timedelta(hours=1)).isoformat(),
                {"kind": "day", "text": "Yesterday evening", "ai_used": False, "ai_error": "boom"},
            ),
            State(WEEKLY_REPORT, generated.isoformat(), {"kind": "sleep", "text": "wrong kind"}),
            State(SLEEP_REPORT, "garbage", {"kind": "sleep", "text": "bad time"}),
        ],
    )
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()

    latest = hass.states.get(LATEST)
    assert latest.attributes["text"] == "Old text"
    assert latest.attributes["kind"] == "sleep"  # 'daily' became 'sleep'
    assert dt_util.parse_datetime(latest.state) == generated
    assert hass.states.get(SLEEP_REPORT).attributes["text"] == "Old text"
    day = hass.states.get(DAY_REPORT)
    assert day.attributes["text"] == "Yesterday evening"
    assert day.attributes["ai_used"] is False
    assert day.attributes["ai_error"] == "boom"
    assert hass.states.get(WEEKLY_REPORT).state == STATE_UNKNOWN  # wrong kind ignored
    await hass.config_entries.async_unload(mock_entry.entry_id)


def test_days_tracked_counts_from_entry_creation() -> None:
    from custom_components.health_coach.manager import HealthCoachManager

    entry = MagicMock()
    entry.created_at = dt_util.utcnow() - timedelta(days=9, hours=1)
    manager = HealthCoachManager(MagicMock(), entry)
    assert manager.days_tracked == 10
    entry.created_at = dt_util.utcnow()
    assert manager.days_tracked == 1


async def test_history_comes_from_the_recorder_not_the_install_date(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    fresh = await _generate(hass, dry_run=True)
    assert "only 1 day(s)" in "\n".join(fresh["assessment"])
    with patch(
        "custom_components.health_coach.manager.async_history_days", AsyncMock(return_value=12)
    ):
        seasoned = await _generate(hass, dry_run=True)
    text = "\n".join(seasoned["assessment"])
    assert "Body history" not in text
    assert "12 day(s) of tracking" in text


async def test_history_falls_back_to_steps_without_a_sleep_sensor(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    hass.config_entries.async_update_entry(
        loaded, options={"sensors": {"steps": "sensor.test_steps"}}
    )
    seen: list[str] = []

    async def _history(hass_: HomeAssistant, entity_id: str) -> int:
        seen.append(entity_id)
        return 9

    with patch("custom_components.health_coach.manager.async_history_days", _history):
        text = "\n".join((await _generate(hass, kind="day", dry_run=True))["assessment"])
    assert seen == ["sensor.test_steps"]
    assert "9 day(s) of tracking" in text


# -- scheduling ---------------------------------------------------------------------------


async def test_schedules_are_registered_for_the_default_times(
    tracked: list[dict[str, Any]], loaded: MockConfigEntry
) -> None:
    """Sleep fallback 10:00, day 21:30 and weekly 18:00, all on second 0 local time."""
    assert len(tracked) == 3
    for hour, minute in ((10, 0), (21, 30), (18, 0)):
        assert _slot(tracked, hour, minute)["second"] == 0


async def test_sleep_report_is_written_after_waking_up(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    later: list[dict[str, Any]],
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
    freezer: Any,
) -> None:
    """New sleep data inside the window starts a short timer, then the report is written."""
    freezer.move_to(_at(7, 0))
    hass.states.async_set(SLEEP, "460", {"unit_of_measurement": "min"})
    await hass.async_block_till_done()
    assert len(later) == 1
    assert later[0]["delay"] == 600  # the default 10 minute wait
    assert ai_calls == []

    await later[0]["action"](dt_util.utcnow())
    assert len(ai_calls) == 1
    assert "morning review" in ai_calls[0].data["instructions"]
    assert notify_calls[0].data["title"] == "Sleep report"
    assert hass.states.get(SLEEP_REPORT).attributes["kind"] == "sleep"

    # Written once a day: later sleep updates and the fallback do nothing more.
    hass.states.async_set(SLEEP, "470", {"unit_of_measurement": "min"})
    await hass.async_block_till_done()
    assert len(later) == 1
    await _slot(tracked, 10, 0)["action"](_at(10, 0))
    assert len(ai_calls) == 1


async def test_a_new_sleep_update_restarts_the_wait(
    hass: HomeAssistant,
    later: list[dict[str, Any]],
    loaded: MockConfigEntry,
    freezer: Any,
) -> None:
    """Several syncs in a row reset the timer so the report sees the final numbers."""
    freezer.move_to(_at(6, 30))
    hass.states.async_set(SLEEP, "460", {"unit_of_measurement": "min"})
    await hass.async_block_till_done()
    hass.states.async_set(SLEEP, "465", {"unit_of_measurement": "min"})
    await hass.async_block_till_done()
    assert len(later) == 2
    later[0]["cancel"].assert_called_once()
    later[1]["cancel"].assert_not_called()


@pytest.mark.parametrize(
    ("hour", "state", "reason"),
    [
        (3, "460", "before the window opens"),
        (10, "460", "at the latest time the window is closed"),
        (13, "460", "after the window"),
        (7, "unavailable", "unavailable is not new data"),
        (7, "unknown", "unknown is not new data"),
    ],
)
async def test_sleep_updates_outside_the_window_or_without_data_do_nothing(
    hass: HomeAssistant,
    later: list[dict[str, Any]],
    loaded: MockConfigEntry,
    freezer: Any,
    hour: int,
    state: str,
    reason: str,
) -> None:
    freezer.move_to(_at(hour, 0))
    hass.states.async_set(SLEEP, state, {"unit_of_measurement": "min"})
    await hass.async_block_till_done()
    assert later == [], reason


async def test_attribute_only_sleep_updates_do_nothing(
    hass: HomeAssistant,
    later: list[dict[str, Any]],
    loaded: MockConfigEntry,
    freezer: Any,
) -> None:
    freezer.move_to(_at(7, 0))
    hass.states.async_set(SLEEP, "447", {"unit_of_measurement": "min", "extra": "changed"})
    await hass.async_block_till_done()
    assert later == []


async def test_sleep_wait_time_is_configurable(
    hass: HomeAssistant,
    later: list[dict[str, Any]],
    loaded: MockConfigEntry,
    freezer: Any,
) -> None:
    hass.config_entries.async_update_entry(loaded, options={"sleep_delay_minutes": 3})
    freezer.move_to(_at(7, 0))
    hass.states.async_set(SLEEP, "460", {"unit_of_measurement": "min"})
    await hass.async_block_till_done()
    assert later[0]["delay"] == 180


async def test_the_fallback_time_writes_the_sleep_report_if_none_came_earlier(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
) -> None:
    await _slot(tracked, 10, 0)["action"](_at(10, 0))
    assert len(ai_calls) == 1
    await _slot(tracked, 10, 0)["action"](_at(10, 0))  # same day again
    assert len(ai_calls) == 1


async def test_the_fallback_skips_without_sleep_data(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
) -> None:
    hass.states.async_set(SLEEP, "unavailable")
    await _slot(tracked, 10, 0)["action"](_at(10, 0))
    assert ai_calls == []


async def test_day_report_runs_in_the_evening_once(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
) -> None:
    await _slot(tracked, 21, 30)["action"](_at(21, 30))
    assert len(ai_calls) == 1
    assert "end-of-day review" in ai_calls[0].data["instructions"]
    assert notify_calls[0].data["title"] == "Day report"
    await _slot(tracked, 21, 30)["action"](_at(21, 30))
    assert len(ai_calls) == 1


async def test_day_report_skips_without_activity_data(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
) -> None:
    hass.states.async_set("sensor.test_steps", "unavailable")
    hass.states.async_set("sensor.test_exercise", "unavailable")
    await _slot(tracked, 21, 30)["action"](_at(21, 30))
    assert ai_calls == []


async def test_weekly_report_only_on_the_configured_day(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
) -> None:
    weekly = _slot(tracked, 18, 0)["action"]
    await weekly(_at(18, 0, weekday=0))  # Monday
    assert ai_calls == []
    await weekly(_at(18, 0, weekday=6))  # Sunday
    assert len(ai_calls) == 1
    assert "weekly review" in ai_calls[0].data["instructions"]


async def test_scheduled_report_survives_ai_failure_and_is_marked_done(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    notify_calls: list[ServiceCall],
) -> None:
    """A model failure falls back to the rule-based report, which still counts as done."""

    async def _boom(call: ServiceCall) -> dict[str, Any]:
        raise HomeAssistantError("model offline")

    hass.services.async_register(
        "ai_task", "generate_data", _boom, supports_response=SupportsResponse.ONLY
    )
    await _slot(tracked, 21, 30)["action"](_at(21, 30))
    assert len(notify_calls) == 1
    assert "8200 steps" in notify_calls[0].data["message"]
    await _slot(tracked, 21, 30)["action"](_at(21, 30))
    assert len(notify_calls) == 1


async def test_a_failing_build_is_logged_and_retried_later(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    manager = loaded.runtime_data
    with (
        patch.object(manager, "async_build", AsyncMock(side_effect=HomeAssistantError("bad"))),
        caplog.at_level(logging.WARNING),
    ):
        await _slot(tracked, 21, 30)["action"](_at(21, 30))
    assert "Scheduled day report failed" in caplog.text
    assert not manager.done_today("day")  # not marked, so it can run again


async def test_done_today_survives_a_reload(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
) -> None:
    """A restart must not repeat a report that was already written today."""
    await _slot(tracked, 21, 30)["action"](_at(21, 30))
    assert len(ai_calls) == 1
    assert await hass.config_entries.async_reload(loaded.entry_id)
    await hass.async_block_till_done()
    await _slot(tracked, 21, 30)["action"](_at(21, 30))
    assert len(ai_calls) == 1


async def test_options_move_and_disable_the_schedules(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
) -> None:
    async def _options(**overrides: Any) -> None:
        values: dict[str, Any] = {
            "sleep_enabled": True,
            "sleep_window_start": "05:00:00",
            "sleep_fallback_time": "10:00:00",
            "sleep_delay_minutes": 10,
            "day_enabled": True,
            "day_time": "21:30:00",
            "weekly_enabled": True,
            "weekly_day": "sun",
            "weekly_time": "18:00:00",
        }
        values.update(overrides)
        result = await hass.config_entries.options.async_init(loaded.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "reports"}
        )
        result = await hass.config_entries.options.async_configure(result["flow_id"], values)
        assert result["type"] == "create_entry"
        await hass.async_block_till_done()

    tracked.clear()
    await _options(day_time="22:15:00", sleep_fallback_time="11:30:00", weekly_time="19:45:00")
    assert len(tracked) == 3
    assert _slot(tracked, 22, 15)
    assert _slot(tracked, 11, 30)
    assert _slot(tracked, 19, 45)

    tracked.clear()
    await _options(sleep_enabled=False, day_enabled=False, weekly_enabled=False)
    assert tracked == []
    assert loaded.state is ConfigEntryState.LOADED


# -- notification length and notify entities -------------------------------------------


async def test_tapping_opens_the_report_when_no_link_is_set(
    hass: HomeAssistant, loaded: MockConfigEntry, notify_calls: list[ServiceCall]
) -> None:
    await _generate(hass, kind="sleep")
    data = notify_calls[0].data["data"]
    assert data["url"] == f"/?more-info-entity-id={SLEEP_REPORT}"
    assert data["clickAction"] == data["url"]  # Android


async def test_the_full_report_can_be_chosen_for_the_phone(
    hass: HomeAssistant, loaded: MockConfigEntry, notify_calls: list[ServiceCall]
) -> None:
    hass.config_entries.async_update_entry(loaded, options={"notification_style": "full"})
    result = await _generate(hass)
    assert notify_calls[0].data["message"] == result["text"]


async def test_other_notifiers_get_the_full_report_unless_summary_is_chosen(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    mail = async_mock_service(hass, "notify", "email_me")
    hass.config_entries.async_update_entry(loaded, options={"notify_action": "notify.email_me"})
    result = await _generate(hass)
    assert mail[0].data == {"title": "Sleep report", "message": result["text"]}
    hass.config_entries.async_update_entry(
        loaded, options={"notify_action": "notify.email_me", "notification_style": "summary"}
    )
    await _generate(hass)
    assert mail[1].data["message"] == result["summary"]


async def test_a_notify_entity_is_sent_to_with_send_message(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    hass.states.async_set("notify.my_email", "unknown")
    sent = async_mock_service(hass, "notify", "send_message")
    hass.config_entries.async_update_entry(loaded, options={"notify_action": "notify.my_email"})
    result = await _generate(hass)
    assert sent[0].data == {
        "entity_id": "notify.my_email",
        "title": "Sleep report",
        "message": result["text"],
    }


# -- blood pressure --------------------------------------------------------------------


def _map_pressure(
    hass: HomeAssistant, entry: MockConfigEntry, systolic: str, diastolic: str
) -> None:
    hass.states.async_set("sensor.test_sys", systolic, {"unit_of_measurement": "mmHg"})
    hass.states.async_set("sensor.test_dia", diastolic, {"unit_of_measurement": "mmHg"})
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            "systolic_blood_pressure": "sensor.test_sys",
            "diastolic_blood_pressure": "sensor.test_dia",
        },
    )


@pytest.mark.parametrize("kind", ["sleep", "day", "weekly"])
async def test_blood_pressure_is_in_every_report(
    hass: HomeAssistant, loaded: MockConfigEntry, kind: str
) -> None:
    _map_pressure(hass, loaded, "142", "88")
    result = await _generate(hass, kind=kind, dry_run=True)
    assert any("142/88 mmHg = HIGH" in line for line in result["assessment"])
    assert "bp_high" in result["flags"]
    assert "Because blood pressure is high" in result["prompt"] or "oxygen" in result["prompt"]


async def test_very_high_pressure_warning_does_not_depend_on_the_model(
    hass: HomeAssistant, loaded: MockConfigEntry, notify_calls: list[ServiceCall]
) -> None:
    _map_pressure(hass, loaded, "185", "95")
    result = await _generate(hass)
    assert result["text"].startswith("IMPORTANT: this blood pressure reading is very high")
    assert "You slept well." in result["text"]
    assert "blood pressure VERY HIGH" in notify_calls[0].data["message"]


async def test_one_number_alone_or_a_week_old_reading_is_left_out(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: Any
) -> None:
    _map_pressure(hass, loaded, "130", "80")
    hass.states.async_set("sensor.test_dia", "unavailable")
    text = "\n".join((await _generate(hass, dry_run=True))["assessment"])
    assert "Blood pressure" not in text
    _map_pressure(hass, loaded, "130", "80")
    assert "Blood pressure" in "\n".join((await _generate(hass, dry_run=True))["assessment"])
    freezer.tick(timedelta(days=8))
    assert "Blood pressure" not in "\n".join((await _generate(hass, dry_run=True))["assessment"])
