"""Sensor platform for ha-entur-skyss."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_STOP_ID, CONF_STOP_NAME, DOMAIN
from .coordinator import EnturSkyssCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Entur Skyss sensor from config entry."""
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
