"""Current controller error diagnostics."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import CAMECRPCoordinator
from .entity import CAMECRPEntity
from .models import SAFETY_INPUT_BITS


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: CAMECRPCoordinator = entry.runtime_data
    coordinator.enable_safety_input_monitoring()
    async_add_entities([CAMECRPErrorSensor(coordinator, entry)])

    added_inputs: set[str] = set()

    def add_configured_inputs() -> None:
        configuration = (coordinator.data or {}).get("safety_input_configuration", {})
        entities = []
        for input_key, register in coordinator.safety_input_registers.items():
            function = configuration.get(input_key)
            if function is None or function <= 0 or input_key in added_inputs:
                continue
            added_inputs.add(input_key)
            entities.append(CAMECRPSafetyInputSensor(coordinator, entry, input_key, register))
        if entities:
            async_add_entities(entities)

    entry.async_on_unload(coordinator.async_add_listener(add_configured_inputs))
    add_configured_inputs()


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
        data = self.coordinator.data or {}
        return (
            super().available
            and data.get("error_code") is not None
            and data.get("error_code_fresh", False)
        )

    @property
    def is_on(self) -> bool | None:
        code = (self.coordinator.data or {}).get("error_code")
        return code != 0 if code is not None else None

    @property
    def extra_state_attributes(self):
        return {"error_code": (self.coordinator.data or {}).get("error_code")}


class CAMECRPSafetyInputSensor(CAMECRPEntity, BinarySensorEntity):
    """Report a configured safety-input bit without guessing its function."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:shield-outline"

    def __init__(
        self,
        coordinator: CAMECRPCoordinator,
        entry: ConfigEntry,
        input_key: str,
        register: int,
    ) -> None:
        super().__init__(coordinator, entry)
        self.input_key = input_key
        self.register = register
        self._attr_translation_key = f"safety_input_{input_key}"
        self._attr_unique_id = f"{entry.entry_id}_safety_input_{input_key}"

    @property
    def device_class(self) -> BinarySensorDeviceClass | None:
        """Use safety labels only for the physically verified ZBX7N CX function."""
        function = (
            (self.coordinator.data or {}).get("safety_input_configuration", {}).get(self.input_key)
        )
        if self.coordinator.profile.key == "zbx7n" and self.input_key == "cx" and function == 4:
            return BinarySensorDeviceClass.SAFETY
        return None

    @property
    def available(self) -> bool:
        data = self.coordinator.data or {}
        configuration = data.get("safety_input_configuration", {})
        function = configuration.get(self.input_key)
        states = data.get("safety_inputs")
        return (
            super().available
            and function is not None
            and function > 0
            and isinstance(states, dict)
            and self.input_key in states
            and data.get("safety_inputs_fresh", False)
        )

    @property
    def is_on(self) -> bool | None:
        states = (self.coordinator.data or {}).get("safety_inputs")
        return states.get(self.input_key) if isinstance(states, dict) else None

    @property
    def extra_state_attributes(self):
        category, bit, _ = SAFETY_INPUT_BITS[self.input_key]
        configuration = (self.coordinator.data or {}).get("safety_input_configuration", {})
        return {
            "input": self.input_key.upper(),
            "category": ("WIRED", "RIO", "BUS")[category],
            "bit": bit,
            "configuration_register": self.register,
            "configured_function": configuration.get(self.input_key),
            "state_fresh": (self.coordinator.data or {}).get("safety_inputs_fresh"),
            "state_age_seconds": (self.coordinator.data or {}).get("safety_inputs_age_seconds"),
        }
