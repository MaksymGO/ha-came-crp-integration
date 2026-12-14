"""Controller actions that do not map to the standard cover controls."""

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_SHOW_CONFIG_ENTITIES
from .coordinator import CAMECRPCoordinator
from .entity import CAMECRPEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: CAMECRPCoordinator = entry.runtime_data
    entities = []
    if coordinator.supports_motion_command("partial_open"):
        entities.append(CAMECRPPartialOpenButton(coordinator, entry))
    if entry.data.get(
        CONF_SHOW_CONFIG_ENTITIES, False
    ) and coordinator.supports_configuration_command("calibrate"):
        entities.append(CAMECRPCalibrationButton(coordinator, entry))
    if entities:
        async_add_entities(entities)


class CAMECRPPartialOpenButton(CAMECRPEntity, ButtonEntity):
    """Trigger the controller's configured partial opening maneuver."""

    _attr_has_entity_name = True
    _attr_translation_key = "partial_open"
    _attr_icon = "mdi:gate-arrow-right"

    def __init__(self, coordinator: CAMECRPCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_partial_open"

    @property
    def available(self) -> bool:
        data = self.coordinator.data or {}
        if self.commands_available_without_state:
            if not data.get("gate_state_fresh", False):
                return (
                    self.coordinator.supports_motion_command("partial_open")
                    and data.get("gate_state") is None
                )
            return self.coordinator.supports_motion_command("partial_open") and data.get(
                "gate_state"
            ) in ("closed", "stopped")
        return (
            super().available
            and self.coordinator.supports_motion_command("partial_open")
            and data.get("gate_state_fresh", False)
            and data.get("gate_state") in ("closed", "stopped")
        )

    async def async_press(self) -> None:
        await self.coordinator.async_gate_command("partial_open")


class CAMECRPCalibrationButton(CAMECRPEntity, ButtonEntity):
    """Start the controller's setup calibration action from a closed gate."""

    _attr_has_entity_name = True
    _attr_translation_key = "calibrate"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:gate-arrow-right"

    def __init__(self, coordinator: CAMECRPCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_calibrate"

    @property
    def available(self) -> bool:
        data = self.coordinator.data or {}
        return (
            super().available
            and self.coordinator.supports_configuration_command("calibrate")
            and data.get("gate_state_fresh", False)
            and data.get("gate_state") == "closed"
        )

    async def async_press(self) -> None:
        await self.coordinator.async_calibrate()
