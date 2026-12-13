"""On while an azan is playing (for a few minutes after it starts) — for automations."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import AZAN_ON_MINUTES
from .coordinator import AzanLinkCoordinator
from .sensor import device_info


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([AzanPlayingSensor(entry.runtime_data)])


class AzanPlayingSensor(CoordinatorEntity[AzanLinkCoordinator], BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "azan_playing"
    _attr_icon = "mdi:mosque"

    def __init__(self, coordinator: AzanLinkCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_azan_playing"
        self._attr_device_info = device_info(coordinator.entry.entry_id, coordinator.data.place if coordinator.data else None)
        self._until: datetime | None = None
        self._prayer: str | None = None
        self._unsub_later = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.coordinator.listeners_fired.append(self._fired)
        self.async_on_remove(self._remove_listener)

    @callback
    def _remove_listener(self) -> None:
        if self._fired in self.coordinator.listeners_fired:
            self.coordinator.listeners_fired.remove(self._fired)
        if self._unsub_later is not None:
            self._unsub_later()
            self._unsub_later = None

    @callback
    def _fired(self, event) -> None:
        if event.type != "azan":
            return
        self._until = datetime.now(timezone.utc) + timedelta(minutes=AZAN_ON_MINUTES)
        self._prayer = event.prayer
        self.async_write_ha_state()
        if self._unsub_later is not None:
            self._unsub_later()
        self._unsub_later = async_call_later(self.hass, AZAN_ON_MINUTES * 60 + 1, self._clear)

    @callback
    def _clear(self, _now) -> None:
        self._unsub_later = None
        self.async_write_ha_state()

    @property
    def is_on(self) -> bool:
        return self._until is not None and datetime.now(timezone.utc) < self._until

    @property
    def extra_state_attributes(self):
        return {"prayer": self._prayer} if self._prayer else None
