"""Tests for setup, the service, the sensor, scheduling and notifications."""

from __future__ import annotations

import logging
from collections.abc import Callable, Generator
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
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

SENSOR = "sensor.health_coach_latest_review"
BODY_LINE = (
    "Weight 78.7 kg (-0.5 vs 7-day avg 79.2) · Body fat 22.9% · Lean mass 60.8 kg · BMI 23.8"
)


async def _generate(hass: HomeAssistant, **data: Any) -> dict[str, Any]:
    return await hass.services.async_call(
        DOMAIN, "generate_review", data, blocking=True, return_response=True
    )


async def test_setup_and_unload(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The entry loads, registers the service and the sensor, then unloads."""
    assert loaded.state is ConfigEntryState.LOADED
    assert hass.services.has_service(DOMAIN, "generate_review")
    assert hass.states.get(SENSOR).state == STATE_UNKNOWN
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert loaded.state is ConfigEntryState.NOT_LOADED


async def test_dry_run_does_not_call_the_model(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
) -> None:
    """A dry run returns the assessment and prompt and sends nothing."""
    result = await _generate(hass, dry_run=True)
    assert "text" not in result
    assert result["body_line"] == BODY_LINE
    assert "ASSESSMENT" in result["prompt"]
    assert any("Deep sleep: 6 min" in line for line in result["assessment"])
    assert "deep_sleep_very_low" in result["flags"]
    assert any("46 min" in line for line in result["assessment"])
    assert ai_calls == []
    assert notify_calls == []
    assert hass.states.get(SENSOR).state == STATE_UNKNOWN


async def test_generate_review_end_to_end(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
) -> None:
    """The review is stored, announced and sent as a notification."""
    events = async_capture_events(hass, EVENT_REVIEW)
    result = await _generate(hass)

    assert result["kind"] == "daily"
    assert result["text"] == f"You slept well.\n\n{BODY_LINE}"
    assert len(ai_calls) == 1
    assert ai_calls[0].data["entity_id"] == "ai_task.test_model"
    assert ai_calls[0].data["task_name"] == "Health review"
    assert "morning review" in ai_calls[0].data["instructions"]
    assert "ELEVATED by 8 bpm" in ai_calls[0].data["instructions"]

    state = hass.states.get(SENSOR)
    assert state.state != STATE_UNKNOWN
    assert state.attributes["text"] == result["text"]
    assert state.attributes["kind"] == "daily"
    assert state.attributes["body_line"] == BODY_LINE
    assert "resting_hr_elevated" in state.attributes["flags"]
    assert state.attributes["device_class"] == "timestamp"

    assert len(events) == 1
    assert events[0].data["text"] == result["text"]

    assert len(notify_calls) == 1
    assert notify_calls[0].data == {
        "title": "Morning health review",
        "message": result["text"],
    }


async def test_weekly_review_title_and_prompt(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
) -> None:
    """The weekly review uses the weekly wording."""
    result = await _generate(hass, kind="weekly")
    assert result["kind"] == "weekly"
    assert "weekly review" in ai_calls[0].data["instructions"]
    assert notify_calls[0].data["title"] == "Weekly health review"


async def test_notify_override_false(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    notify_calls: list[ServiceCall],
) -> None:
    """notify: false skips the notification."""
    await _generate(hass, notify=False)
    assert notify_calls == []


async def test_notification_setting_off(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    notify_calls: list[ServiceCall],
) -> None:
    """send_notification: false in the options skips the notification."""
    hass.config_entries.async_update_entry(loaded, options={"send_notification": False})
    await hass.async_block_till_done()
    await _generate(hass)
    assert notify_calls == []
    await _generate(hass, notify=True)
    assert len(notify_calls) == 1


async def test_notification_link_is_added(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    notify_calls: list[ServiceCall],
) -> None:
    """A configured link is passed to the notification."""
    hass.config_entries.async_update_entry(
        loaded, options={"notification_url": "/dashboard-health/today"}
    )
    await hass.async_block_till_done()
    await _generate(hass)
    assert notify_calls[0].data["data"] == {
        "url": "/dashboard-health/today",
        "tag": DOMAIN,
    }


async def test_no_notify_action_configured(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    sensors: None,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
    baselines: None,
) -> None:
    """Without a notify action only the sensor is updated."""
    data = {k: v for k, v in ENTRY_DATA.items() if k != "notify_action"}
    hass.config_entries.async_update_entry(mock_entry, data=data)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    await _generate(hass)
    assert notify_calls == []
    assert hass.states.get(SENSOR).attributes["kind"] == "daily"
    await hass.config_entries.async_unload(mock_entry.entry_id)


async def test_notify_failure_does_not_fail_the_review(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failing notify action is logged but the review still succeeds."""

    async def _boom(call: ServiceCall) -> None:
        raise HomeAssistantError("phone unreachable")

    hass.services.async_register("notify", "mobile_app_phone", _boom)
    with caplog.at_level(logging.WARNING):
        result = await _generate(hass)
    assert result["text"].startswith("You slept well.")
    assert "Could not send the review notification" in caplog.text


async def test_ai_task_failure_raises(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """A failing AI Task call surfaces as a Home Assistant error."""

    async def _boom(call: ServiceCall) -> dict[str, Any]:
        raise HomeAssistantError("model offline")

    hass.services.async_register(
        "ai_task", "generate_data", _boom, supports_response=SupportsResponse.ONLY
    )
    with pytest.raises(HomeAssistantError, match="model offline"):
        await _generate(hass)
    assert hass.states.get(SENSOR).state == STATE_UNKNOWN


async def test_empty_ai_response_raises(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """An empty answer is an error, not a blank review."""
    hass.services.async_remove("ai_task", "generate_data")
    async_mock_service(
        hass,
        "ai_task",
        "generate_data",
        response={"data": "   "},
        supports_response=SupportsResponse.ONLY,
    )
    with pytest.raises(HomeAssistantError, match="empty review"):
        await _generate(hass)


async def test_service_without_entry_raises(hass: HomeAssistant) -> None:
    """The service reports a clear error when nothing is set up."""
    assert await async_setup_component(hass, DOMAIN, {})
    with pytest.raises(ServiceValidationError, match="not set up"):
        await _generate(hass)


async def test_service_unknown_entry_id(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """An unknown config_entry_id is rejected."""
    with pytest.raises(ServiceValidationError, match="no loaded Health Coach"):
        await _generate(hass, config_entry_id="nope")


async def test_service_needs_entry_id_with_two_entries(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
) -> None:
    """With two entries the caller must say which one."""
    second = MockConfigEntry(
        domain=DOMAIN,
        data={**ENTRY_DATA, "sleep_duration": "sensor.other_sleep"},
        unique_id="sensor.other_sleep",
    )
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError, match="Pass config_entry_id"):
        await _generate(hass)
    result = await _generate(hass, config_entry_id=second.entry_id, dry_run=True)
    assert "prompt" in result

    await hass.config_entries.async_unload(second.entry_id)


async def test_sensor_restores_last_review(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    sensors: None,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
    baselines: None,
) -> None:
    """The latest review survives a restart."""
    generated = dt_util.utcnow().replace(microsecond=0) - timedelta(hours=3)
    mock_restore_cache(
        hass,
        [
            State(
                SENSOR,
                generated.isoformat(),
                {
                    "kind": "weekly",
                    "text": "Restored text",
                    "body_line": "Weight 80.0 kg",
                    "assessment": ["- Sleep length: 7 h 00 min"],
                    "flags": ["rem_low"],
                },
            )
        ],
    )
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(SENSOR)
    assert state.attributes["text"] == "Restored text"
    assert state.attributes["kind"] == "weekly"
    assert state.attributes["flags"] == ["rem_low"]
    assert dt_util.parse_datetime(state.state) == generated
    await hass.config_entries.async_unload(mock_entry.entry_id)


def test_days_tracked_counts_from_entry_creation() -> None:
    """The history length is the days since the entry was created."""
    from unittest.mock import MagicMock

    from custom_components.health_coach.manager import HealthCoachManager

    entry = MagicMock()
    entry.created_at = dt_util.utcnow() - timedelta(days=9, hours=1)
    manager = HealthCoachManager(MagicMock(), entry)
    assert manager.days_tracked == 10
    entry.created_at = dt_util.utcnow()
    assert manager.days_tracked == 1


@pytest.fixture
def tracked() -> Generator[list[dict[str, Any]]]:
    """Capture what the integration registers with async_track_time_change."""
    registered: list[dict[str, Any]] = []

    def _track(hass: HomeAssistant, action: Callable, **kwargs: Any) -> MagicMock:
        registered.append({"action": action, **kwargs})
        return MagicMock()

    with patch(
        "custom_components.health_coach.manager.async_track_time_change",
        side_effect=_track,
    ):
        yield registered


def _local(weekday: int, hour: int, minute: int) -> datetime:
    """Return a local datetime on the next given weekday at hour:minute."""
    moment = dt_util.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
    while moment.weekday() != weekday:
        moment += timedelta(days=1)
    return moment


def _slot(registered: list[dict[str, Any]], hour: int, minute: int) -> dict[str, Any]:
    matches = [r for r in registered if r["hour"] == hour and r["minute"] == minute]
    assert matches, f"nothing registered for {hour:02d}:{minute:02d}"
    return matches[-1]


async def test_schedules_are_registered_for_the_default_times(
    tracked: list[dict[str, Any]], loaded: MockConfigEntry
) -> None:
    """Daily at 08:30 and weekly at 18:00, both on second 0 local time."""
    assert len(tracked) == 2
    assert _slot(tracked, 8, 30)["second"] == 0
    assert _slot(tracked, 18, 0)["second"] == 0


async def test_daily_schedule_generates_a_review(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
) -> None:
    """When the daily trigger fires a morning review is written and sent."""
    await _slot(tracked, 8, 30)["action"](_local(2, 8, 30))
    assert len(ai_calls) == 1
    assert "morning review" in ai_calls[0].data["instructions"]
    assert len(notify_calls) == 1


async def test_daily_schedule_skips_without_sleep_data(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
) -> None:
    """No review is written until the phone has synced sleep data."""
    hass.states.async_set(SLEEP, "unavailable")
    await _slot(tracked, 8, 30)["action"](_local(2, 8, 30))
    assert ai_calls == []


async def test_scheduled_failure_is_logged_not_raised(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A model failure during a scheduled run is only logged."""

    async def _boom(call: ServiceCall) -> dict[str, Any]:
        raise HomeAssistantError("model offline")

    hass.services.async_register(
        "ai_task", "generate_data", _boom, supports_response=SupportsResponse.ONLY
    )
    with caplog.at_level(logging.WARNING):
        await _slot(tracked, 8, 30)["action"](_local(2, 8, 30))
    assert "Scheduled daily review failed" in caplog.text


async def test_weekly_schedule_only_on_the_configured_day(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
) -> None:
    """The weekly review runs on Sunday evening and not on other days."""
    weekly = _slot(tracked, 18, 0)["action"]
    await weekly(_local(0, 18, 0))  # Monday
    assert ai_calls == []
    await weekly(_local(6, 18, 0))  # Sunday
    assert len(ai_calls) == 1
    assert "weekly review" in ai_calls[0].data["instructions"]


async def _set_options(hass: HomeAssistant, entry: MockConfigEntry, **overrides: Any) -> None:
    """Change options through the real options flow (which reloads the entry)."""
    values: dict[str, Any] = {
        "ai_task_entity": "ai_task.test_model",
        "height_cm": 182,
        "daily_enabled": True,
        "daily_time": "08:30:00",
        "weekly_enabled": True,
        "weekly_day": "sun",
        "weekly_time": "18:00:00",
        "send_notification": True,
        "notify_action": "notify.mobile_app_phone",
    }
    values.update(overrides)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], values)
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()


async def test_options_move_the_schedule(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
    ai_calls: list[ServiceCall],
) -> None:
    """Changing the times re-registers the triggers with the new settings."""
    tracked.clear()
    await _set_options(
        hass, loaded, daily_time="07:15:00", weekly_day="fri", weekly_time="19:45:00"
    )
    assert len(tracked) == 2
    assert _slot(tracked, 7, 15)
    weekly = _slot(tracked, 19, 45)["action"]
    await weekly(_local(6, 19, 45))  # Sunday: no longer the weekly day
    assert ai_calls == []
    await weekly(_local(4, 19, 45))  # Friday
    assert len(ai_calls) == 1


async def test_schedules_can_be_disabled(
    hass: HomeAssistant,
    tracked: list[dict[str, Any]],
    loaded: MockConfigEntry,
) -> None:
    """Both schedules can be turned off in the options."""
    tracked.clear()
    await _set_options(hass, loaded, daily_enabled=False, weekly_enabled=False)
    assert tracked == []
    assert loaded.state is ConfigEntryState.LOADED


async def test_collect_handles_non_numeric_and_missing_sensors(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """Text states and missing sensors become gaps, not crashes."""
    hass.states.async_set("sensor.test_rhr", "not-a-number")
    hass.states.async_remove("sensor.test_hrv")
    result = await _generate(hass, dry_run=True)
    text = "\n".join(result["assessment"])
    assert "Resting heart rate" not in text
    assert "HRV" not in text
    assert "Sleep length" in text


async def test_history_comes_from_the_recorder_not_the_install_date(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """Existing data must not be treated as day one just because the entry is new."""
    fresh = await _generate(hass, dry_run=True)
    assert "only 1 day(s)" in "\n".join(fresh["assessment"])
    with patch(
        "custom_components.health_coach.manager.async_history_days",
        AsyncMock(return_value=12),
    ):
        seasoned = await _generate(hass, dry_run=True)
    text = "\n".join(seasoned["assessment"])
    assert "Body history" not in text
    assert "12 day(s) of tracking" in text
