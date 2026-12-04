"""Health Coach manager: collects data, asks the AI Task entity, publishes."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .assessment import (
    KIND_DAILY,
    KIND_WEEKLY,
    Assessment,
    Baselines,
    Metrics,
    build_assessment,
    build_prompt,
)
from .const import (
    BASELINE_DAYS,
    CONF_AI_TASK,
    CONF_BODY_FAT,
    CONF_DAILY_ENABLED,
    CONF_DAILY_TIME,
    CONF_DEEP,
    CONF_EXERCISE,
    CONF_HEIGHT,
    CONF_HRV,
    CONF_LEAN,
    CONF_NOTIFICATION_URL,
    CONF_NOTIFY_ACTION,
    CONF_REM,
    CONF_RHR,
    CONF_SEND_NOTIFICATION,
    CONF_SLEEP,
    CONF_SPO2,
    CONF_WEEKLY_DAY,
    CONF_WEEKLY_ENABLED,
    CONF_WEEKLY_TIME,
    CONF_WEIGHT,
    DEFAULT_DAILY_TIME,
    DEFAULT_HEIGHT_CM,
    DEFAULT_WEEKLY_DAY,
    DEFAULT_WEEKLY_TIME,
    DOMAIN,
    EVENT_REVIEW,
    SIGNAL_REVIEW_UPDATED,
    WEEKDAYS,
)
from .statistics import (
    async_history_days,
    async_mean_baselines,
    async_previous_day_peak,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ReviewResult:
    """A generated review."""

    kind: str
    text: str
    assessment: tuple[str, ...]
    flags: tuple[str, ...]
    body_line: str
    generated_at: datetime

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON friendly representation."""
        return {
            "kind": self.kind,
            "text": self.text,
            "assessment": list(self.assessment),
            "flags": list(self.flags),
            "body_line": self.body_line,
            "generated_at": self.generated_at.isoformat(),
        }


def _parse_time(value: str) -> tuple[int, int]:
    """Parse 'HH:MM' or 'HH:MM:SS' into (hour, minute)."""
    parts = value.split(":")
    return int(parts[0]), int(parts[1])


class HealthCoachManager:
    """Owns the data collection, AI call, scheduling and notifications."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the manager."""
        self.hass = hass
        self.entry = entry
        self.last_review: ReviewResult | None = None

    @property
    def config(self) -> dict[str, Any]:
        """Return the entry data merged with the options."""
        return {**self.entry.data, **self.entry.options}

    @property
    def signal(self) -> str:
        """Return the dispatcher signal for this entry."""
        return f"{SIGNAL_REVIEW_UPDATED}{self.entry.entry_id}"

    @property
    def days_tracked(self) -> int:
        """Return the number of days since the entry was created (at least 1)."""
        delta = dt_util.utcnow() - self.entry.created_at
        return max(1, delta.days + 1)

    def _entity(self, key: str) -> str | None:
        return self.config.get(key) or None

    def _float(self, key: str) -> float | None:
        entity_id = self._entity(key)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        try:
            return float(state.state)
        except ValueError:
            return None

    def _age_hours(self, key: str) -> float | None:
        entity_id = self._entity(key)
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None:
            return None
        return (dt_util.utcnow() - state.last_changed).total_seconds() / 3600

    def has_sleep_data(self) -> bool:
        """Return True when the sleep sensor currently has a value."""
        return self._float(CONF_SLEEP) is not None

    async def async_collect(self) -> tuple[Metrics, Baselines]:
        """Read the latest values and the rolling baselines."""
        exercise_entity = self._entity(CONF_EXERCISE)
        yesterday = (
            await async_previous_day_peak(self.hass, exercise_entity) if exercise_entity else None
        )
        metrics = Metrics(
            sleep_min=self._float(CONF_SLEEP),
            deep_min=self._float(CONF_DEEP),
            rem_min=self._float(CONF_REM),
            resting_hr=self._float(CONF_RHR),
            hrv=self._float(CONF_HRV),
            spo2=self._float(CONF_SPO2),
            weight_kg=self._float(CONF_WEIGHT),
            body_fat_pct=self._float(CONF_BODY_FAT),
            lean_mass_kg=self._float(CONF_LEAN),
            exercise_today_min=self._float(CONF_EXERCISE),
            exercise_yesterday_min=yesterday,
            weight_age_hours=self._age_hours(CONF_WEIGHT),
        )
        mapping = {
            key: entity
            for key, entity in {
                "sleep": self._entity(CONF_SLEEP),
                "resting_hr": self._entity(CONF_RHR),
                "hrv": self._entity(CONF_HRV),
                "weight": self._entity(CONF_WEIGHT),
                "body_fat": self._entity(CONF_BODY_FAT),
            }.items()
            if entity
        }
        means = await async_mean_baselines(self.hass, mapping, BASELINE_DAYS)
        baselines = Baselines(
            sleep_min=means.get("sleep"),
            resting_hr=means.get("resting_hr"),
            hrv=means.get("hrv"),
            weight_kg=means.get("weight"),
            body_fat_pct=means.get("body_fat"),
        )
        return metrics, baselines

    async def async_history_length(self) -> int:
        """Return the days of data: the longer of the entry age and the recorder history."""
        sleep_entity = self._entity(CONF_SLEEP)
        recorded = await async_history_days(self.hass, sleep_entity) if sleep_entity else 0
        return max(self.days_tracked, recorded)

    async def async_build(self, kind: str) -> tuple[Assessment, str]:
        """Return the assessment and the prompt for ``kind``."""
        metrics, baselines = await self.async_collect()
        height = self.config.get(CONF_HEIGHT, DEFAULT_HEIGHT_CM)
        days = await self.async_history_length()
        assessment = build_assessment(metrics, baselines, height, days)
        return assessment, build_prompt(kind, assessment, days)

    async def _async_ask(self, prompt: str) -> str:
        """Run the prompt on the configured AI Task entity."""
        try:
            response = await self.hass.services.async_call(
                "ai_task",
                "generate_data",
                {
                    "task_name": "Health review",
                    "instructions": prompt,
                    "entity_id": self.config[CONF_AI_TASK],
                },
                blocking=True,
                return_response=True,
            )
        except HomeAssistantError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="ai_task_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        text = str((response or {}).get("data", "")).strip()
        if not text:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="ai_task_empty")
        return text

    async def async_generate_review(
        self,
        kind: str = KIND_DAILY,
        *,
        notify: bool | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Generate a review and return it as a dict.

        With ``dry_run`` the assessment and prompt are returned and the AI Task
        entity is not called, nothing is stored and nothing is sent.
        """
        assessment, prompt = await self.async_build(kind)
        if dry_run:
            return {
                "kind": kind,
                "assessment": list(assessment.lines),
                "flags": list(assessment.flags),
                "body_line": assessment.body_line,
                "prompt": prompt,
            }
        ai_text = await self._async_ask(prompt)
        text = f"{ai_text}\n\n{assessment.body_line}" if assessment.body_line else ai_text
        result = ReviewResult(
            kind=kind,
            text=text,
            assessment=assessment.lines,
            flags=assessment.flags,
            body_line=assessment.body_line,
            generated_at=dt_util.utcnow(),
        )
        self.last_review = result
        async_dispatcher_send(self.hass, self.signal)
        self.hass.bus.async_fire(
            EVENT_REVIEW, {"entry_id": self.entry.entry_id, **result.as_dict()}
        )
        send = self.config.get(CONF_SEND_NOTIFICATION, True) if notify is None else notify
        if send:
            await self._async_notify(result)
        return result.as_dict()

    async def _async_notify(self, result: ReviewResult) -> None:
        """Send the review through the configured notify action."""
        action = self.config.get(CONF_NOTIFY_ACTION)
        if not action or "." not in action:
            return
        domain, service = action.split(".", 1)
        data: dict[str, Any] = {
            "title": (
                "Morning health review" if result.kind == KIND_DAILY else "Weekly health review"
            ),
            "message": result.text,
        }
        if url := self.config.get(CONF_NOTIFICATION_URL):
            data["data"] = {"url": url, "tag": DOMAIN}
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
        except HomeAssistantError as err:
            _LOGGER.warning("Could not send the review notification: %s", err)

    async def _async_scheduled(self, kind: str) -> None:
        """Run a scheduled review, skipping quietly if there is no sleep data."""
        if not self.has_sleep_data():
            _LOGGER.debug("Skipping scheduled %s review: no sleep data yet", kind)
            return
        try:
            await self.async_generate_review(kind)
        except HomeAssistantError as err:
            _LOGGER.warning("Scheduled %s review failed: %s", kind, err)

    @callback
    def async_schedule(self) -> Callable[[], None]:
        """Register the daily and weekly time triggers; return a cancel function."""
        cancels: list[Callable[[], None]] = []
        cfg = self.config

        if cfg.get(CONF_DAILY_ENABLED, True):
            hour, minute = _parse_time(cfg.get(CONF_DAILY_TIME, DEFAULT_DAILY_TIME))

            async def _daily(_now: datetime) -> None:
                await self._async_scheduled(KIND_DAILY)

            cancels.append(
                async_track_time_change(self.hass, _daily, hour=hour, minute=minute, second=0)
            )

        if cfg.get(CONF_WEEKLY_ENABLED, True):
            hour, minute = _parse_time(cfg.get(CONF_WEEKLY_TIME, DEFAULT_WEEKLY_TIME))
            weekday = WEEKDAYS.index(cfg.get(CONF_WEEKLY_DAY, DEFAULT_WEEKLY_DAY))

            async def _weekly(now: datetime) -> None:
                if dt_util.as_local(now).weekday() == weekday:
                    await self._async_scheduled(KIND_WEEKLY)

            cancels.append(
                async_track_time_change(self.hass, _weekly, hour=hour, minute=minute, second=0)
            )

        @callback
        def _cancel() -> None:
            for cancel in cancels:
                cancel()

        return _cancel
