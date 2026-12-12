"""Shared controller device metadata for CRP diagnostic entities."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_ALLOW_COMMANDS_WITHOUT_STATE, DOMAIN
from .coordinator import CAMECRPCoordinator


class CAMECRPEntity(CoordinatorEntity[CAMECRPCoordinator]):
    """Attach all platforms to the same discovered controller."""

    def __init__(self, coordinator: CAMECRPCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry

    @property
    def available(self) -> bool:
        return super().available and bool((self.coordinator.data or {}).get("available"))

    @property
    def commands_available_without_state(self) -> bool:
        """Allow command entities to use an open transport if CRP state is missing."""
        return bool(self._entry.data.get(CONF_ALLOW_COMMANDS_WITHOUT_STATE)) and bool(
            self.coordinator.transport.is_connected
        )

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry.entry_id)},
            name=str(self._entry.data.get("name", "CAME CRP Gate")),
            manufacturer="CAME",
            model=self.coordinator.model_name,
            sw_version=self.coordinator.firmware_version,
            hw_version=self.coordinator.hardware_version,
        )
