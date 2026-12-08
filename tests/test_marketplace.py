"""Marketplace / HACS readiness checks.

These mirror the rules in the Home Assistant Marketplace contributor docs, the
HACS action checks and hassfest, so problems show up locally before CI.
"""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
INTEGRATION = ROOT / "custom_components" / "health_coach"
MANIFEST = json.loads((INTEGRATION / "manifest.json").read_text())
HACS = json.loads((ROOT / "hacs.json").read_text())
EN = json.loads((INTEGRATION / "translations" / "en.json").read_text())
README = (ROOT / "README.md").read_text()

IOT_CLASSES = {
    "assumed_state",
    "calculated",
    "cloud_polling",
    "cloud_push",
    "local_polling",
    "local_push",
}
INTEGRATION_TYPES = {
    "device",
    "entity",
    "hardware",
    "helper",
    "hub",
    "service",
    "system",
    "virtual",
}
HACS_KEYS = {
    "name",
    "homeassistant",
    "content_in_root",
    "filename",
    "zip_release",
    "persistent_directory",
    "render_readme",
}


def test_one_integration_per_repository() -> None:
    folders = [p for p in (ROOT / "custom_components").iterdir() if p.is_dir()]
    names = [p.name for p in folders if p.name != "__pycache__"]
    assert names == ["health_coach"]


def test_unsupported_content_types_are_absent() -> None:
    for folder in ("apps", "python_scripts", "appdaemon"):
        assert not (ROOT / folder).exists()


def test_manifest_required_keys() -> None:
    for key in (
        "domain",
        "name",
        "version",
        "documentation",
        "issue_tracker",
        "codeowners",
        "config_flow",
        "integration_type",
        "iot_class",
        "requirements",
    ):
        assert key in MANIFEST, key


def test_manifest_domain() -> None:
    assert re.fullmatch(r"[a-z0-9_-]+", MANIFEST["domain"])
    assert MANIFEST["domain"] == INTEGRATION.name


def test_manifest_version_is_semver_and_matches_project() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", MANIFEST["version"])
    pyproject = (ROOT / "pyproject.toml").read_text()
    assert f'version = "{MANIFEST["version"]}"' in pyproject


def test_manifest_values() -> None:
    assert MANIFEST["integration_type"] in INTEGRATION_TYPES
    assert MANIFEST["iot_class"] in IOT_CLASSES
    assert MANIFEST["documentation"].startswith("https://")
    assert MANIFEST["issue_tracker"].startswith("https://")
    assert MANIFEST["issue_tracker"].endswith("/issues")
    assert MANIFEST["codeowners"]
    assert all(owner.startswith("@") for owner in MANIFEST["codeowners"])
    assert isinstance(MANIFEST["requirements"], list)


def test_manifest_keys_are_ordered_like_hassfest_wants() -> None:
    """hassfest: domain, name, then everything else alphabetically."""
    keys = list(MANIFEST)
    assert keys[:2] == ["domain", "name"]
    assert keys[2:] == sorted(keys[2:])


def test_manifest_dependencies_exist_in_core() -> None:
    for dependency in MANIFEST.get("after_dependencies", []):
        assert dependency in {"ai_task", "frontend", "http", "panel_custom", "recorder"}


def test_integration_does_not_replace_a_core_integration() -> None:
    from homeassistant.generated.config_flows import FLOWS

    all_core = set()
    for group in FLOWS.values():
        all_core.update(group)
    assert MANIFEST["domain"] not in all_core


def test_hacs_json() -> None:
    assert set(HACS) <= HACS_KEYS
    assert HACS["name"]
    assert re.fullmatch(r"\d{4}\.\d{1,2}\.\d+", HACS["homeassistant"])


def test_translations_exist_and_strings_json_does_not() -> None:
    assert (INTEGRATION / "translations" / "en.json").is_file()
    assert not (INTEGRATION / "strings.json").exists()


def test_config_flow_fields_are_translated() -> None:
    from custom_components.health_coach.const import SENSOR_KEYS

    user = EN["config"]["step"]["user"]["data"]
    for key in (*SENSOR_KEYS, "ai_task_entity", "height_cm", "notify_action"):
        assert key in user, key
    for error in ("no_sensors", "unknown_notify_action"):
        assert error in EN["config"]["error"], error
        assert error in EN["options"]["error"], error
    assert "already_configured" in EN["config"]["abort"]


def test_options_flow_menu_and_steps_are_translated() -> None:
    from custom_components.health_coach.const import SENSOR_KEYS

    steps = EN["options"]["step"]
    assert set(steps["init"]["menu_options"]) == {"sensors", "reports", "delivery"}
    for key in SENSOR_KEYS:
        assert key in steps["sensors"]["data"], key
    for key in (
        "sleep_enabled",
        "sleep_window_start",
        "sleep_fallback_time",
        "sleep_delay_minutes",
        "day_enabled",
        "day_time",
        "weekly_enabled",
        "weekly_day",
        "weekly_time",
    ):
        assert key in steps["reports"]["data"], key
    for key in (
        "ai_task_entity",
        "height_cm",
        "send_notification",
        "notify_action",
        "notification_url",
    ):
        assert key in steps["delivery"]["data"], key


def test_every_sensor_key_can_be_suggested_and_converted() -> None:
    from custom_components.health_coach.const import SENSOR_KEYS
    from custom_components.health_coach.suggest import PATTERNS
    from custom_components.health_coach.units import normalise

    assert set(PATTERNS) == set(SENSOR_KEYS)
    for key in SENSOR_KEYS:
        assert normalise(key, 1.0, None) == 1.0


def test_services_are_documented_and_translated() -> None:
    services = yaml.safe_load((INTEGRATION / "services.yaml").read_text())
    assert set(services) == {"generate_review"}
    translated = EN["services"]["generate_review"]
    assert translated["name"]
    assert translated["description"]
    for field in services["generate_review"]["fields"]:
        assert field in translated["fields"], field
        assert translated["fields"][field]["name"]
        assert translated["fields"][field]["description"]


def test_exception_translation_keys_exist() -> None:
    source = "".join((INTEGRATION / name).read_text() for name in ("__init__.py", "manager.py"))
    used = set(re.findall(r'translation_key="([a-z_]+)"', source))
    assert used
    assert used <= set(EN["exceptions"])


def test_entity_names_are_translated() -> None:
    for key in ("review", "review_sleep", "review_day", "review_weekly"):
        assert EN["entity"]["sensor"][key]["name"], key
    assert EN["entity"]["sensor"]["review"]["name"] == "Latest review"  # keeps entity ids stable


def test_selector_options_cover_the_service_and_the_weekday_picker() -> None:
    assert set(EN["selector"]["review_kind"]["options"]) == {"sleep", "day", "weekly"}
    assert set(EN["selector"]["weekday"]["options"]) == {
        "mon",
        "tue",
        "wed",
        "thu",
        "fri",
        "sat",
        "sun",
    }


def test_brand_icon_is_a_256px_png() -> None:
    icon = INTEGRATION / "brand" / "icon.png"
    data = icon.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (256, 256)
    retina = (INTEGRATION / "brand" / "icon@2x.png").read_bytes()
    assert struct.unpack(">II", retina[16:24]) == (512, 512)


def test_readme_has_what_the_hacs_action_checks() -> None:
    assert len(README) > 1500
    assert re.search(r"!\[[^\]]*\]\([^)]+\)|<img ", README), "README needs an image"
    for heading in ("Installation", "Configuration", "Privacy"):
        assert heading in README, heading


def test_license_and_community_files() -> None:
    assert "MIT License" in (ROOT / "LICENSE").read_text()
    assert (ROOT / "CHANGELOG.md").is_file()
    assert (ROOT / ".github" / "workflows" / "validate.yml").is_file()
    assert (ROOT / ".github" / "workflows" / "tests.yml").is_file()


def test_validation_workflow_runs_hassfest_and_hacs_action() -> None:
    workflow = (ROOT / ".github" / "workflows" / "validate.yml").read_text()
    assert "home-assistant/actions/hassfest" in workflow
    assert "hacs/action" in workflow
    assert "category: integration" in workflow
    assert "ignore:" not in workflow, "the catalog does not accept ignored checks"


@pytest.mark.parametrize("name", ["icon.png", "icon@2x.png"])
def test_brand_files_are_small(name: str) -> None:
    assert (INTEGRATION / "brand" / name).stat().st_size < 200_000


def test_brand_sources_and_social_preview() -> None:
    """The SVG sources are kept so the PNGs can be regenerated and edited."""
    for name in ("icon.svg", "social-preview.svg"):
        text = (ROOT / "docs" / "brand" / name).read_text()
        assert text.lstrip().startswith("<svg")
    preview = (ROOT / "docs" / "brand" / "social-preview.png").read_bytes()
    assert preview[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", preview[16:24]) == (1280, 640)
    assert len(preview) < 1_000_000  # GitHub's social preview limit is 1 MB


def test_readme_banner_points_at_a_file_that_exists() -> None:
    match = re.search(r"main/(docs/brand/social-preview\.png)", README)
    assert match
    assert (ROOT / match.group(1)).is_file()


def test_readme_screenshots_exist_and_are_labelled_as_illustrations() -> None:
    names = set(re.findall(r"main/docs/screenshots/([a-z-]+\.png)", README))
    assert names == {
        "sleep-report.png",
        "day-report.png",
        "report-without-ai.png",
        "setup.png",
        "options-menu.png",
    }
    for name in names:
        data = (ROOT / "docs" / "screenshots" / name).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", name
        assert (ROOT / "docs" / "screenshots" / name.replace(".png", ".svg")).is_file()
    assert "illustrations drawn with example data" in README
