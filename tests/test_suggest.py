"""Tests for the sensor suggestions."""

from __future__ import annotations

from custom_components.health_coach.suggest import suggest_sensors

COMPANION_IOS = [
    "sensor.phone_sleep_duration",
    "sensor.phone_deep_sleep",
    "sensor.phone_rem_sleep",
    "sensor.phone_resting_heart_rate",
    "sensor.phone_heart_rate_variability",
    "sensor.phone_blood_oxygen",
    "sensor.phone_weight",
    "sensor.phone_body_fat_percentage",
    "sensor.phone_lean_body_mass",
    "sensor.phone_exercise_time",
    "sensor.phone_health_steps",
    "sensor.phone_steps",  # the pedometer twin: must not make steps ambiguous
    "sensor.phone_walking_running_distance",
    "sensor.phone_distance",
    "sensor.phone_flights_climbed",
    "sensor.phone_active_energy",
    "sensor.phone_blood_pressure_systolic",
    "sensor.phone_blood_pressure_diastolic",
    "light.kitchen",
]

HEALTH_CONNECT = [
    "sensor.pixel_health_connect_sleep_duration",
    "sensor.pixel_health_connect_sleep_deep_duration",
    "sensor.pixel_health_connect_sleep_rem_duration",
    "sensor.pixel_health_connect_resting_heart_rate",
    "sensor.pixel_health_connect_heart_rate_variability",
    "sensor.pixel_health_connect_oxygen_saturation",
    "sensor.pixel_health_connect_weight",
    "sensor.pixel_health_connect_body_fat",
    "sensor.pixel_health_connect_lean_body_mass",
    "sensor.pixel_health_connect_daily_steps",
    "sensor.pixel_health_connect_daily_distance",
    "sensor.pixel_health_connect_daily_floors",
    "sensor.pixel_health_connect_active_calories_burned",
    "sensor.pixel_health_connect_systolic_blood_pressure",
    "sensor.pixel_health_connect_diastolic_blood_pressure",
]

GOOGLE_HEALTH = [
    "sensor.google_health_time_asleep",
    "sensor.google_health_deep_sleep",
    "sensor.google_health_rem_sleep",
    "sensor.google_health_resting_heart_rate",
    "sensor.google_health_heart_rate_variability",
    "sensor.google_health_oxygen_saturation",
    "sensor.google_health_weight",
    "sensor.google_health_body_fat",
    "sensor.google_health_active_zone_minutes",
    "sensor.google_health_steps",
    "sensor.google_health_distance",
    "sensor.google_health_floors",
    "sensor.google_health_active_calories",
]


def test_companion_app_on_ios() -> None:
    found = suggest_sensors(COMPANION_IOS)
    assert found["sleep_duration"] == "sensor.phone_sleep_duration"
    assert found["body_fat"] == "sensor.phone_body_fat_percentage"
    assert found["steps"] == "sensor.phone_health_steps"
    assert found["distance"] == "sensor.phone_walking_running_distance"
    assert found["exercise_minutes"] == "sensor.phone_exercise_time"
    assert found["active_energy"] == "sensor.phone_active_energy"
    assert len(found) == 16


def test_companion_app_on_android_health_connect() -> None:
    found = suggest_sensors(HEALTH_CONNECT)
    assert found["sleep_duration"] == "sensor.pixel_health_connect_sleep_duration"
    assert found["deep_sleep"] == "sensor.pixel_health_connect_sleep_deep_duration"
    assert found["blood_oxygen"] == "sensor.pixel_health_connect_oxygen_saturation"
    assert found["weight"] == "sensor.pixel_health_connect_weight"
    assert found["steps"] == "sensor.pixel_health_connect_daily_steps"
    assert found["distance"] == "sensor.pixel_health_connect_daily_distance"
    assert found["flights_climbed"] == "sensor.pixel_health_connect_daily_floors"
    assert found["active_energy"] == "sensor.pixel_health_connect_active_calories_burned"
    assert "exercise_minutes" not in found  # Health Connect has no exercise sensor


def test_core_google_health_integration() -> None:
    found = suggest_sensors(GOOGLE_HEALTH)
    assert found["sleep_duration"] == "sensor.google_health_time_asleep"
    assert found["exercise_minutes"] == "sensor.google_health_active_zone_minutes"
    assert found["steps"] == "sensor.google_health_steps"
    assert found["blood_oxygen"] == "sensor.google_health_oxygen_saturation"


def test_two_phones_are_ambiguous_so_nothing_is_guessed() -> None:
    both = [
        "sensor.phone_a_sleep_duration",
        "sensor.phone_b_sleep_duration",
        "sensor.phone_a_resting_heart_rate",
    ]
    found = suggest_sensors(both)
    assert "sleep_duration" not in found
    assert found["resting_heart_rate"] == "sensor.phone_a_resting_heart_rate"


def test_non_sensors_and_nothing_at_all() -> None:
    assert suggest_sensors(["light.sleep_duration", "switch.steps"]) == {}
    assert suggest_sensors([]) == {}


def test_page_only_sensors() -> None:
    found = suggest_sensors(
        [
            "sensor.p_awake",
            "sensor.p_core_sleep",
            "sensor.p_respiratory_rate",
            "sensor.p_heart_rate",
            "sensor.p_resting_heart_rate",
            "sensor.p_walking_heart_rate_average",
            "sensor.p_vo2_max",
        ]
    )
    assert found["heart_rate"] == "sensor.p_heart_rate"
    assert found["walking_heart_rate"] == "sensor.p_walking_heart_rate_average"
    assert {"awake", "core_sleep", "respiratory_rate", "vo2_max"} <= set(found)
    assert "scale_weight" not in found
