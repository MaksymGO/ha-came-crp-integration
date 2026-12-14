"""CRP communication and raw status diagnostics."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    ATTR_INVALID_FRAMES,
    ATTR_LAST_COMMANDS,
    ATTR_LAST_RX,
    ATTR_LAST_TX,
    CONF_DEBUG_SENSORS,
)
from .coordinator import CAMECRPCoordinator
from .diagnostics import format_error_history
from .entity import CAMECRPEntity
from .gate import GATE_STATES

DESCRIPTIONS = (
    SensorEntityDescription(
        key="gate_state",
        translation_key="gate_state",
        device_class=SensorDeviceClass.ENUM,
        options=list(GATE_STATES.values()),
        icon="mdi:gate",
    ),
    SensorEntityDescription(
        key="gate_position",
        translation_key="gate_position",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        icon="mdi:gate-open",
    ),
    SensorEntityDescription(
        key="error_history",
        name="Error history",
        translation_key="error_history",
        icon="mdi:history",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="opening_count",
        name="Opening count",
        translation_key="opening_count",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="state_raw",
        name="Raw state reply",
        icon="mdi:code-braces",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="last_seen",
        name="Last valid frame",
        icon="mdi:clock-check-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key=ATTR_LAST_TX,
        name="Last transmitted frame",
        icon="mdi:upload-network-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key=ATTR_LAST_RX,
        name="Last received frame",
        icon="mdi:download-network-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key=ATTR_LAST_COMMANDS,
        name="Last decoded commands",
        icon="mdi:code-json",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key=ATTR_INVALID_FRAMES,
        name="Invalid CRP frames",
        icon="mdi:alert-network-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

DEBUG_SENSOR_KEYS = {
    "state_raw",
    "last_seen",
    ATTR_LAST_TX,
    ATTR_LAST_RX,
    ATTR_LAST_COMMANDS,
    ATTR_INVALID_FRAMES,
}
MAX_STATE_LENGTH = 255


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: CAMECRPCoordinator = entry.runtime_data
    debug_sensors_enabled = bool(entry.data.get(CONF_DEBUG_SENSORS, False))
    async_add_entities(
        CAMECRPSensor(coordinator, entry, description)
        for description in DESCRIPTIONS
        if description.key != "gate_state" or coordinator.supports_gate
        if description.key != "gate_position" or coordinator.supports_position
        if debug_sensors_enabled or description.key not in DEBUG_SENSOR_KEYS
    )


class CAMECRPSensor(CAMECRPEntity, SensorEntity):
    """Expose diagnostics without assuming undocumented state meanings."""

    entity_description: SensorEntityDescription

    def __init__(
        self,
        coordinator: CAMECRPCoordinator,
        entry: ConfigEntry,
        description: SensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_has_entity_name = description.translation_key is not None
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"

    @property
    def available(self) -> bool:
        return super().available and (
            self.entity_description.key not in {"error_history", "opening_count", "gate_position"}
            or self.coordinator.data.get(self.entity_description.key) is not None
        )

    @property
    def native_value(self):
        value = self.coordinator.data.get(self.entity_description.key)
        if self.entity_description.key == "error_history":
            value = format_error_history(value) if value is not None else None
        elif isinstance(value, (dict, list, tuple)):
            value = str(value)
        if isinstance(value, str) and len(value) > MAX_STATE_LENGTH:
            return f"{value[: MAX_STATE_LENGTH - 1]}…"
        return value

    @property
    def extra_state_attributes(self):
        if self.entity_description.key == "error_history":
            codes = self.coordinator.data.get("error_history")
            return {
                "error_codes": codes,
                "errors": [f"E{code}" for code in codes] if codes is not None else None,
            }
        return {
            "address": self.coordinator.address,
            "transport": self.coordinator.data.get("transport"),
            "baudrate": self.coordinator.data.get("baudrate"),
            "model": self.coordinator.data.get("model"),
            "information_raw": self.coordinator.data.get("information_raw"),
            "information_signature": self.coordinator.data.get("information_signature"),
            "last_transmitted_frame": self.coordinator.data.get(ATTR_LAST_TX),
            "last_received_frame": self.coordinator.data.get(ATTR_LAST_RX),
            "last_commands": self.coordinator.data.get(ATTR_LAST_COMMANDS),
            "gate_state_fresh": self.coordinator.data.get("gate_state_fresh"),
            "gate_state_age_seconds": self.coordinator.data.get("gate_state_age_seconds"),
            "error_code_fresh": self.coordinator.data.get("error_code_fresh"),
            "error_code_age_seconds": self.coordinator.data.get("error_code_age_seconds"),
            "opening_count_fresh": self.coordinator.data.get("opening_count_fresh"),
            "opening_count_age_seconds": self.coordinator.data.get("opening_count_age_seconds"),
            "error_history_fresh": self.coordinator.data.get("error_history_fresh"),
            "error_history_age_seconds": self.coordinator.data.get("error_history_age_seconds"),
        }
