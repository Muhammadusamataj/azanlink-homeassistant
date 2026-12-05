"""Sensors: the next azan, the next event, and today's time for each prayer."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AzanLinkCoordinator
from .planner import PRAYERS


def device_info(entry_id: str, place: str | None) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name="AzanLink",
        manufacturer="AzanLink",
        model=place or "Prayer times",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url="https://azanlink.live/account",
    )


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: AzanLinkCoordinator = entry.runtime_data
    entities: list[SensorEntity] = [NextAzanSensor(coordinator), NextEventSensor(coordinator)]
    entities += [PrayerTimeSensor(coordinator, p) for p in PRAYERS]
    async_add_entities(entities)


class _Base(CoordinatorEntity[AzanLinkCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: AzanLinkCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = device_info(coordinator.entry.entry_id, coordinator.data.place if coordinator.data else None)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # "Next" moves on as time passes, not only when the plan is fetched.
        self.async_on_remove(async_track_time_interval(self.hass, self._tick, timedelta(minutes=1)))

    @callback
    def _tick(self, _now: datetime) -> None:
        self.async_write_ha_state()


class NextAzanSensor(_Base):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:mosque"

    def __init__(self, coordinator: AzanLinkCoordinator) -> None:
        super().__init__(coordinator, "next_azan")

    def _event(self):
        plan = self.coordinator.data
        return plan.next_of(datetime.now(timezone.utc), "azan") if plan else None

    @property
    def native_value(self):
        e = self._event()
        return e.at if e else None

    @property
    def extra_state_attributes(self):
        e = self._event()
        return {"prayer": e.prayer, "title": e.title, "audio": [a.url for a in e.playable()]} if e else None


class NextEventSensor(_Base):
    """The next thing AzanLink does: an azan, a reminder or a Quran/adhkar schedule."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:bell-ring"

    def __init__(self, coordinator: AzanLinkCoordinator) -> None:
        super().__init__(coordinator, "next_event")

    def _event(self):
        plan = self.coordinator.data
        upcoming = plan.upcoming(datetime.now(timezone.utc)) if plan else []
        return upcoming[0] if upcoming else None

    @property
    def native_value(self):
        e = self._event()
        return e.at if e else None

    @property
    def extra_state_attributes(self):
        e = self._event()
        return e.as_event_data() if e else None


class PrayerTimeSensor(_Base):
    """Today's azan time for one prayer (with the user's ± minutes and masjid times applied)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-outline"

    def __init__(self, coordinator: AzanLinkCoordinator, prayer: str) -> None:
        super().__init__(coordinator, prayer.lower())
        self._prayer = prayer

    @property
    def native_value(self):
        plan = self.coordinator.data
        if not plan:
            return None
        return plan.today_times(datetime.now(timezone.utc)).get(self._prayer)
