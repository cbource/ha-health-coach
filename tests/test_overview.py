"""Ratings, the overview sensor and the automatic sidebar page."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.health_coach.assessment import Baselines, Metrics
from custom_components.health_coach.ratings import build_ratings, overall
from custom_components.health_coach.trends import build_trends

OVERVIEW = "sensor.health_coach_overview"


def _by_key(m: Metrics, b: Baselines | None = None, height: float | None = 182) -> dict[str, str]:
    return {i["key"]: i["rating"] for i in build_ratings(m, b or Baselines(), height)}


@pytest.mark.parametrize(
    ("metrics", "key", "rating"),
    [
        (Metrics(sleep_min=450), "sleep_duration", "good"),
        (Metrics(sleep_min=390), "sleep_duration", "watch"),
        (Metrics(sleep_min=600), "sleep_duration", "watch"),
        (Metrics(sleep_min=300), "sleep_duration", "check"),
        (Metrics(sleep_min=442, rem_min=27), "rem_sleep", "check"),
        (Metrics(sleep_min=442, deep_min=104), "deep_sleep", "good"),
        (Metrics(spo2=93), "blood_oxygen", "watch"),
        (Metrics(systolic=118, diastolic=65), "blood_pressure", "good"),
        (Metrics(systolic=125, diastolic=75), "blood_pressure", "watch"),
        (Metrics(systolic=150, diastolic=95), "blood_pressure", "check"),
        (Metrics(weight_kg=78.7), "weight", "good"),
        (Metrics(weight_kg=90), "weight", "watch"),
        (Metrics(weight_kg=120), "weight", "check"),
        (Metrics(body_fat_pct=40), "body_fat", "none"),
        (Metrics(steps=28), "steps", "check"),
        (Metrics(exercise_today_min=47), "exercise_minutes", "good"),
        (Metrics(resting_hr=79), "resting_heart_rate", "none"),
    ],
)
def test_ratings(metrics: Metrics, key: str, rating: str) -> None:
    assert _by_key(metrics)[key] == rating


def test_heart_ratings_use_your_own_average() -> None:
    base = Baselines(resting_hr=60, hrv=50)
    assert _by_key(Metrics(resting_hr=64, hrv=40), base) == {
        "resting_heart_rate": "good",
        "heart_rate_variability": "good",
    }
    assert _by_key(Metrics(resting_hr=67, hrv=35), base) == {
        "resting_heart_rate": "watch",
        "heart_rate_variability": "watch",
    }
    assert set(_by_key(Metrics(resting_hr=75, hrv=20), base).values()) == {"check"}


def test_overall_is_the_worst_rating() -> None:
    assert overall(build_ratings(Metrics(steps=28, spo2=99), Baselines(), None)) == "check"
    assert overall(build_ratings(Metrics(spo2=99), Baselines(), None)) == "good"
    assert overall(build_ratings(Metrics(body_fat_pct=20), Baselines(), None)) is None
    assert overall([]) is None


async def test_overview_sensor_follows_the_sensors(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    state = hass.states.get(OVERVIEW)
    assert state.state == "check"
    assert state.attributes["health_coach_overview"] is True
    assert state.attributes["reports"]["sleep"] == "sensor.health_coach_sleep_report"
    items = {i["key"]: i for i in state.attributes["items"]}
    assert items["steps"]["rating"] == "good"

    hass.states.async_set("sensor.test_steps", "100", {"unit_of_measurement": "steps"})
    await loaded.runtime_data.overview.async_refresh()
    await hass.async_block_till_done()
    items = {i["key"]: i for i in hass.states.get(OVERVIEW).attributes["items"]}
    assert items["steps"]["rating"] == "check"


@pytest.fixture
def frontend_mocks(hass: HomeAssistant) -> Any:
    hass.config.components.add("frontend")
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    register = AsyncMock()
    remove = MagicMock()
    with (
        patch("custom_components.health_coach.panel.panel_custom.async_register_panel", register),
        patch("custom_components.health_coach.panel.frontend.async_remove_panel", remove),
    ):
        yield register, remove


async def test_the_page_is_added_for_admins_and_removed_with_the_entry(
    hass: HomeAssistant, frontend_mocks: Any, loaded: MockConfigEntry
) -> None:
    register, remove = frontend_mocks
    assert register.await_count == 1
    kwargs = register.await_args.kwargs
    assert kwargs["require_admin"] is True
    assert kwargs["frontend_url_path"] == "health-coach"
    assert kwargs["module_url"].startswith("/health_coach_static/panel.js?v=")
    assert await hass.config_entries.async_remove(loaded.entry_id)
    await hass.async_block_till_done()
    remove.assert_called_with(hass, "health-coach")


@pytest.mark.parametrize(("page", "admin"), [("everyone", False), ("off", None)])
async def test_the_page_setting(
    hass: HomeAssistant,
    frontend_mocks: Any,
    loaded: MockConfigEntry,
    page: str,
    admin: bool | None,
) -> None:
    register, remove = frontend_mocks
    register.reset_mock()
    hass.config_entries.async_update_entry(loaded, options={"page": page})
    await hass.config_entries.async_reload(loaded.entry_id)
    await hass.async_block_till_done()
    remove.assert_called()
    if admin is None:
        register.assert_not_awaited()
    else:
        assert register.await_args.kwargs["require_admin"] is admin


def test_trends_only_for_mapped_sensors() -> None:
    graphs = build_trends(
        {"sleep_duration": "sensor.s", "steps": "sensor.st", "distance": "sensor.d"}
    )
    assert [g["entity_id"] for g in graphs] == ["sensor.s", "sensor.st"]
    sleep, steps = graphs
    assert (sleep["stat"], sleep["divide"], sleep["units"]) == ("max", 60, {"duration": "min"})
    assert (steps["stat"], steps["days"], steps["chart"]) == ("change", 30, "bar")
    assert build_trends({}) == []


async def test_overview_sensor_lists_the_graphs(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    graphs = hass.states.get(OVERVIEW).attributes["trends"]
    assert {"sensor.test_weight", "sensor.test_steps"} <= {g["entity_id"] for g in graphs}


async def test_items_carry_their_source_sensor(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    items = {i["key"]: i for i in hass.states.get(OVERVIEW).attributes["items"]}
    assert items["weight"]["entity_id"] == "sensor.test_weight"
    assert items["weight"]["units"] == {"mass": "kg"}
    assert items["weight"]["updated"]


def test_page_only_ratings() -> None:
    assert _by_key(
        Metrics(awake_min=12, respiratory=10, heart_rate=88, vo2_max=35, scale_kg=70)
    ) == {
        "awake": "good",
        "respiratory_rate": "watch",
        "heart_rate": "none",
        "vo2_max": "none",
        "scale_weight": "none",
    }


async def test_upgrade_adds_new_sensors_from_the_same_phone_only(
    hass: HomeAssistant, sensors: None, baselines: None
) -> None:
    config = MockConfigEntry(domain="mobile_app")
    config.add_to_hass(hass)
    devices, entities = dr.async_get(hass), er.async_get(hass)
    made = {}
    for phone, names in (
        ("mine", ("sleep_duration", "awake", "vo2_max")),
        ("theirs", ("core_sleep",)),
    ):
        device = devices.async_get_or_create(
            config_entry_id=config.entry_id, identifiers={("mobile_app", phone)}
        )
        for name in names:
            made[name] = entities.async_get_or_create(
                "sensor",
                "mobile_app",
                f"{phone}_{name}",
                device_id=device.id,
                suggested_object_id=f"{phone}_{name}",
            ).entity_id
    entry = MockConfigEntry(
        domain="health_coach",
        data={"sleep_duration": made["sleep_duration"], "height_cm": 180},
        version=2,
        minor_version=1,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.minor_version == 2
    assert entry.options["sensors"] == {
        "sleep_duration": made["sleep_duration"],
        "awake": made["awake"],
        "vo2_max": made["vo2_max"],
    }
    await hass.config_entries.async_unload(entry.entry_id)
