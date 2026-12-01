"""Polling and diagnostic state for a CAME CRP controller."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    ATTR_INVALID_FRAMES,
    ATTR_LAST_COMMANDS,
    ATTR_LAST_RX,
    ATTR_LAST_TX,
    ATTR_VALID_FRAMES,
    CONF_BAUDRATE,
    CONF_DEVICE_ADDRESS,
    DEFAULT_ADDRESS,
    DOMAIN,
    SCAN_INTERVAL,
)
from .diagnostics import (
    decode_error_code,
    decode_error_history,
    decode_information,
    decode_opening_count,
)
from .models import PROFILES, detect_profile, information_signature
from .protocol import CRPError, CRPFrame, decode_frame, encode_request, split_frames
from .transport import CRPTransport


class CAMECRPCoordinator(DataUpdateCoordinator[dict[str, object]]):
    """Own the serial stream and issue conservative CRP read-state requests."""

    def __init__(self, hass: HomeAssistant, config: dict[str, object]) -> None:
        super().__init__(
            hass, logger=logging.getLogger(__name__), name=DOMAIN, update_interval=SCAN_INTERVAL
        )
        self.config = config
        self.transport = CRPTransport(str(config["transport_url"]), int(config[CONF_BAUDRATE]))
        self.address = int(config.get(CONF_DEVICE_ADDRESS, DEFAULT_ADDRESS))
        self.model_key = str(config.get("model", "auto"))
        self.model_name = PROFILES.get(self.model_key.lower(), PROFILES["generic"]).name
        if (
            self.model_key.lower() not in {"auto", "generic"}
            and self.model_key.lower() not in PROFILES
        ):
            self.model_name = self.model_key
        self.info_raw: str | None = None
        self.info_signature: str | None = None
        self.firmware_version: str | None = None
        self.hardware_version: str | None = None
        self.counter = 0
        self._buffer = bytearray()
        self._rx_frames: list[CRPFrame] = []
        self._transaction_lock = asyncio.Lock()
        self.valid_frames = 0
        self.invalid_frames = 0
        self.last_tx: str | None = None
        self.last_rx: str | None = None
        self.last_commands: list[str] = []
        self.last_seen: str | None = None

    async def async_connect(self) -> None:
        await self.transport.async_connect()
        await self._async_read_information()

    async def _async_read_information(self) -> None:
        """Read identification even when a model was selected manually."""
        info = await self._async_read_state(0x10)
        if info is None or len(info) < 5 or info[:3] != b"\x03\x00\x10":
            return
        self.info_raw = info.hex(" ").upper()
        self.info_signature = information_signature(info)
        versions = decode_information(info)
        self.firmware_version = versions["firmware_version"]
        self.hardware_version = versions["hardware_version"]
        if self.model_key.lower() == "auto":
            detected = detect_profile(info)
            if detected.key != "generic":
                self.model_name = detected.name
            elif self.info_signature:
                self.model_name = f"Unmapped CRP ({self.info_signature})"

    async def async_shutdown(self) -> None:
        await self.transport.async_close()

    def _next_counter(self) -> int:
        value = self.counter
        self.counter = (self.counter + 1) & 0xFF
        return value

    async def _async_receive(self, timeout: float = 1.2) -> None:
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            try:
                chunk = await asyncio.wait_for(self.transport.async_read(), timeout=0.2)
            except asyncio.TimeoutError:
                continue
            if not chunk:
                raise ConnectionError("Serial/TCP stream closed")
            for wire in split_frames(chunk, self._buffer):
                self.last_rx = wire.hex(" ").upper()
                try:
                    frame = decode_frame(wire)
                except CRPError:
                    self.invalid_frames += 1
                    continue
                self.valid_frames += 1
                self.last_seen = datetime.now(timezone.utc).isoformat()
                self.last_commands = [command.hex(" ").upper() for command in frame.commands]
                self._rx_frames.append(frame)

    async def _async_request(self, command: bytes) -> list[CRPFrame]:
        async with self._transaction_lock:
            self._rx_frames.clear()
            counter = self._next_counter()
            wire = encode_request(command, address=self.address, counter=counter)
            self.last_tx = wire.hex(" ").upper()
            await self.transport.async_write(wire)
            await self._async_receive()
            # Echoes, other controllers, and late responses are not this reply.
            return [
                frame
                for frame in self._rx_frames
                if not frame.flags & 0x80
                and (frame.source_type, frame.source_address) == (1, self.address)
                and (frame.target_type, frame.target_address) == (0x13, 0x05)
                and frame.counter == counter
            ]

    async def _async_read_state(self, category: int) -> bytes | None:
        """Select the requested state category from a matching response."""
        for frame in await self._async_request(bytes((3, category))):
            for item in frame.commands:
                if len(item) >= 3 and item[0] == 3 and item[2] == category:
                    return item
        return None

    async def _async_update_data(self) -> dict[str, object]:
        try:
            if self.info_raw is None:
                await self._async_read_information()
            state = await self._async_read_state(0x01)
            error = await self._async_read_state(0x03)
            maneuvers = await self._async_read_state(0x12)
            errors_list = await self._async_read_state(0x13)
        except (OSError, ConnectionError, TimeoutError) as err:
            raise UpdateFailed(f"CRP communication failed: {err}") from err
        return {
            "available": state is not None and len(state) >= 5 and state[:3] == b"\x03\x00\x01",
            "state_raw": state.hex(" ").upper() if state else None,
            "firmware_version": self.firmware_version,
            "error_code": decode_error_code(error),
            "opening_count": decode_opening_count(maneuvers),
            "error_history": decode_error_history(errors_list),
            "last_seen": self.last_seen,
            ATTR_LAST_TX: self.last_tx,
            ATTR_LAST_RX: self.last_rx,
            ATTR_LAST_COMMANDS: self.last_commands,
            ATTR_VALID_FRAMES: self.valid_frames,
            ATTR_INVALID_FRAMES: self.invalid_frames,
            "address": self.address,
            "transport": self.config.get("transport_kind"),
            "baudrate": self.config[CONF_BAUDRATE],
            "model": self.model_name,
            "information_raw": self.info_raw,
            "information_signature": self.info_signature,
        }
