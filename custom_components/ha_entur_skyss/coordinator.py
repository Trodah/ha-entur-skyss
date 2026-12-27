"""Data update coordinator for Entur Skyss."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import trip
from .api import EnturApiError, async_fetch_stop, async_fetch_trips
from .const import (
    CONF_FROM_ID,
    CONF_LONG_WAIT_MINUTES,
    CONF_MAX_DEPARTURES,
    CONF_MAX_TRIPS,
    CONF_STOP_ID,
    CONF_TICKET_MINUTES,
    CONF_TIGHT_MINUTES,
    CONF_TO_ID,
    DEFAULT_LONG_WAIT_MINUTES,
    DEFAULT_MAX_DEPARTURES,
    DEFAULT_MAX_TRIPS,
    DEFAULT_TICKET_MINUTES,
    DEFAULT_TIGHT_MINUTES,
    DOMAIN,
    MAX_FAILED_UPDATES,
    SCAN_INTERVAL_SECONDS,
    TRIP_SCAN_INTERVAL_SECONDS,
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


def _opt(entry: ConfigEntry, key: str, default: Any) -> Any:
    """Options override the values given at setup."""
    return entry.options.get(key, entry.data.get(key, default))


class TripCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch trips from A to B and turn them into sensor data (see trip.py)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        self._from_id: str = entry.data[CONF_FROM_ID]
        self._to_id: str = entry.data[CONF_TO_ID]
        self._settings = {
            "tight_minutes": _opt(entry, CONF_TIGHT_MINUTES, DEFAULT_TIGHT_MINUTES),
            "long_wait_minutes": _opt(entry, CONF_LONG_WAIT_MINUTES, DEFAULT_LONG_WAIT_MINUTES),
            "ticket_minutes": _opt(entry, CONF_TICKET_MINUTES, DEFAULT_TICKET_MINUTES),
            "max_trips": _opt(entry, CONF_MAX_TRIPS, DEFAULT_MAX_TRIPS),
        }
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} trip {self._from_id} → {self._to_id}",
            update_interval=timedelta(seconds=TRIP_SCAN_INTERVAL_SECONDS),
        )

    async def _query(self, when: str | None, num: int) -> dict[str, Any]:
        variables = {
            "from": self._from_id,
            "to": self._to_id,
            "num": num,
            "window": trip.SEARCH_WINDOW_MINUTES,
            "when": when,
        }
        return await async_fetch_trips(self.hass, trip.TRIP_QUERY, variables)

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch trips; one extra search tells if the last one is the day's last."""
        now = dt_util.now()
        try:
            data = await self._query(None, trip.QUERY_PATTERNS)
            result = trip.parse_trips(data, now, **self._settings)

            last = trip.needs_later_check(result, now)
            if last:
                after = (datetime.fromisoformat(last) + timedelta(minutes=1)).isoformat()
                try:
                    later = await self._query(after, 3)
                except EnturApiError as err:
                    # The trips themselves are fine; only "last today" is unknown
                    _LOGGER.debug("Search for later trips failed, keeping trips: %s", err)
                else:
                    result = trip.parse_trips(
                        data,
                        now,
                        later_checked=True,
                        later_start=trip.first_start(later),
                        **self._settings,
                    )
        except EnturApiError as err:
            raise UpdateFailed(f"Entur API error: {err}") from err
        except (KeyError, TypeError, ValueError) as err:
            raise UpdateFailed(f"Unexpected response format: {err!r}") from err

        result["settings"] = dict(self._settings)
        return result
