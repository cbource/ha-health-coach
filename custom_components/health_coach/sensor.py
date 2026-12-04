"""Sensor platform for Health Coach."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .manager import HealthCoachManager, ReviewResult

if TYPE_CHECKING:
    from . import HealthCoachConfigEntry

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HealthCoachConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the review sensor."""
    async_add_entities([HealthCoachReviewSensor(entry.runtime_data)])


class HealthCoachReviewSensor(SensorEntity, RestoreEntity):
    """Holds the latest review: state is when it was written, text is an attribute."""

    _attr_has_entity_name = True
    _attr_translation_key = "review"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_should_poll = False

    def __init__(self, manager: HealthCoachManager) -> None:
        """Initialize the sensor."""
        self._manager = manager
        entry_id = manager.entry.entry_id
        self._attr_unique_id = f"{entry_id}_review"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Health Coach",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> datetime | None:
        """Return when the latest review was written."""
        review = self._manager.last_review
        return review.generated_at if review else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the review text and the computed assessment."""
        review = self._manager.last_review
        if review is None:
            return None
        return {
            "kind": review.kind,
            "text": review.text,
            "body_line": review.body_line,
            "assessment": list(review.assessment),
            "flags": list(review.flags),
        }

    async def async_added_to_hass(self) -> None:
        """Restore the last review and listen for new ones."""
        await super().async_added_to_hass()
        if self._manager.last_review is None and (last := await self.async_get_last_state()):
            generated = dt_util.parse_datetime(last.state)
            text = last.attributes.get("text")
            if generated is not None and text:
                self._manager.last_review = ReviewResult(
                    kind=last.attributes.get("kind", "daily"),
                    text=text,
                    assessment=tuple(last.attributes.get("assessment", ())),
                    flags=tuple(last.attributes.get("flags", ())),
                    body_line=last.attributes.get("body_line", ""),
                    generated_at=generated,
                )
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self._manager.signal, self._handle_update)
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
