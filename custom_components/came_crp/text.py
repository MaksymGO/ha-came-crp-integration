"""Debug text entities for sending raw CRP command payloads."""

from __future__ import annotations

from homeassistant.components.text import TextEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_DEBUG_SENSORS
from .coordinator import CAMECRPCoordinator
from .entity import CAMECRPEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the raw command input only when debug sensors are enabled."""
    if entry.data.get(CONF_DEBUG_SENSORS, False):
        async_add_entities([CAMECRPRawCommandText(entry.runtime_data, entry)])


class CAMECRPRawCommandText(CAMECRPEntity, TextEntity):
    """Send a command item supplied as space-separated hexadecimal bytes."""

    _attr_has_entity_name = True
    _attr_translation_key = "raw_command"
    _attr_icon = "mdi:console-line"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_min = 0
    _attr_native_max = 255

    def __init__(self, coordinator: CAMECRPCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_raw_command"
        self._attr_native_value = ""
        self._last_result = "No command sent"

    @property
    def available(self) -> bool:
        """Expose the command input while its debug transport remains open."""
        return bool(self.coordinator.transport.is_connected)

    async def async_set_value(self, value: str) -> None:
        """Send the entered hex payload once through the CRP transport."""
        self._attr_native_value = value
        try:
            received = await self.coordinator.async_send_raw_command(value)
        except Exception:
            self._last_result = "Send failed; command was not retried"
            self.async_write_ha_state()
            raise
        self._last_result = "Response received" if received else "Sent once; no matching response"
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Report how the one-shot command send ended."""
        return {"last_result": self._last_result}
