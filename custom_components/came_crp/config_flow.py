"""Configuration flow for CAME CRP serial transports."""

from __future__ import annotations

import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME

from .const import (
    CONF_BAUDRATE,
    CONF_DEVICE_ADDRESS,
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
SERIAL_PORT_PATTERN = re.compile(r"^(COM[1-9][0-9]*|/?dev/ttyS[0-9]+|ttyS[0-9]+)$", re.IGNORECASE)


class CAMECRPConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure one CAME CRP bus connection."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            self._base_config = user_input
            return await self.async_step_connection()

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default="CAME CRP Gate"): str,
                vol.Required("model", default="auto"): vol.In(MODELS),
                vol.Required(CONF_DEVICE_ADDRESS, default=DEFAULT_ADDRESS): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=254)
                ),
                vol.Required("scan_interval", default=DEFAULT_SCAN_INTERVAL): vol.In(
                    {1: "1 second", 2: "2 seconds", 5: "5 seconds", 10: "10 seconds"}
                ),
                vol.Required("transport_kind", default="tcp"): vol.In(
                    {
                        "serial": "Local Serial Port",
                        "tcp": "Raw TCP Bridge",
                        "esphome": "ESPHome serial_proxy",
                    }
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_connection(self, user_input=None):
        kind = self._base_config["transport_kind"]
        errors = {}
        if user_input is not None:
            if kind == "serial":
                port = user_input["serial_port"].strip()
                if not SERIAL_PORT_PATTERN.fullmatch(port):
                    errors["serial_port"] = "invalid_serial_port"
                else:
                    url = (
                        f"COM{port[3:]}"
                        if port.upper().startswith("COM")
                        else (port if port.startswith("/") else f"/dev/{port}")
                    )
                    baudrate = user_input[CONF_BAUDRATE]
            elif kind == "tcp":
                url = user_input["transport_url"].strip()
                if not url:
                    errors["transport_url"] = "required"
                baudrate = None
            else:
                url = user_input["transport_url"].strip()
                if not url:
                    errors["transport_url"] = "required"
                baudrate = DEFAULT_BAUDRATE

            if not errors:
                config = {
                    **self._base_config,
                    **user_input,
                    "transport_url": url,
                }
                if baudrate is not None:
                    config[CONF_BAUDRATE] = baudrate
                await self.async_set_unique_id(f"{url}|{config[CONF_DEVICE_ADDRESS]}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=config[CONF_NAME], data=config)

        if kind == "serial":
            schema = vol.Schema(
                {
                    vol.Required("serial_port", default="COM12"): str,
                    vol.Required(CONF_BAUDRATE, default=DEFAULT_BAUDRATE): vol.In(BAUD_RATES),
                }
            )
        elif kind == "tcp":
            schema = vol.Schema(
                {vol.Required("transport_url", default="socket://10.21.30.50:6638"): str}
            )
        else:
            schema = vol.Schema(
                {
                    vol.Required(
                        "transport_url", default="esphome://192.168.1.42:6053/?port_name=CRP"
                    ): str
                }
            )
        return self.async_show_form(step_id="connection", data_schema=schema, errors=errors)
