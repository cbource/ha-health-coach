"""Tests for unit normalisation (Apple Health, Health Connect, Google Health)."""

from __future__ import annotations

import pytest

from custom_components.health_coach import units


@pytest.mark.parametrize(
    ("key", "value", "unit", "expected"),
    [
        # sleep, exercise: minutes
        ("sleep_duration", 447, "min", 447),
        ("sleep_duration", 7.5, "h", 450),
        ("sleep_duration", 7.5, "hours", 450),
        ("sleep_duration", 27000, "s", 450),
        ("sleep_duration", 447, None, 447),
        ("exercise_minutes", 0.5, "h", 30),
        # HRV: milliseconds
        ("heart_rate_variability", 55, "ms", 55),
        ("heart_rate_variability", 0.055, "s", 55),
        ("heart_rate_variability", 55, None, 55),
        # weight and lean mass: kilograms (Health Connect reports grams)
        ("weight", 77800, "g", 77.8),
        ("weight", 77.8, "kg", 77.8),
        ("weight", 171.5, "lb", 77.79),
        ("weight", 12.25, "st", 77.79),
        ("lean_body_mass", 60800, "g", 60.8),
        # distance: kilometres (Health Connect reports metres)
        ("distance", 6200, "m", 6.2),
        ("distance", 6.2, "km", 6.2),
        ("distance", 3.85, "mi", 6.2),
        # energy: kilocalories
        ("active_energy", 640, "kcal", 640),
        ("active_energy", 640, "Cal", 640),
        ("active_energy", 640, "cal", 640),
        ("active_energy", 2677.9, "kJ", 640),
        # percentages and counts
        ("blood_oxygen", 99.3, "%", 99.3),
        ("body_fat", 22.5, None, 22.5),
        ("resting_heart_rate", 60, "bpm", 60),
        ("resting_heart_rate", 60, "beats/min", 60),
        ("steps", 8200, "steps", 8200),
        ("flights_climbed", 11, "floors", 11),
    ],
)
def test_normalise(key: str, value: float, unit: str | None, expected: float) -> None:
    assert units.normalise(key, value, unit) == pytest.approx(expected, rel=0.01)


@pytest.mark.parametrize(
    ("key", "unit"),
    [
        ("sleep_duration", "furlongs"),
        ("weight", "stones-of-doom"),
        ("distance", "parsecs"),
        ("blood_oxygen", "mmHg"),
        ("resting_heart_rate", "Hz"),
    ],
)
def test_unknown_units_are_skipped_not_guessed(key: str, unit: str) -> None:
    assert units.normalise(key, 10, unit) is None


@pytest.mark.parametrize("unit", [None, "", "unknown", "unavailable"])
def test_missing_units_assume_the_canonical_one(unit: str | None) -> None:
    assert units.normalise("weight", 77.8, unit) == 77.8


def test_unmapped_keys_pass_through() -> None:
    assert units.normalise("something_else", 5, "furlongs") == 5


def test_statistics_units_match_the_canonical_units() -> None:
    assert units.STATISTICS_UNITS["sleep_duration"] == {"duration": "min"}
    assert units.STATISTICS_UNITS["heart_rate_variability"] == {"duration": "ms"}
    assert units.STATISTICS_UNITS["weight"] == {"mass": "kg"}
    assert units.STATISTICS_UNITS["distance"] == {"distance": "km"}
    assert "steps" not in units.STATISTICS_UNITS


def test_blood_pressure_units() -> None:
    assert units.normalise("systolic_blood_pressure", 120, "mmHg") == 120
    assert units.normalise("diastolic_blood_pressure", 80, None) == 80
    assert units.normalise("systolic_blood_pressure", 16, "kPa") == pytest.approx(120, rel=0.01)
    assert units.normalise("systolic_blood_pressure", 120, "furlongs") is None
