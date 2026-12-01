"""Controller opening direction, viewed from inside the property looking out."""

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import CAMECRPEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    if entry.runtime_data.supports_gate:
        async_add_entities([CAMECRPDirection(entry.runtime_data, entry)])


class CAMECRPDirection(CAMECRPEntity, SelectEntity):
    """Read actual F54 and write only on an explicit selection."""

    _attr_has_entity_name = True
    _attr_translation_key = "opening_direction"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = ["left", "right"]

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_opening_direction"

    @property
    def available(self):
        return super().available and self.current_option is not None

    @property
    def current_option(self):
        return (self.coordinator.data or {}).get("direction")

    async def async_select_option(self, option):
        await self.coordinator.async_set_direction(option)
