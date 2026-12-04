"""Tests for the config and options flows."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.health_coach.const import DOMAIN

from .conftest import ENTRY_DATA, SLEEP

MINIMAL = {
    "sleep_duration": SLEEP,
    "ai_task_entity": "ai_task.test_model",
    "height_cm": 175,
}


async def test_user_flow_creates_entry(
    hass: HomeAssistant, notify_calls: list[ServiceCall]
) -> None:
    """A full submission creates one entry holding the mapping."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(ENTRY_DATA))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Health Coach"
    assert result["data"]["sleep_duration"] == SLEEP
    assert result["data"]["notify_action"] == "notify.mobile_app_phone"

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.unique_id == SLEEP
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_user_flow_minimal_without_notify(hass: HomeAssistant) -> None:
    """Only the sleep sensor and the AI Task entity are required."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(MINIMAL))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "notify_action" not in result["data"]
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_user_flow_rejects_unknown_notify_action(hass: HomeAssistant) -> None:
    """A notify action that does not exist is an error on the form."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**MINIMAL, "notify_action": "notify.does_not_exist"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"notify_action": "unknown_notify_action"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**MINIMAL, "notify_action": "nodot"}
    )
    assert result["errors"] == {"notify_action": "unknown_notify_action"}


async def test_user_flow_aborts_for_same_sleep_sensor(
    hass: HomeAssistant, mock_entry: MockConfigEntry
) -> None:
    """The same sleep sensor cannot be set up twice."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(MINIMAL))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow_saves_and_reloads(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The options flow stores schedule and notification settings."""
    result = await hass.config_entries.options.async_init(loaded.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "ai_task_entity": "ai_task.other_model",
            "height_cm": 180,
            "daily_enabled": True,
            "daily_time": "07:15:00",
            "weekly_enabled": False,
            "weekly_day": "fri",
            "weekly_time": "19:00:00",
            "send_notification": False,
            "notify_action": "notify.mobile_app_phone",
            "notification_url": "/dashboard-health/today",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert loaded.options["daily_time"] == "07:15:00"
    assert loaded.options["weekly_enabled"] is False
    assert loaded.options["notification_url"] == "/dashboard-health/today"
    assert loaded.state is ConfigEntryState.LOADED


async def test_options_flow_rejects_unknown_notify_action(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """An unknown notify action is rejected in the options flow too."""
    result = await hass.config_entries.options.async_init(loaded.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "ai_task_entity": "ai_task.test_model",
            "height_cm": 180,
            "daily_enabled": True,
            "daily_time": "08:30:00",
            "weekly_enabled": True,
            "weekly_day": "sun",
            "weekly_time": "18:00:00",
            "send_notification": True,
            "notify_action": "notify.nope",
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"notify_action": "unknown_notify_action"}
