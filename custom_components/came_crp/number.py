"""Controller configuration numbers."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import CAMECRPCoordinator
from .entity import CAMECRPEntity

PARTIAL_OPENING_DESCRIPTION = NumberEntityDescription(
    key="partial_opening_percentage",
    translation_key="partial_opening_percentage",
    native_unit_of_measurement=PERCENTAGE,
    entity_category=EntityCategory.CONFIG,
    icon="mdi:gate-open",
    native_step=1,
    mode=NumberMode.SLIDER,
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: CAMECRPCoordinator = entry.runtime_data
    if coordinator.supports_register(36):
        async_add_entities([CAMECRPPartialOpening(coordinator, entry)])


class CAMECRPPartialOpening(CAMECRPEntity, NumberEntity):
    """Expose ZBX7N F36 with read-back verification after writes."""

    entity_description = PARTIAL_OPENING_DESCRIPTION
    _attr_has_entity_name = True

    def __init__(self, coordinator: CAMECRPCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_partial_opening_percentage"

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.coordinator.supports_register(36)
            and self.native_min_value is not None
            and self.native_max_value is not None
            and self.native_value is not None
        )

    @property
    def native_min_value(self) -> int | None:
        value = self.coordinator.data.get("partial_opening_min")
        return value if isinstance(value, int) else None

    @property
    def native_max_value(self) -> int | None:
        value = self.coordinator.data.get("partial_opening_max")
        return value if isinstance(value, int) else None

    @property
    def native_value(self) -> int | None:
        value = self.coordinator.data.get("partial_opening_percentage")
        minimum = self.native_min_value
        maximum = self.native_max_value
        return (
            value
            if isinstance(value, int)
            and minimum is not None
            and maximum is not None
            and minimum <= value <= maximum
            else None
        )

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_partial_opening(int(value))
