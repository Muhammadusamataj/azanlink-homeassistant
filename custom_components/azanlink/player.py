"""Plays the azan on Home Assistant speakers at a chosen volume, then puts the volume back."""
from __future__ import annotations

import asyncio
import logging

from homeassistant.components.media_player import ATTR_MEDIA_VOLUME_LEVEL
from homeassistant.const import STATE_PLAYING
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event

from .planner import AudioItem

_LOGGER = logging.getLogger(__name__)
RESTORE_AFTER_S = 3 * 3600  # give up waiting for the end after 3 hours


async def play_on(hass: HomeAssistant, players: list[str], items: list[AudioItem], volume_percent: int) -> None:
    """Every chosen speaker plays the items in order; volume 0 = leave it as it is."""
    results = await asyncio.gather(
        *(_play_one(hass, player, items, volume_percent) for player in players), return_exceptions=True
    )
    for result in results:
        if isinstance(result, Exception):
            _LOGGER.warning("AzanLink: playback failed: %s", result)


async def _play_one(hass: HomeAssistant, player: str, items: list[AudioItem], volume_percent: int) -> None:
    state = hass.states.get(player)
    if state is None:
        _LOGGER.warning("AzanLink: %s not found", player)
        return
    before = state.attributes.get(ATTR_MEDIA_VOLUME_LEVEL)
    if volume_percent > 0:
        await hass.services.async_call(
            "media_player", "volume_set", {"entity_id": player, "volume_level": volume_percent / 100}, blocking=True
        )
    for i, item in enumerate(items):
        data = {
            "entity_id": player,
            "media_content_id": item.url,
            "media_content_type": "music",
            "extra": {"title": item.title},
        }
        if i > 0:
            data["enqueue"] = "add"  # dua / the next surah after the first recording
        try:
            await hass.services.async_call("media_player", "play_media", data, blocking=True)
        except Exception as err:  # noqa: BLE001 — some speakers don't queue; the first item still plays
            _LOGGER.warning("AzanLink: %s could not play %s: %s", player, item.title, err)
            if i == 0:
                return
    if volume_percent > 0 and before is not None:
        _restore_when_done(hass, player, float(before))


@callback
def _restore_when_done(hass: HomeAssistant, player: str, volume: float) -> None:
    """Puts the old volume back once the speaker stops playing (or after 3 hours)."""
    unsubs = []
    # The speaker may already be playing by now (the play_media calls above are blocking), so
    # seed from its current state - otherwise the old volume is only restored after 3 hours.
    now = hass.states.get(player)
    started = {"playing": bool(now and now.state == STATE_PLAYING)}

    async def restore() -> None:
        for unsub in unsubs:
            unsub()
        unsubs.clear()
        await hass.services.async_call("media_player", "volume_set", {"entity_id": player, "volume_level": volume})

    @callback
    def changed(event: Event) -> None:
        new = event.data.get("new_state")
        if new is None:
            return
        if new.state == STATE_PLAYING:
            started["playing"] = True
        elif started["playing"]:
            hass.async_create_task(restore())

    unsubs.append(async_track_state_change_event(hass, [player], changed))
    unsubs.append(hass.loop.call_later(RESTORE_AFTER_S, lambda: hass.async_create_task(restore())).cancel)
