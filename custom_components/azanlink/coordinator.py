"""Keeps the AzanLink plan and fires each azan, reminder and schedule at its minute."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import api
from .const import CONF_PLAY_TYPES, CONF_PLAYERS, CONF_TOKEN, CONF_VOLUME, DOMAIN, EVENT, PLAY_TYPES, REFRESH_MINUTES, SCHEDULE_AHEAD_HOURS
from .planner import Plan, PlanEvent, parse_plan
from .player import play_on

_LOGGER = logging.getLogger(__name__)


class AzanLinkCoordinator(DataUpdateCoordinator[Plan]):
    """Fetches the plan every hour; on a failed fetch the saved plan keeps the azan going."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(minutes=REFRESH_MINUTES), config_entry=entry)
        self.entry = entry
        self._store: Store[dict] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.plan")
        self._raw: dict | None = None
        self._timers: list[CALLBACK_TYPE] = []
        self.last_fired: PlanEvent | None = None
        self.listeners_fired: list = []  # entities that react when something fires

    async def async_load_saved(self) -> None:
        """Start from the plan saved on disk (works with no internet at all)."""
        saved = await self._store.async_load()
        if saved:
            try:
                plan = parse_plan(saved)
            except Exception:  # noqa: BLE001 — a corrupt saved plan must not block every startup
                _LOGGER.warning("AzanLink: the saved plan is unreadable, fetching a new one")
                return
            self._raw = saved
            self._schedule(plan)  # alarms from the saved plan, even if the next fetch fails
            self.async_set_updated_data(plan)

    async def _async_update_data(self) -> Plan:
        session = async_get_clientsession(self.hass)
        try:
            raw = await api.fetch_plan(session, self.entry.data[CONF_TOKEN])
        except api.NotConnected as err:
            raise ConfigEntryAuthFailed("The connection was removed on azanlink.live") from err
        except Exception as err:  # noqa: BLE001 — offline, DNS, timeouts: keep the saved plan
            if self._raw is not None:
                try:
                    plan = parse_plan(self._raw)
                except Exception:  # noqa: BLE001
                    self._raw = None
                else:
                    _LOGGER.warning("AzanLink: using the saved plan (%s)", err)
                    self._schedule(plan)
                    return plan
            raise UpdateFailed(str(err)) from err
        try:
            plan = parse_plan(raw)
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(f"Unreadable plan: {err}") from err
        if not plan.events and not plan.days and not plan.needs_setup:
            # Validate before saving: an empty answer must keep the previous plan and timers.
            raise UpdateFailed("The server returned an empty plan")
        self._raw = raw
        await self._store.async_save(raw)
        self._schedule(plan)
        return plan

    # ---- timers ---------------------------------------------------------------------------

    @callback
    def _schedule(self, plan: Plan) -> None:
        self.cancel_timers()
        now = datetime.now(timezone.utc)
        for event in plan.upcoming(now, within_s=SCHEDULE_AHEAD_HOURS * 3600):
            self._timers.append(async_track_point_in_utc_time(self.hass, self._make_fire(event), event.at))

    def _make_fire(self, event: PlanEvent):
        @callback
        def _fire(_now: datetime) -> None:
            self.hass.async_create_task(self._async_fire(event))

        return _fire

    async def _async_fire(self, event: PlanEvent) -> None:
        self.last_fired = event
        self.hass.bus.async_fire(EVENT, event.as_event_data())
        for listener in list(self.listeners_fired):
            listener(event)
        options = self.entry.options
        players = options.get(CONF_PLAYERS) or []
        if players and event.type in options.get(CONF_PLAY_TYPES, PLAY_TYPES) and event.playable():
            await play_on(self.hass, players, event.playable(), int(options.get(CONF_VOLUME, 0) or 0))

    @callback
    def cancel_timers(self) -> None:
        for cancel in self._timers:
            cancel()
        self._timers.clear()
