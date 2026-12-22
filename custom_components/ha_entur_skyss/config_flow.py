"""Config flow for Entur Skyss integration."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import EnturApiError, async_fetch_stop, async_search_stops
from .const import (
    CONF_FROM_ID,
    CONF_FROM_NAME,
    CONF_LONG_WAIT_MINUTES,
    CONF_MAX_DEPARTURES,
    CONF_MAX_TRIPS,
    CONF_NAME,
    CONF_STOP_ID,
    CONF_STOP_NAME,
    CONF_TICKET_MINUTES,
    CONF_TIGHT_MINUTES,
    CONF_TO_ID,
    CONF_TO_NAME,
    CONF_TYPE,
    DEFAULT_LONG_WAIT_MINUTES,
    DEFAULT_MAX_DEPARTURES,
    DEFAULT_MAX_TRIPS,
    DEFAULT_TICKET_MINUTES,
    DEFAULT_TIGHT_MINUTES,
    DOMAIN,
    TYPE_DEPARTURES,
    TYPE_TRIP,
)

VALID_PREFIXES = ("NSR:StopPlace:", "NSR:Quay:", "SKY:Quay:")

CONF_FROM_QUERY = "from_query"
CONF_TO_QUERY = "to_query"


def _stop_select(stops: list[dict]) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=[SelectOptionDict(value=s["id"], label=s["label"]) for s in stops],
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


def _trip_settings_schema(values: dict[str, Any]) -> dict:
    """Settings shared by trip setup and trip options."""
    return {
        vol.Optional(
            CONF_MAX_TRIPS, default=values.get(CONF_MAX_TRIPS, DEFAULT_MAX_TRIPS)
        ): vol.All(int, vol.Range(min=1, max=10)),
        vol.Optional(
            CONF_TIGHT_MINUTES, default=values.get(CONF_TIGHT_MINUTES, DEFAULT_TIGHT_MINUTES)
        ): vol.All(int, vol.Range(min=0, max=60)),
        vol.Optional(
            CONF_LONG_WAIT_MINUTES,
            default=values.get(CONF_LONG_WAIT_MINUTES, DEFAULT_LONG_WAIT_MINUTES),
        ): vol.All(int, vol.Range(min=5, max=600)),
        vol.Optional(
            CONF_TICKET_MINUTES, default=values.get(CONF_TICKET_MINUTES, DEFAULT_TICKET_MINUTES)
        ): vol.All(int, vol.Range(min=0, max=1440)),
    }


class EnturSkyssConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Entur Skyss."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._from_stops: list[dict] = []
        self._to_stops: list[dict] = []

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> EnturSkyssOptionsFlow:
        """Create the options flow."""
        return EnturSkyssOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose what to add: a departure board or a trip."""
        return self.async_show_menu(
            step_id="user", menu_options=[TYPE_DEPARTURES, TYPE_TRIP]
        )

    async def async_step_departures(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Departure board for one stop or quay."""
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
                                CONF_TYPE: TYPE_DEPARTURES,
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
            step_id="departures",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_trip(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Trip, step 1: search for the start and end stops by name."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                self._from_stops = await async_search_stops(
                    self.hass, user_input[CONF_FROM_QUERY]
                )
                self._to_stops = await async_search_stops(
                    self.hass, user_input[CONF_TO_QUERY]
                )
            except EnturApiError:
                errors["base"] = "cannot_connect"
            else:
                if not self._from_stops:
                    errors[CONF_FROM_QUERY] = "no_stops_found"
                if not self._to_stops:
                    errors[CONF_TO_QUERY] = "no_stops_found"
                if not errors:
                    return await self.async_step_trip_pick()

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_FROM_QUERY, default=(user_input or {}).get(CONF_FROM_QUERY, "")
                ): str,
                vol.Required(
                    CONF_TO_QUERY, default=(user_input or {}).get(CONF_TO_QUERY, "")
                ): str,
            }
        )
        return self.async_show_form(step_id="trip", data_schema=schema, errors=errors)

    async def async_step_trip_pick(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Trip, step 2: pick the exact stops and settings."""
        errors: dict[str, str] = {}

        if user_input is not None and CONF_FROM_ID in user_input:
            from_id, to_id = user_input[CONF_FROM_ID], user_input[CONF_TO_ID]
            if from_id == to_id:
                errors["base"] = "same_stop"
            else:
                from_name = next(s["name"] for s in self._from_stops if s["id"] == from_id)
                to_name = next(s["name"] for s in self._to_stops if s["id"] == to_id)
                name = user_input.get(CONF_NAME, "").strip() or f"{from_name} – {to_name}"

                await self.async_set_unique_id(f"trip_{from_id}_{to_id}")
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_TYPE: TYPE_TRIP,
                        CONF_FROM_ID: from_id,
                        CONF_FROM_NAME: from_name,
                        CONF_TO_ID: to_id,
                        CONF_TO_NAME: to_name,
                        CONF_NAME: name,
                        CONF_MAX_TRIPS: user_input[CONF_MAX_TRIPS],
                        CONF_TIGHT_MINUTES: user_input[CONF_TIGHT_MINUTES],
                        CONF_LONG_WAIT_MINUTES: user_input[CONF_LONG_WAIT_MINUTES],
                        CONF_TICKET_MINUTES: user_input[CONF_TICKET_MINUTES],
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_FROM_ID, default=self._from_stops[0]["id"]
                ): _stop_select(self._from_stops),
                vol.Required(
                    CONF_TO_ID, default=self._to_stops[0]["id"]
                ): _stop_select(self._to_stops),
                vol.Optional(CONF_NAME, default=""): str,
                **_trip_settings_schema({}),
            }
        )
        return self.async_show_form(step_id="trip_pick", data_schema=schema, errors=errors)


class EnturSkyssOptionsFlow(config_entries.OptionsFlow):
    """Handle options for an existing Entur Skyss entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if self.config_entry.data.get(CONF_TYPE) == TYPE_TRIP:
            return await self.async_step_trip(user_input)
        return await self.async_step_departures(user_input)

    async def async_step_departures(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Options for a departure board."""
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

        return self.async_show_form(step_id="departures", data_schema=schema)

    async def async_step_trip(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Options for a trip: name and thresholds (the stops are fixed)."""
        if user_input is not None:
            name = user_input.get(CONF_NAME, "").strip() or self.config_entry.data[CONF_NAME]
            user_input[CONF_NAME] = name
            # Keep the entry title in step with the display name
            self.hass.config_entries.async_update_entry(self.config_entry, title=name)
            return self.async_create_entry(title="", data=user_input)

        current = {**self.config_entry.data, **self.config_entry.options}
        schema = vol.Schema(
            {
                vol.Optional(CONF_NAME, default=current.get(CONF_NAME, "")): str,
                **_trip_settings_schema(current),
            }
        )
        return self.async_show_form(step_id="trip", data_schema=schema)
