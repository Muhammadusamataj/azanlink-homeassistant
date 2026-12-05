"""AzanLink for Home Assistant: your AzanLink prayer times, azan and Quran schedules as
sensors and events, and (optionally) the azan played on your own speakers."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import api
from .const import CONF_TOKEN
from .coordinator import AzanLinkCoordinator

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]

type AzanLinkConfigEntry = ConfigEntry[AzanLinkCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: AzanLinkConfigEntry) -> bool:
    coordinator = AzanLinkCoordinator(hass, entry)
    await coordinator.async_load_saved()
    if coordinator.data is None:
        await coordinator.async_config_entry_first_refresh()
    else:
        # Saved plan first (starts offline too), fresh one in the background.
        entry.async_create_background_task(hass, coordinator.async_refresh(), "azanlink refresh")
    entry.runtime_data = coordinator
    entry.async_on_unload(coordinator.cancel_timers)
    entry.async_on_unload(entry.add_update_listener(_options_changed))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _options_changed(hass: HomeAssistant, entry: AzanLinkConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: AzanLinkConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Removing the integration also removes it from the website's connected devices."""
    await api.unpair(async_get_clientsession(hass), entry.data[CONF_TOKEN])
