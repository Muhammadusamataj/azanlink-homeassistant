"""Connect Home Assistant to an AzanLink account with the code from azanlink.live/account."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
)

from . import api
from .const import CONF_PLAY_TYPES, CONF_PLAYERS, CONF_TOKEN, CONF_VOLUME, DOMAIN, PLAY_TYPES

CODE_SCHEMA = vol.Schema({vol.Required("code"): str})


class AzanLinkConfigFlow(ConfigFlow, domain=DOMAIN):
    """Step 1 (and re-connect): type the 6-character code."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            code = "".join(c for c in user_input["code"] if c.isalnum()).upper()
            if len(code) != 6:
                errors["code"] = "bad_code"
            else:
                try:
                    token = await api.pair(async_get_clientsession(self.hass), code)
                except api.AzanLinkError as err:
                    # Only a rejected code (400) means the code itself was wrong; a 5xx or a
                    # timeout means the server is down and the code may still be fine.
                    errors["code" if err.status == 400 else "base"] = (
                        "code_rejected" if err.status == 400 else "cannot_connect"
                    )
                except Exception:  # noqa: BLE001
                    errors["base"] = "cannot_connect"
                else:
                    if self.source == "reauth":
                        return self.async_update_reload_and_abort(self._get_reauth_entry(), data={CONF_TOKEN: token})
                    return self.async_create_entry(title="AzanLink", data={CONF_TOKEN: token})
        return self.async_show_form(step_id="user", data_schema=CODE_SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """The connection was removed on the website: ask for a new code."""
        return await self.async_step_user()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return AzanLinkOptionsFlow()


class AzanLinkOptionsFlow(OptionsFlow):
    """Which speakers play by themselves, at what volume, and what kinds of events."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        # Version-proof: older HA OptionsFlow has no config_entry, newer ones do.
        entry = getattr(self, "config_entry", None) or self.hass.config_entries.async_get_entry(self.handler)
        current = entry.options if entry else {}
        schema = vol.Schema(
            {
                vol.Optional(CONF_PLAYERS, default=current.get(CONF_PLAYERS, [])): EntitySelector(
                    EntitySelectorConfig(domain="media_player", multiple=True)
                ),
                vol.Optional(CONF_VOLUME, default=current.get(CONF_VOLUME, 0)): NumberSelector(
                    NumberSelectorConfig(min=0, max=100, step=5, mode=NumberSelectorMode.SLIDER, unit_of_measurement="%")
                ),
                vol.Optional(CONF_PLAY_TYPES, default=current.get(CONF_PLAY_TYPES, PLAY_TYPES)): SelectSelector(
                    SelectSelectorConfig(options=PLAY_TYPES, multiple=True, translation_key="play_types")
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
