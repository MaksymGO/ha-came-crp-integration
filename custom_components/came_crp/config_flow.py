"""Configuration flow for CAME CRP serial transports."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.helpers.selector import SerialPortSelector

from .const import (
    CONF_ALLOW_COMMANDS_WITHOUT_STATE,
    CONF_BAUDRATE,
    CONF_DEBUG_SENSORS,
    CONF_DEVICE_ADDRESS,
    CONF_SHOW_CONFIG_ENTITIES,
    DEFAULT_ADDRESS,
    DEFAULT_BAUDRATE,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .models import PROFILES

BAUD_RATES = {rate: str(rate) for rate in (9600, 19200, 38400, 57600, 115200)}
MODELS = {"auto": "Auto-detect", "generic": "Generic CRP"} | {
    key: profile.name for key, profile in PROFILES.items() if key != "generic"
}


class CAMECRPConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure one CAME CRP bus connection."""

    VERSION = 2

    def _main_schema(self, data: dict | None = None) -> vol.Schema:
        """Build the main setup/reconfigure form with current defaults."""
        data = data or {}
        scan_interval = data.get("scan_interval")
        if scan_interval not in {1, 2, 5, 10}:
            scan_interval = DEFAULT_SCAN_INTERVAL
        return vol.Schema(
            {
                vol.Required(CONF_NAME, default=data.get(CONF_NAME, "CAME CRP Gate")): str,
                vol.Required("model", default=data.get("model", "auto")): vol.In(MODELS),
                vol.Required(
                    CONF_DEVICE_ADDRESS,
                    default=data.get(CONF_DEVICE_ADDRESS, DEFAULT_ADDRESS),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=254)),
                vol.Required(
                    "scan_interval",
                    default=scan_interval,
                ): vol.In({1: "1 second", 2: "2 seconds", 5: "5 seconds", 10: "10 seconds"}),
                vol.Required(
                    "transport_kind",
                    default=(
                        data.get("transport_kind")
                        if data.get("transport_kind") in {"serial", "tcp"}
                        else "tcp"
                    ),
                ): vol.In(
                    {
                        "serial": "Serial Port (local or ESPHome proxy)",
                        "tcp": "Raw TCP Bridge",
                    }
                ),
                vol.Required(
                    CONF_ALLOW_COMMANDS_WITHOUT_STATE,
                    default=data.get(CONF_ALLOW_COMMANDS_WITHOUT_STATE, False),
                ): bool,
                vol.Required(
                    CONF_SHOW_CONFIG_ENTITIES,
                    default=data.get(CONF_SHOW_CONFIG_ENTITIES, False),
                ): bool,
                vol.Required(
                    CONF_DEBUG_SENSORS,
                    default=data.get(CONF_DEBUG_SENSORS, False),
                ): bool,
            }
        )

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            self._base_config = user_input
            return await self.async_step_connection()
        return self.async_show_form(step_id="user", data_schema=self._main_schema())

    async def async_step_reconfigure(self, user_input=None):
        """Reconfigure the port and controller options for an existing entry."""
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            self._base_config = user_input
            return await self.async_step_connection()
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self._main_schema(dict(entry.data)),
        )

    async def async_step_connection(self, user_input=None):
        kind = self._base_config["transport_kind"]
        entry = (
            self._get_reconfigure_entry()
            if self.source == config_entries.SOURCE_RECONFIGURE
            else None
        )
        errors = {}
        if user_input is not None:
            if kind == "serial":
                url = user_input["serial_port"]
                baudrate = user_input[CONF_BAUDRATE]
            elif kind == "tcp":
                url = user_input["transport_url"].strip()
                if not url:
                    errors["transport_url"] = "required"
                baudrate = None
            else:
                raise ValueError(f"Unsupported transport kind: {kind}")

            if not errors:
                config = {
                    **(entry.data if entry is not None else {}),
                    **self._base_config,
                    **user_input,
                    # Home Assistant's serial panel uses this standard key to
                    # attribute the selected port to its config entry.
                    "port": url,
                    "transport_url": url,
                }
                if baudrate is not None:
                    config[CONF_BAUDRATE] = baudrate
                    config["serial_port"] = url
                else:
                    config.pop(CONF_BAUDRATE, None)
                    config.pop("serial_port", None)
                if entry is not None:
                    new_unique_id = f"{url}|{config[CONF_DEVICE_ADDRESS]}"
                    if any(
                        other.entry_id != entry.entry_id and other.unique_id == new_unique_id
                        for other in self.hass.config_entries.async_entries(DOMAIN)
                    ):
                        errors["base"] = "already_configured"
                    else:
                        return self.async_update_reload_and_abort(
                            entry,
                            unique_id=new_unique_id,
                            data=config,
                            title=config[CONF_NAME],
                        )
                else:
                    await self.async_set_unique_id(f"{url}|{config[CONF_DEVICE_ADDRESS]}")
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(title=config[CONF_NAME], data=config)

        if kind == "serial":
            default_port = None
            if entry is not None and entry.data.get("transport_kind") == "serial":
                default_port = entry.data.get("transport_url", entry.data.get("serial_port"))
            serial_key = (
                vol.Required("serial_port", default=default_port)
                if default_port
                else vol.Required("serial_port")
            )
            baudrate = (
                entry.data.get(CONF_BAUDRATE)
                if entry and entry.data.get("transport_kind") == "serial"
                else None
            )
            if baudrate not in BAUD_RATES:
                baudrate = DEFAULT_BAUDRATE
            schema = vol.Schema(
                {
                    serial_key: SerialPortSelector(),
                    vol.Required(CONF_BAUDRATE, default=baudrate): vol.In(BAUD_RATES),
                }
            )
        else:
            default_url = "socket://10.21.30.50:6638"
            if entry is not None and entry.data.get("transport_kind") == "tcp":
                default_url = entry.data.get("transport_url", default_url)
            schema = vol.Schema({vol.Required("transport_url", default=default_url): str})
        return self.async_show_form(step_id="connection", data_schema=schema, errors=errors)
