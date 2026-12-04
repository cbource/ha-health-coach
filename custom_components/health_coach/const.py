"""Constants for the Health Coach integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "health_coach"

# Sensor mapping (config entry data).
CONF_SLEEP: Final = "sleep_duration"
CONF_DEEP: Final = "deep_sleep"
CONF_REM: Final = "rem_sleep"
CONF_RHR: Final = "resting_heart_rate"
CONF_HRV: Final = "heart_rate_variability"
CONF_SPO2: Final = "blood_oxygen"
CONF_WEIGHT: Final = "weight"
CONF_BODY_FAT: Final = "body_fat"
CONF_LEAN: Final = "lean_body_mass"
CONF_EXERCISE: Final = "exercise_minutes"

# Sensors that can be mapped, in the order they are shown.
SENSOR_KEYS: Final = (
    CONF_SLEEP,
    CONF_DEEP,
    CONF_REM,
    CONF_RHR,
    CONF_HRV,
    CONF_SPO2,
    CONF_WEIGHT,
    CONF_BODY_FAT,
    CONF_LEAN,
    CONF_EXERCISE,
)

# Other settings.
CONF_AI_TASK: Final = "ai_task_entity"
CONF_HEIGHT: Final = "height_cm"
CONF_NOTIFY_ACTION: Final = "notify_action"
CONF_NOTIFICATION_URL: Final = "notification_url"
CONF_SEND_NOTIFICATION: Final = "send_notification"
CONF_DAILY_ENABLED: Final = "daily_enabled"
CONF_DAILY_TIME: Final = "daily_time"
CONF_WEEKLY_ENABLED: Final = "weekly_enabled"
CONF_WEEKLY_DAY: Final = "weekly_day"
CONF_WEEKLY_TIME: Final = "weekly_time"

DEFAULT_HEIGHT_CM: Final = 170
DEFAULT_DAILY_TIME: Final = "08:30:00"
DEFAULT_WEEKLY_DAY: Final = "sun"
DEFAULT_WEEKLY_TIME: Final = "18:00:00"
WEEKDAYS: Final = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

BASELINE_DAYS: Final = 7

# Service.
SERVICE_GENERATE_REVIEW: Final = "generate_review"
ATTR_KIND: Final = "kind"
ATTR_NOTIFY: Final = "notify"
ATTR_DRY_RUN: Final = "dry_run"
ATTR_CONFIG_ENTRY_ID: Final = "config_entry_id"

# Event fired after every generated review.
EVENT_REVIEW: Final = "health_coach_review"

# Dispatcher signal prefix (suffix: config entry id).
SIGNAL_REVIEW_UPDATED: Final = f"{DOMAIN}_review_updated_"
