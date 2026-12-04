"""Config flow for Health Coach."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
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
    WEEKDAYS,
)

_SENSOR = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
_AI_TASK = selector.EntitySelector(selector.EntitySelectorConfig(domain="ai_task"))
_HEIGHT = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=100,
        max=250,
        step=1,
        mode=selector.NumberSelectorMode.BOX,
        unit_of_measurement="cm",
    )
)
_TEXT = selector.TextSelector()
_BOOL = selector.BooleanSelector()
_TIME = selector.TimeSelector()
_WEEKDAY = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=list(WEEKDAYS),
        mode=selector.SelectSelectorMode.DROPDOWN,
        translation_key="weekday",
    )
)


def _valid_action(hass: HomeAssistant, action: str) -> bool:
    """Return True when ``action`` looks like 'domain.service' and exists."""
    if "." not in action:
        return False
    domain, service = action.split(".", 1)
    return hass.services.has_service(domain, service)


def _user_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    """Return the schema for the first setup step."""
    d = defaults or {}

    def optional(key: str) -> vol.Optional:
        if key in d:
            return vol.Optional(key, description={"suggested_value": d[key]})
        return vol.Optional(key)

    return vol.Schema(
        {
            vol.Required(CONF_SLEEP, default=d.get(CONF_SLEEP, vol.UNDEFINED)): _SENSOR,
            optional(CONF_DEEP): _SENSOR,
            optional(CONF_REM): _SENSOR,
            optional(CONF_RHR): _SENSOR,
            optional(CONF_HRV): _SENSOR,
            optional(CONF_SPO2): _SENSOR,
            optional(CONF_WEIGHT): _SENSOR,
            optional(CONF_BODY_FAT): _SENSOR,
            optional(CONF_LEAN): _SENSOR,
            optional(CONF_EXERCISE): _SENSOR,
            vol.Required(CONF_AI_TASK, default=d.get(CONF_AI_TASK, vol.UNDEFINED)): _AI_TASK,
            vol.Required(CONF_HEIGHT, default=d.get(CONF_HEIGHT, DEFAULT_HEIGHT_CM)): _HEIGHT,
            optional(CONF_NOTIFY_ACTION): _TEXT,
        }
    )


class HealthCoachConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Health Coach."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle the first step: map sensors, pick the AI Task entity."""
        errors: dict[str, str] = {}
        if user_input is not None:
            cleaned = {k: v for k, v in user_input.items() if v not in (None, "")}
            action = cleaned.get(CONF_NOTIFY_ACTION)
            if action and not _valid_action(self.hass, action):
                errors[CONF_NOTIFY_ACTION] = "unknown_notify_action"
            else:
                await self.async_set_unique_id(cleaned[CONF_SLEEP])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Health Coach", data=cleaned)
        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> HealthCoachOptionsFlow:
        """Return the options flow."""
        return HealthCoachOptionsFlow()


class HealthCoachOptionsFlow(OptionsFlowWithReload):
    """Edit the schedule, notification and AI settings."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage the options."""
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            action = user_input.get(CONF_NOTIFY_ACTION)
            if action and not _valid_action(self.hass, action):
                errors[CONF_NOTIFY_ACTION] = "unknown_notify_action"
            else:
                return self.async_create_entry(
                    data={k: v for k, v in user_input.items() if v not in (None, "")}
                )

        def suggested(key: str, fallback: Any = None) -> dict[str, Any]:
            value = current.get(key, fallback)
            return {"suggested_value": value} if value is not None else {}

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_AI_TASK, default=current.get(CONF_AI_TASK, vol.UNDEFINED)
                ): _AI_TASK,
                vol.Required(
                    CONF_HEIGHT, default=current.get(CONF_HEIGHT, DEFAULT_HEIGHT_CM)
                ): _HEIGHT,
                vol.Required(
                    CONF_DAILY_ENABLED, default=current.get(CONF_DAILY_ENABLED, True)
                ): _BOOL,
                vol.Required(
                    CONF_DAILY_TIME,
                    default=current.get(CONF_DAILY_TIME, DEFAULT_DAILY_TIME),
                ): _TIME,
                vol.Required(
                    CONF_WEEKLY_ENABLED, default=current.get(CONF_WEEKLY_ENABLED, True)
                ): _BOOL,
                vol.Required(
                    CONF_WEEKLY_DAY,
                    default=current.get(CONF_WEEKLY_DAY, DEFAULT_WEEKLY_DAY),
                ): _WEEKDAY,
                vol.Required(
                    CONF_WEEKLY_TIME,
                    default=current.get(CONF_WEEKLY_TIME, DEFAULT_WEEKLY_TIME),
                ): _TIME,
                vol.Required(
                    CONF_SEND_NOTIFICATION,
                    default=current.get(CONF_SEND_NOTIFICATION, True),
                ): _BOOL,
                vol.Optional(CONF_NOTIFY_ACTION, description=suggested(CONF_NOTIFY_ACTION)): _TEXT,
                vol.Optional(
                    CONF_NOTIFICATION_URL, description=suggested(CONF_NOTIFICATION_URL)
                ): _TEXT,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
