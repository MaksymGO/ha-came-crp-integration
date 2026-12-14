"""Controller opening direction, viewed from inside the property looking out."""

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_SHOW_CONFIG_ENTITIES
from .entity import CAMECRPEntity
from .models import ENCODER_VALUES_BY_MODEL


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    if not entry.data.get(CONF_SHOW_CONFIG_ENTITIES, False):
        return
    coordinator = entry.runtime_data
    entities = []
    if coordinator.supports_configuration_setting("opening_direction"):
        entities.append(CAMECRPDirection(coordinator, entry))
    if coordinator.supports_configuration_setting("encoder"):
        entities.append(CAMECRPEncoder(coordinator, entry))
    if entities:
        async_add_entities(entities)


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


class CAMECRPEncoder(CAMECRPEntity, SelectEntity):
    """Explicitly enable or disable the model-mapped encoder setting (F11)."""

    _attr_has_entity_name = True
    _attr_translation_key = "encoder"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = ["enabled", "disabled"]

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_encoder"

    @property
    def available(self):
        return super().available and self.current_option is not None

    @property
    def current_option(self):
        value = (self.coordinator.data or {}).get("setting_encoder")
        options = ENCODER_VALUES_BY_MODEL.get(self.coordinator.profile.key, {})
        return next((option for option, raw in options.items() if raw == value), None)

    async def async_select_option(self, option):
        await self.coordinator.async_set_configuration_setting("encoder", option)
