"""CAME CRP integration entry point."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import UpdateFailed

from .const import (
    ATTR_INVALID_FRAMES,
    ATTR_LAST_COMMANDS,
    ATTR_LAST_RX,
    ATTR_LAST_TX,
    CONF_ALLOW_COMMANDS_WITHOUT_STATE,
    CONF_DEBUG_SENSORS,
    CONF_SHOW_CONFIG_ENTITIES,
    DOMAIN,
)
from .coordinator import CAMECRPCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.COVER,
    Platform.BUTTON,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.TEXT,
]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up from config entries only."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = CAMECRPCoordinator(hass, dict(entry.data))
    await coordinator.async_connect()
    try:
        await coordinator.async_config_entry_first_refresh()
    except UpdateFailed:
        if not (
            entry.data.get(CONF_ALLOW_COMMANDS_WITHOUT_STATE, False)
            and coordinator.transport.is_connected
            and (coordinator.supports_gate or coordinator.supports_motion_command("partial_open"))
        ):
            raise
        coordinator.async_set_updated_data({"available": False})
    entry.runtime_data = coordinator
    _remove_metadata_sensors(hass, entry)
    _remove_valid_frame_sensor(hass, entry)
    _remove_debug_sensors(hass, entry)
    _remove_config_entities(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Add the standard serial-port key used by Home Assistant's Serial panel."""
    if entry.version > 1:
        return False

    port = entry.data.get("transport_url")
    if port is None:
        return False

    hass.config_entries.async_update_entry(
        entry,
        data={**entry.data, "port": port},
        version=2,
    )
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


def _remove_debug_sensors(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove debug sensor registry entries when that feature is disabled."""
    if entry.data.get(CONF_DEBUG_SENSORS, False):
        return

    registry = er.async_get(hass)
    for platform, key in (
        ("sensor", "state_raw"),
        ("sensor", "last_seen"),
        ("sensor", ATTR_LAST_TX),
        ("sensor", ATTR_LAST_RX),
        ("sensor", ATTR_LAST_COMMANDS),
        ("sensor", ATTR_INVALID_FRAMES),
        ("text", "raw_command"),
    ):
        entity_id = registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
        if entity_id is not None and registry.entities[entity_id].config_entry_id == entry.entry_id:
            registry.async_remove(entity_id)


def _remove_config_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove disabled or model-unsupported configuration entities."""
    coordinator: CAMECRPCoordinator = entry.runtime_data
    show_config_entities = entry.data.get(CONF_SHOW_CONFIG_ENTITIES, False)
    supported = {
        ("number", "partial_opening_percentage"): show_config_entities
        and coordinator.supports_configuration_setting("partial_opening_percentage"),
        ("select", "opening_direction"): show_config_entities
        and coordinator.supports_configuration_setting("opening_direction"),
        ("select", "encoder"): show_config_entities
        and coordinator.supports_configuration_setting("encoder"),
        ("button", "calibrate"): show_config_entities
        and coordinator.supports_configuration_command("calibrate"),
        **{
            ("number", key): show_config_entities
            and coordinator.supports_configuration_setting(key)
            for key in ("auto_close_time", "partial_auto_close_time", "preflash")
        },
    }
    registry = er.async_get(hass)
    for (platform, key), is_supported in supported.items():
        if is_supported:
            continue
        entity_id = registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
        if entity_id is not None and registry.entities[entity_id].config_entry_id == entry.entry_id:
            registry.async_remove(entity_id)
