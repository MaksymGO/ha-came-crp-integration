"""Gate controls backed by measured CRP state, without estimated positions."""

from homeassistant.components.cover import CoverDeviceClass, CoverEntity, CoverEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import CAMECRPEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    if entry.runtime_data.supports_gate:
        async_add_entities([CAMECRPGate(entry.runtime_data, entry)])


class CAMECRPGate(CAMECRPEntity, CoverEntity):
    """Report endpoints and movement from AUTOMATION replies."""

    _attr_has_entity_name = True
    _attr_translation_key = "gate"
    _attr_device_class = CoverDeviceClass.GATE

    @property
    def supported_features(self):
        """Hide movement controls unless state is fresh or state-less mode is enabled."""
        data = self.coordinator.data or {}
        state_is_fresh = bool(data.get("gate_state_fresh"))
        if not state_is_fresh and not self.commands_available_without_state:
            return CoverEntityFeature(0)
        features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE
        if (
            state_is_fresh
            and self.coordinator.supports_motion_command("stop")
            and (self.is_opening or self.is_closing)
        ):
            features |= CoverEntityFeature.STOP
        return features

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_gate"

    @property
    def available(self) -> bool:
        """Remain available to report unknown after the cached state expires."""
        return super().available

    @property
    def gate_state(self):
        return (self.coordinator.data or {}).get("gate_state")

    @property
    def is_closed(self):
        if self.gate_state in (None, "stopped"):
            return None
        return self.gate_state == "closed"

    @property
    def is_opening(self):
        return self.gate_state in ("opening", "partially_opening")

    @property
    def is_closing(self):
        return self.gate_state == "closing"

    @property
    def current_cover_position(self):
        return {"open": 100, "closed": 0}.get(self.gate_state)

    @property
    def extra_state_attributes(self):
        return {
            "gate_state": self.gate_state,
            "gate_state_fresh": (self.coordinator.data or {}).get("gate_state_fresh"),
            "gate_state_age_seconds": (self.coordinator.data or {}).get("gate_state_age_seconds"),
            "state_raw": (self.coordinator.data or {}).get("state_raw"),
        }

    async def async_open_cover(self, **kwargs):
        await self.coordinator.async_gate_command("open")

    async def async_close_cover(self, **kwargs):
        await self.coordinator.async_gate_command("close")

    async def async_stop_cover(self, **kwargs):
        await self.coordinator.async_gate_command("stop")
