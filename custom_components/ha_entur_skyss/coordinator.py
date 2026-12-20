"""Data update coordinator for Entur Skyss."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import EnturApiError, async_fetch_stop
from .const import (
    CONF_MAX_DEPARTURES,
    CONF_STOP_ID,
    DEFAULT_MAX_DEPARTURES,
    DOMAIN,
    MAX_FAILED_UPDATES,
    SCAN_INTERVAL_SECONDS,
)

_LOGGER = logging.getLogger(__name__)

DEPARTURE_FIELDS = """
    estimatedCalls(numberOfDepartures: %d) {
      expectedDepartureTime
      destinationDisplay { frontText }
      serviceJourney { line { publicCode transportMode } }
    }
"""


def _minutes_until(departure_time: str) -> int:
    """Return whole minutes until an ISO 8601 time."""
    delta = datetime.fromisoformat(departure_time) - dt_util.utcnow()
    return int(delta.total_seconds() / 60)


def _parse_departures(stop: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert an API response to the format of the `departures` attribute."""
    return [
        {
            "line": call["serviceJourney"]["line"]["publicCode"],
            "mode": call["serviceJourney"]["line"]["transportMode"],
            "destination": call["destinationDisplay"]["frontText"],
            "departure_time": call["expectedDepartureTime"],
            "minutes": _minutes_until(call["expectedDepartureTime"]),
        }
        for call in stop["estimatedCalls"]
    ]


def _refresh_cached(departures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Recalculate minutes for earlier departures and drop those that have left."""
    now = dt_util.utcnow()
    return [
        {**dep, "minutes": _minutes_until(dep["departure_time"])}
        for dep in departures
        if datetime.fromisoformat(dep["departure_time"]) >= now
    ]


class EnturSkyssCoordinator(DataUpdateCoordinator[list[dict[str, Any]]]):
    """Fetch departures, tolerating short API outages."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        self._stop_id: str = entry.data[CONF_STOP_ID]
        self._max_departures: int = entry.options.get(
            CONF_MAX_DEPARTURES,
            entry.data.get(CONF_MAX_DEPARTURES, DEFAULT_MAX_DEPARTURES),
        )
        self._failed_updates = 0
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {self._stop_id}",
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )

    async def _async_update_data(self) -> list[dict[str, Any]]:
        """Fetch departures, or reuse the previous ones during a short outage."""
        try:
            departures = await self._async_fetch_departures()
        except EnturApiError as err:
            self._failed_updates += 1
            if self.data is None or self._failed_updates >= MAX_FAILED_UPDATES:
                raise UpdateFailed(f"Entur API error: {err}") from err
            _LOGGER.debug("Entur API error, keeping earlier departures: %s", err)
            return _refresh_cached(self.data)

        self._failed_updates = 0
        return departures

    async def _async_fetch_departures(self) -> list[dict[str, Any]]:
        """Fetch and parse departures from the API."""
        stop = await async_fetch_stop(
            self.hass, self._stop_id, DEPARTURE_FIELDS % self._max_departures
        )
        if stop is None:
            raise EnturApiError(f"No stop data for {self._stop_id}")
        try:
            return _parse_departures(stop)
        except (KeyError, TypeError, ValueError) as err:
            raise EnturApiError(f"Unexpected response format: {err!r}") from err
