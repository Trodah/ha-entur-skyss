"""Sensor platform for ha-entur-skyss."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

import aiohttp

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util

from . import trip
from .const import (
    API_URL,
    CLIENT_NAME,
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
    SCAN_INTERVAL_SECONDS,
    TRIP_SCAN_INTERVAL_SECONDS,
    TYPE_TRIP,
)

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=SCAN_INTERVAL_SECONDS)

GRAPHQL_QUERY_STOP = """
{
  stopPlace(id: "%s") {
    id
    name
    estimatedCalls(numberOfDepartures: %d) {
      expectedDepartureTime
      destinationDisplay { frontText }
      serviceJourney {
        line {
          publicCode
          transportMode
        }
      }
    }
  }
}
"""

GRAPHQL_QUERY_QUAY = """
{
  quay(id: "%s") {
    id
    name
    estimatedCalls(numberOfDepartures: %d) {
      expectedDepartureTime
      destinationDisplay { frontText }
      serviceJourney {
        line {
          publicCode
          transportMode
        }
      }
    }
  }
}
"""


def _is_quay_id(stop_id: str) -> bool:
    return ":Quay:" in stop_id


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Entur Skyss sensor from config entry."""
    if entry.data.get(CONF_TYPE) == TYPE_TRIP:
        coordinator = TripCoordinator(hass, entry)
        await coordinator.async_config_entry_first_refresh()
        async_add_entities([TripSensor(coordinator, entry)])
        return

    stop_id = entry.data[CONF_STOP_ID]
    stop_name = entry.options.get(
        CONF_STOP_NAME, entry.data.get(CONF_STOP_NAME, stop_id)
    )
    max_departures = entry.options.get(
        CONF_MAX_DEPARTURES,
        entry.data.get(CONF_MAX_DEPARTURES, DEFAULT_MAX_DEPARTURES),
    )

    async_add_entities(
        [EnturSkysSensor(stop_id, stop_name, max_departures)],
        update_before_add=True,
    )


class EnturSkysSensor(SensorEntity):
    """Sensor that shows next departures from a stop."""

    def __init__(self, stop_id: str, stop_name: str, max_departures: int) -> None:
        """Initialize the sensor."""
        self._stop_id = stop_id
        self._stop_name = stop_name
        self._max_departures = max_departures
        self._state = None
        self._departures = []
        self._attr_unique_id = f"{DOMAIN}_{stop_id}"
        self._attr_name = f"Entur {stop_name}"
        self._attr_icon = "mdi:bus-clock"

    @property
    def native_value(self):
        """Return minutes until next departure."""
        return self._state

    @property
    def native_unit_of_measurement(self):
        return "min"

    @property
    def extra_state_attributes(self):
        """Return departure list as attributes."""
        return {"departures": self._departures}

    async def async_update(self) -> None:
        """Fetch new data from Entur API."""
        if _is_quay_id(self._stop_id):
            query = GRAPHQL_QUERY_QUAY % (self._stop_id, self._max_departures)
            data_key = "quay"
        else:
            query = GRAPHQL_QUERY_STOP % (self._stop_id, self._max_departures)
            data_key = "stopPlace"
        headers = {
            "Content-Type": "application/json",
            "ET-Client-Name": CLIENT_NAME,
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    API_URL, json={"query": query}, headers=headers
                ) as resp:
                    if resp.status != 200:
                        _LOGGER.error("Entur API error: %s", resp.status)
                        return

                    data = await resp.json()

            stop = data.get("data", {}).get(data_key)
            if not stop:
                _LOGGER.warning("No stop data for %s", self._stop_id)
                return

            calls = stop.get("estimatedCalls", [])
            self._departures = []

            now = dt_util.now()

            for call in calls:
                departure_time = datetime.fromisoformat(
                    call["expectedDepartureTime"]
                )
                minutes = int((departure_time - now).total_seconds() / 60)
                self._departures.append({
                    "line": call["serviceJourney"]["line"]["publicCode"],
                    "mode": call["serviceJourney"]["line"]["transportMode"],
                    "destination": call["destinationDisplay"]["frontText"],
                    "departure_time": call["expectedDepartureTime"],
                    "minutes": minutes,
                })

            if self._departures:
                self._state = self._departures[0]["minutes"]
            else:
                self._state = None

        except aiohttp.ClientError as err:
            _LOGGER.error("Connection error to Entur API: %s", err)


# ---------------------------------------------------------------- trips (A → B)


def _opt(entry: ConfigEntry, key: str, default):
    """Options override the values given at setup."""
    return entry.options.get(key, entry.data.get(key, default))


class TripCoordinator(DataUpdateCoordinator):
    """Fetches trips from A to B and turns them into sensor data (see trip.py)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} trip {entry.data[CONF_FROM_ID]} → {entry.data[CONF_TO_ID]}",
            update_interval=timedelta(seconds=TRIP_SCAN_INTERVAL_SECONDS),
        )
        self._entry = entry
        self._session = async_get_clientsession(hass)

    async def _query(self, when: str | None, num: int) -> dict:
        variables = {
            "from": self._entry.data[CONF_FROM_ID],
            "to": self._entry.data[CONF_TO_ID],
            "num": num,
            "window": trip.SEARCH_WINDOW_MINUTES,
            "when": when,
        }
        try:
            async with self._session.post(
                API_URL,
                json={"query": trip.TRIP_QUERY, "variables": variables},
                headers={"Content-Type": "application/json", "ET-Client-Name": CLIENT_NAME},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status != 200:
                    raise UpdateFailed(f"Entur API error: {resp.status}")
                data = await resp.json()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UpdateFailed(f"Connection error to Entur API: {err}") from err
        if data.get("errors"):
            raise UpdateFailed(f"Entur API error: {data['errors'][0].get('message')}")
        return data

    async def _async_update_data(self) -> dict:
        entry = self._entry
        now = dt_util.now()
        settings = {
            "tight_minutes": _opt(entry, CONF_TIGHT_MINUTES, DEFAULT_TIGHT_MINUTES),
            "long_wait_minutes": _opt(entry, CONF_LONG_WAIT_MINUTES, DEFAULT_LONG_WAIT_MINUTES),
            "ticket_minutes": _opt(entry, CONF_TICKET_MINUTES, DEFAULT_TICKET_MINUTES),
            "max_trips": _opt(entry, CONF_MAX_TRIPS, DEFAULT_MAX_TRIPS),
        }
        data = await self._query(None, trip.QUERY_PATTERNS)
        result = trip.parse_trips(data, now, **settings)

        # The list ends today: one small extra search tells if its last trip
        # is the last one of the day
        last = trip.needs_later_check(result, now)
        if last:
            after = (datetime.fromisoformat(last) + timedelta(minutes=1)).isoformat()
            later = await self._query(after, 3)
            result = trip.parse_trips(
                data, now, later_checked=True, later_start=trip.first_start(later), **settings
            )
        result["settings"] = settings
        return result


class TripSensor(CoordinatorEntity[TripCoordinator], SensorEntity):
    """Minutes until the next trip from A to B starts, with the trips as attributes."""

    # The trip list is large and changes all the time: keep it out of the recorder
    _unrecorded_attributes = frozenset({"trips"})
    _attr_icon = "mdi:map-marker-path"
    _attr_native_unit_of_measurement = "min"

    def __init__(self, coordinator: TripCoordinator, entry: ConfigEntry) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = (
            f"{DOMAIN}_trip_{entry.data[CONF_FROM_ID]}_{entry.data[CONF_TO_ID]}"
        )
        self._attr_name = f"Entur reise {_opt(entry, CONF_NAME, entry.title)}"

    @property
    def native_value(self):
        """Minutes until the first trip starts, recomputed at each update."""
        trips = (self.coordinator.data or {}).get("trips") or []
        if not trips:
            return None
        start = datetime.fromisoformat(trips[0]["start"])
        return max(0, int((start - dt_util.now()).total_seconds() // 60))

    @property
    def extra_state_attributes(self):
        """Trips and settings for cards and automations."""
        data = self.coordinator.data or {}
        trips = data.get("trips") or []
        return {
            "from": self._entry.data[CONF_FROM_NAME],
            "to": self._entry.data[CONF_TO_NAME],
            "from_id": self._entry.data[CONF_FROM_ID],
            "to_id": self._entry.data[CONF_TO_ID],
            "next_start": trips[0]["start"] if trips else None,
            "next_trip_today": data.get("next_trip_today", False),
            **(data.get("settings") or {}),
            "trips": trips,
        }
