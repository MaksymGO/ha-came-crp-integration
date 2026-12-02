"""CAME CRP integration entry point."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .coordinator import CAMECRPCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.COVER,
    Platform.BUTTON,
    Platform.SELECT,
    Platform.NUMBER,
]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up from config entries only."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = CAMECRPCoordinator(hass, dict(entry.data))
    await coordinator.async_connect()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    _remove_metadata_sensors(hass, entry)
    _remove_valid_frame_sensor(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _remove_metadata_sensors(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Retire the two diagnostics now represented by device information."""
    registry = er.async_get(hass)
    for key in ("model", "firmware_version"):
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")
        if entity_id is not None and registry.entities[entity_id].config_entry_id == entry.entry_id:
            registry.async_remove(entity_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_shutdown()
    return True


def _remove_valid_frame_sensor(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Retire the removed valid-frame diagnostic entity from the registry."""
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_valid_frames")
    if entity_id is not None and registry.entities[entity_id].config_entry_id == entry.entry_id:
        registry.async_remove(entity_id)
