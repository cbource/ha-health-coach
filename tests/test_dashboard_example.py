"""The example dashboard must show exactly one colour per measurement."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template

ROOT = Path(__file__).resolve().parent.parent
CARDS = yaml.safe_load((ROOT / "docs/examples/traffic-light-dashboard.yaml").read_text())["cards"]
TILES = [card for card in CARDS if card["type"] == "tile"]
OTHERS = {"resting_hr_7d_mean": "60", "hrv_7d_mean": "50", "sleep_duration": "450"}


def _shown(hass: HomeAssistant, entity: str) -> list[str]:
    return [
        card["color"]
        for card in TILES
        if card["entity"] == entity
        and Template(card["visibility"][0]["value_template"], hass).async_render() is True
    ]


@pytest.mark.parametrize(
    ("suffix", "value", "colour"),
    [
        ("sleep_duration", "450", "green"),
        ("sleep_duration", "300", "red"),
        ("deep_sleep", "100", "green"),
        ("rem_sleep", "27", "red"),
        ("resting_heart_rate", "67", "amber"),
        ("heart_rate_variability", "20", "red"),
        ("blood_oxygen", "93", "amber"),
        ("weight", "70", "green"),
        ("health_steps", "28", "red"),
        ("exercise_time", "47", "green"),
        ("weight", "unavailable", "blue-grey"),
    ],
)
async def test_exactly_one_colour(
    hass: HomeAssistant, suffix: str, value: str, colour: str
) -> None:
    for name, state in OTHERS.items():
        hass.states.async_set(f"sensor.phone_{name}", state)
    hass.states.async_set(f"sensor.phone_{suffix}", value)
    assert _shown(hass, f"sensor.phone_{suffix}") == [colour]
