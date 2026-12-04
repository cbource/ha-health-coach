"""Shared fixtures."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Generator
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_mock_service,
)

from custom_components.health_coach.const import DOMAIN

pytest_plugins = "pytest_homeassistant_custom_component"

SLEEP = "sensor.test_sleep"

ENTRY_DATA: dict[str, Any] = {
    "sleep_duration": SLEEP,
    "deep_sleep": "sensor.test_deep",
    "rem_sleep": "sensor.test_rem",
    "resting_heart_rate": "sensor.test_rhr",
    "heart_rate_variability": "sensor.test_hrv",
    "blood_oxygen": "sensor.test_spo2",
    "weight": "sensor.test_weight",
    "body_fat": "sensor.test_body_fat",
    "lean_body_mass": "sensor.test_lean",
    "exercise_minutes": "sensor.test_exercise",
    "ai_task_entity": "ai_task.test_model",
    "height_cm": 182,
    "notify_action": "notify.mobile_app_phone",
}

STATES = {
    SLEEP: "447",
    "sensor.test_deep": "6",
    "sensor.test_rem": "98",
    "sensor.test_rhr": "86",
    "sensor.test_hrv": "29",
    "sensor.test_spo2": "99.3",
    "sensor.test_weight": "78.7",
    "sensor.test_body_fat": "22.9",
    "sensor.test_lean": "60.8",
    "sensor.test_exercise": "6",
}

BASELINES = {
    "sleep": 494.0,
    "resting_hr": 78.0,
    "hrv": 48.4,
    "weight": 79.2,
    "body_fat": 22.9,
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Allow Home Assistant to load the custom integration under test."""


@pytest.fixture
def mock_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a config entry that has been added to Home Assistant."""
    entry = MockConfigEntry(
        domain=DOMAIN, data=dict(ENTRY_DATA), unique_id=SLEEP, title="Health Coach"
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def sensors(hass: HomeAssistant) -> None:
    """Create the source sensors."""
    for entity_id, state in STATES.items():
        hass.states.async_set(entity_id, state)


@pytest.fixture
def ai_calls(hass: HomeAssistant) -> list[ServiceCall]:
    """Mock ai_task.generate_data and return the recorded calls."""
    return async_mock_service(
        hass,
        "ai_task",
        "generate_data",
        response={"data": "You slept well."},
        supports_response=SupportsResponse.ONLY,
    )


@pytest.fixture
def notify_calls(hass: HomeAssistant) -> list[ServiceCall]:
    """Mock the notify action and return the recorded calls."""
    return async_mock_service(hass, "notify", "mobile_app_phone")


@pytest.fixture
def baselines() -> Generator[None]:
    """Replace the recorder-backed statistics with fixed values."""
    with (
        patch(
            "custom_components.health_coach.manager.async_mean_baselines",
            AsyncMock(return_value=dict(BASELINES)),
        ),
        patch(
            "custom_components.health_coach.manager.async_previous_day_peak",
            AsyncMock(return_value=46.0),
        ),
        patch(
            "custom_components.health_coach.manager.async_history_days",
            AsyncMock(return_value=0),
        ),
    ):
        yield


@pytest.fixture
async def loaded(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    sensors: None,
    ai_calls: list[ServiceCall],
    notify_calls: list[ServiceCall],
    baselines: None,
) -> AsyncGenerator[MockConfigEntry]:
    """Return a fully set up config entry and unload it afterwards."""
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    yield mock_entry
    if mock_entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(mock_entry.entry_id)
        await hass.async_block_till_done()
