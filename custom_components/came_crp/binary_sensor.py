"""Current controller error diagnostics."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import CAMECRPCoordinator
from .entity import CAMECRPEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: CAMECRPCoordinator = entry.runtime_data
    async_add_entities([CAMECRPErrorSensor(coordinator, entry)])


class CAMECRPErrorSensor(CAMECRPEntity, BinarySensorEntity):
    """Report a present error, independently of the stored error history."""

    _attr_name = "Controller error"
    _attr_has_entity_name = True
    _attr_translation_key = "controller_error"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: CAMECRPCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_controller_error"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.get("error_code") is not None

    @property
    def is_on(self) -> bool | None:
        code = (self.coordinator.data or {}).get("error_code")
        return code != 0 if code is not None else None

    @property
    def extra_state_attributes(self):
        return {"error_code": (self.coordinator.data or {}).get("error_code")}
