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
    _attr_supported_features = (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP
    )

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_gate"

    @property
    def gate_state(self):
        return (self.coordinator.data or {}).get("gate_state")

    @property
    def is_closed(self):
        if self.gate_state is None:
            return None
        # HA covers use open for stationary intermediate positions; the exact
        # stopped status remains available in gate_state without inventing a percentage.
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
            "state_raw": (self.coordinator.data or {}).get("state_raw"),
        }

    async def async_open_cover(self, **kwargs):
        await self.coordinator.async_gate_command("open")

    async def async_close_cover(self, **kwargs):
        await self.coordinator.async_gate_command("close")

    async def async_stop_cover(self, **kwargs):
        await self.coordinator.async_gate_command("stop")
