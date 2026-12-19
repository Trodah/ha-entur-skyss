"""Config flow for Entur Skyss integration."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

from .api import EnturApiError, async_fetch_stop
from .const import (
    CONF_MAX_DEPARTURES,
    CONF_STOP_ID,
    CONF_STOP_NAME,
    DEFAULT_MAX_DEPARTURES,
    DOMAIN,
)

VALID_PREFIXES = ("NSR:StopPlace:", "NSR:Quay:", "SKY:Quay:")


class EnturSkyssConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Entur Skyss."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> EnturSkyssOptionsFlow:
        """Create the options flow."""
        return EnturSkyssOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            stop_id = user_input[CONF_STOP_ID].strip()

            if not any(stop_id.startswith(p) for p in VALID_PREFIXES):
                errors[CONF_STOP_ID] = "invalid_stop_id"
            else:
                try:
                    stop = await async_fetch_stop(self.hass, stop_id, "name")
                except EnturApiError:
                    errors["base"] = "cannot_connect"
                else:
                    if stop is None:
                        errors[CONF_STOP_ID] = "stop_not_found"
                    else:
                        stop_name = (
                            user_input.get(CONF_STOP_NAME, "").strip()
                            or stop.get("name")
                            or stop_id
                        )

                        await self.async_set_unique_id(stop_id)
                        self._abort_if_unique_id_configured()

                        return self.async_create_entry(
                            title=stop_name,
                            data={
                                CONF_STOP_ID: stop_id,
                                CONF_STOP_NAME: stop_name,
                                CONF_MAX_DEPARTURES: user_input.get(
                                    CONF_MAX_DEPARTURES, DEFAULT_MAX_DEPARTURES
                                ),
                            },
                        )

        schema = vol.Schema(
            {
                vol.Required(CONF_STOP_ID): str,
                vol.Optional(CONF_STOP_NAME): str,
                vol.Optional(
                    CONF_MAX_DEPARTURES, default=DEFAULT_MAX_DEPARTURES
                ): vol.All(int, vol.Range(min=1, max=20)),
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )


class EnturSkyssOptionsFlow(config_entries.OptionsFlow):
    """Handle options for an existing Entur Skyss entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage the options."""
        if user_input is not None:
            stop_name = user_input.get(CONF_STOP_NAME, "").strip()
            if not stop_name:
                stop_name = self.config_entry.data.get(
                    CONF_STOP_NAME, self.config_entry.data[CONF_STOP_ID]
                )
            user_input[CONF_STOP_NAME] = stop_name
            return self.async_create_entry(title="", data=user_input)

        current_name = self.config_entry.options.get(
            CONF_STOP_NAME,
            self.config_entry.data.get(CONF_STOP_NAME, ""),
        )
        current_max_departures = self.config_entry.options.get(
            CONF_MAX_DEPARTURES,
            self.config_entry.data.get(CONF_MAX_DEPARTURES, DEFAULT_MAX_DEPARTURES),
        )

        schema = vol.Schema(
            {
                vol.Optional(CONF_STOP_NAME, default=current_name): str,
                vol.Optional(
                    CONF_MAX_DEPARTURES, default=current_max_departures
                ): vol.All(int, vol.Range(min=1, max=20)),
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)
