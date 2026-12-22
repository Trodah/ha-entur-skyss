"""Sensor platform for ha-entur-skyss."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import (
    CONF_FROM_ID,
    CONF_FROM_NAME,
    CONF_NAME,
    CONF_STOP_ID,
    CONF_STOP_NAME,
    CONF_TO_ID,
    CONF_TO_NAME,
    CONF_TYPE,
    DOMAIN,
    TYPE_TRIP,
)
from .coordinator import EnturSkyssCoordinator, TripCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Entur Skyss sensor from config entry."""
    if entry.data.get(CONF_TYPE) == TYPE_TRIP:
        async_add_entities([TripSensor(entry.runtime_data, entry)])
        return

    stop_id = entry.data[CONF_STOP_ID]
    stop_name = entry.options.get(
        CONF_STOP_NAME, entry.data.get(CONF_STOP_NAME, stop_id)
    )
    async_add_entities([EnturSkyssSensor(entry.runtime_data, stop_id, stop_name)])


class EnturSkyssSensor(CoordinatorEntity[EnturSkyssCoordinator], SensorEntity):
    """Sensor that shows next departures from a stop."""

    _attr_icon = "mdi:bus-clock"
    _attr_native_unit_of_measurement = "min"

    def __init__(
        self, coordinator: EnturSkyssCoordinator, stop_id: str, stop_name: str
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_{stop_id}"
        self._attr_name = f"Entur {stop_name}"

    @property
    def native_value(self) -> int | None:
        """Return minutes until next departure."""
        departures = self.coordinator.data
        return departures[0]["minutes"] if departures else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return departure list as attributes."""
        return {"departures": self.coordinator.data}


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
        name = entry.options.get(CONF_NAME, entry.data.get(CONF_NAME, entry.title))
        self._attr_name = f"Entur reise {name}"

    @property
    def native_value(self) -> int | None:
        """Minutes until the first trip starts, recomputed at each update."""
        trips = (self.coordinator.data or {}).get("trips") or []
        if not trips:
            return None
        start = datetime.fromisoformat(trips[0]["start"])
        return max(0, int((start - dt_util.now()).total_seconds() // 60))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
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
