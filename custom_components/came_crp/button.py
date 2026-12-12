"""Controller actions that do not map to the standard cover controls."""

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import CAMECRPCoordinator
from .entity import CAMECRPEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: CAMECRPCoordinator = entry.runtime_data
    if coordinator.supports_motion_command("partial_open"):
        async_add_entities([CAMECRPPartialOpenButton(coordinator, entry)])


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
            state = data.get("gate_state") if self.coordinator.last_update_success else None
            return self.coordinator.supports_motion_command("partial_open") and state in (
                None,
                "closed",
                "stopped",
            )
        return (
            super().available
            and self.coordinator.supports_motion_command("partial_open")
            and (data.get("gate_state") is None or data.get("gate_state") in ("closed", "stopped"))
        )

    async def async_press(self) -> None:
        await self.coordinator.async_gate_command("partial_open")
