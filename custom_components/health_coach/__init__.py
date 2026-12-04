"""The Health Coach integration.

Turns Apple Health (or any other) sensors in Home Assistant into a daily and
weekly health review written by an AI Task entity, ideally a local model.
"""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .assessment import KIND_DAILY, KINDS
from .const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_DRY_RUN,
    ATTR_KIND,
    ATTR_NOTIFY,
    DOMAIN,
    SERVICE_GENERATE_REVIEW,
)
from .manager import HealthCoachManager

PLATFORMS = ["sensor"]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type HealthCoachConfigEntry = ConfigEntry[HealthCoachManager]

SERVICE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Optional(ATTR_KIND, default=KIND_DAILY): vol.In(KINDS),
        vol.Optional(ATTR_NOTIFY): cv.boolean,
        vol.Optional(ATTR_DRY_RUN, default=False): cv.boolean,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's service."""

    async def _generate_review(call: ServiceCall) -> ServiceResponse:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entries:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_entry")
        entry_id = call.data.get(ATTR_CONFIG_ENTRY_ID)
        if entry_id is not None:
            matches = [entry for entry in entries if entry.entry_id == entry_id]
            if not matches:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="unknown_entry",
                    translation_placeholders={"entry_id": entry_id},
                )
            entry = matches[0]
        elif len(entries) == 1:
            entry = entries[0]
        else:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="entry_required"
            )
        manager: HealthCoachManager = entry.runtime_data
        return await manager.async_generate_review(
            call.data[ATTR_KIND],
            notify=call.data.get(ATTR_NOTIFY),
            dry_run=call.data[ATTR_DRY_RUN],
        )

    hass.services.async_register(
        DOMAIN,
        SERVICE_GENERATE_REVIEW,
        _generate_review,
        schema=SERVICE_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HealthCoachConfigEntry) -> bool:
    """Set up Health Coach from a config entry."""
    manager = HealthCoachManager(hass, entry)
    entry.runtime_data = manager
    entry.async_on_unload(manager.async_schedule())
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HealthCoachConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
