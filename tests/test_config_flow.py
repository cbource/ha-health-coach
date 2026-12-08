"""Tests for the config and options flows."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.health_coach.const import DOMAIN

from .conftest import ENTRY_DATA, SLEEP

MINIMAL = {"steps": "sensor.test_steps", "height_cm": 175}


async def _start(hass: HomeAssistant) -> dict[str, Any]:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


async def test_user_flow_creates_entry(
    hass: HomeAssistant, notify_calls: list[ServiceCall]
) -> None:
    """A full submission creates one entry holding the mapping."""
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(ENTRY_DATA))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Health Coach"
    assert result["data"]["sleep_duration"] == SLEEP
    assert result["data"]["steps"] == "sensor.test_steps"
    assert result["data"]["ai_task_entity"] == "ai_task.test_model"
    assert result["data"]["notify_action"] == "notify.mobile_app_phone"

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.version == 2
    assert entry.unique_id == SLEEP
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_ai_is_optional_and_any_single_sensor_is_enough(hass: HomeAssistant) -> None:
    """No AI Task entity and no sleep sensor: a steps-only setup is valid."""
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(MINIMAL))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "ai_task_entity" not in result["data"]
    assert "notify_action" not in result["data"]
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.unique_id == "sensor.test_steps"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_user_flow_needs_at_least_one_sensor(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"height_cm": 175})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "no_sensors"}


async def test_user_flow_prefills_suggested_sensors(hass: HomeAssistant) -> None:
    """When one sensor clearly matches, the form is pre-filled with it."""
    hass.states.async_set("sensor.phone_sleep_duration", "447")
    hass.states.async_set("sensor.phone_health_steps", "5000")
    result = await _start(hass)
    suggestions = {
        str(key): key.description["suggested_value"]
        for key in result["data_schema"].schema
        if key.description and "suggested_value" in key.description
    }
    assert suggestions == {
        "sleep_duration": "sensor.phone_sleep_duration",
        "steps": "sensor.phone_health_steps",
    }


async def test_user_flow_rejects_unknown_notify_action(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**MINIMAL, "notify_action": "notify.does_not_exist"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"notify_action": "unknown_notify_action"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**MINIMAL, "notify_action": "nodot"}
    )
    assert result["errors"] == {"notify_action": "unknown_notify_action"}


async def test_user_flow_aborts_for_the_same_sensor(
    hass: HomeAssistant, mock_entry: MockConfigEntry
) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"sleep_duration": SLEEP, "height_cm": 175}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def _options_step(hass: HomeAssistant, entry: MockConfigEntry, step: str) -> dict[str, Any]:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    assert set(result["menu_options"]) == {"sensors", "reports", "delivery"}
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": step}
    )


async def test_options_choose_sensors(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The sensors can be changed after setup; the mapping then replaces the first one."""
    result = await _options_step(hass, loaded, "sensors")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "sensors"
    prefilled = {
        str(key): key.description["suggested_value"]
        for key in result["data_schema"].schema
        if key.description and "suggested_value" in key.description
    }
    assert prefilled["steps"] == "sensor.test_steps"
    assert prefilled["sleep_duration"] == SLEEP

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"sleep_duration": SLEEP, "weight": "sensor.test_weight"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert loaded.options["sensors"] == {
        "sleep_duration": SLEEP,
        "weight": "sensor.test_weight",
    }
    assert loaded.state is ConfigEntryState.LOADED
    assert set(loaded.runtime_data.sensor_map) == {"sleep_duration", "weight"}


async def test_options_need_at_least_one_sensor(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    result = await _options_step(hass, loaded, "sensors")
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "no_sensors"}


async def test_options_reports_and_schedule(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    result = await _options_step(hass, loaded, "reports")
    assert result["step_id"] == "reports"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "sleep_enabled": True,
            "sleep_window_start": "04:30:00",
            "sleep_fallback_time": "11:00:00",
            "sleep_delay_minutes": 5,
            "day_enabled": False,
            "day_time": "22:00:00",
            "weekly_enabled": False,
            "weekly_day": "fri",
            "weekly_time": "19:00:00",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert loaded.options["sleep_window_start"] == "04:30:00"
    assert loaded.options["day_enabled"] is False
    assert loaded.options["weekly_day"] == "fri"
    assert loaded.state is ConfigEntryState.LOADED


async def test_options_delivery_can_clear_the_ai_and_notify_action(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """Cleared fields stay cleared even though the first setup had values."""
    assert loaded.runtime_data.ai_entity == "ai_task.test_model"
    result = await _options_step(hass, loaded, "delivery")
    assert result["step_id"] == "delivery"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"height_cm": 180, "send_notification": False}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert loaded.options["ai_task_entity"] == ""
    assert loaded.options["notify_action"] == ""
    assert loaded.runtime_data.ai_entity is None
    assert loaded.runtime_data.config["height_cm"] == 180


async def test_options_delivery_rejects_unknown_notify_action(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    result = await _options_step(hass, loaded, "delivery")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"height_cm": 180, "send_notification": True, "notify_action": "notify.nope"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"notify_action": "unknown_notify_action"}


async def test_a_notify_entity_is_accepted_but_send_message_alone_is_not(
    hass: HomeAssistant,
) -> None:
    hass.states.async_set("notify.my_email", "unknown")
    async_mock_service(hass, "notify", "send_message")
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**MINIMAL, "notify_action": "notify.send_message"}
    )
    assert result["errors"] == {"notify_action": "unknown_notify_action"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**MINIMAL, "notify_action": "notify.my_email"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_unload(entry.entry_id)
