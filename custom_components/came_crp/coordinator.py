"""Polling and diagnostic state for a CAME CRP controller."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    ATTR_INVALID_FRAMES,
    ATTR_LAST_COMMANDS,
    ATTR_LAST_RX,
    ATTR_LAST_TX,
    CONF_ALLOW_COMMANDS_WITHOUT_STATE,
    CONF_BAUDRATE,
    CONF_DEVICE_ADDRESS,
    CONF_SCAN_INTERVAL,
    DEFAULT_ADDRESS,
    DEFAULT_BAUDRATE,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .diagnostics import (
    decode_error_code,
    decode_error_history,
    decode_information,
    decode_opening_count,
)
from .gate import decode_direction, decode_gate_position, decode_gate_state
from .models import PROFILES, SAFETY_INPUT_BITS, detect_profile, information_signature
from .protocol import CRPError, CRPFrame, decode_frame, encode_request, split_frames
from .transport import CRPTransport


class RegisterValue(NamedTuple):
    """Value and controller-reported bounds for a one-byte register."""

    value: int
    minimum: int
    maximum: int


class CRPResponseTimeout(TimeoutError):
    """A CRP request got no matching response before its protocol timeout."""


class CAMECRPCoordinator(DataUpdateCoordinator[dict[str, object]]):
    """Serialize polling, gate commands, and verified controller setting writes."""

    SAFETY_CONFIGURATION_REFRESH = 300
    RECONNECT_BACKOFF_SECONDS = (1, 2, 5, 10, 30, 60)

    def __init__(self, hass: HomeAssistant, config: dict[str, object]) -> None:
        scan_interval = int(config.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        super().__init__(
            hass,
            logger=logging.getLogger(__name__),
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.config = config
        self.baudrate = int(config.get(CONF_BAUDRATE, DEFAULT_BAUDRATE))
        self.transport = CRPTransport(str(config["transport_url"]), self.baudrate)
        self.address = int(config.get(CONF_DEVICE_ADDRESS, DEFAULT_ADDRESS))
        self.model_key = str(config.get("model", "auto"))
        self.model_name = PROFILES.get(self.model_key.lower(), PROFILES["generic"]).name
        if (
            self.model_key.lower() not in {"auto", "generic"}
            and self.model_key.lower() not in PROFILES
        ):
            self.model_name = self.model_key
        self.profile = PROFILES.get(self.model_key.lower(), PROFILES["generic"])
        self._operation_lock = asyncio.Lock()
        self.info_raw: str | None = None
        self.info_signature: str | None = None
        self.firmware_version: str | None = None
        self.hardware_version: str | None = None
        self.counter = 0
        self._buffer = bytearray()
        self._rx_frames: list[CRPFrame] = []
        self._transaction_lock = asyncio.Lock()
        self.invalid_frames = 0
        self.last_tx: str | None = None
        self.last_rx: str | None = None
        self.last_commands: list[str] = []
        self.last_seen: str | None = None
        self._safety_input_configuration: dict[str, int | None] = {}
        self._safety_configuration_last_read: float | None = None
        self._safety_input_monitoring = False
        self._transport_disconnected = False
        self._reconnect_failures = 0
        self._next_reconnect_at = 0.0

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
            self.profile = detected
            if detected.key != "generic":
                self.model_name = detected.name
            elif self.info_signature:
                self.model_name = f"Unmapped CRP ({self.info_signature})"

    async def async_shutdown(self) -> None:
        self._transport_disconnected = True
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
                self.last_seen = datetime.now(timezone.utc).isoformat()
                self.last_commands = [command.hex(" ").upper() for command in frame.commands]
                self._rx_frames.append(frame)
                if (
                    not frame.flags & 0x80
                    and (frame.source_type, frame.source_address) == (1, self.address)
                    and (frame.target_type, frame.target_address) == (0x13, 5)
                    and frame.counter == (self.counter - 1) & 0xFF
                ):
                    return
        raise CRPResponseTimeout(f"No matching CRP response within {timeout:g}s")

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

    async def async_send_raw_command(self, command_text: str) -> bool:
        """Send one hex-encoded CRP command item; return whether it got a reply."""
        try:
            command = bytes.fromhex(command_text)
        except ValueError as err:
            raise HomeAssistantError("Enter CRP command bytes as hexadecimal, e.g. 10 04") from err
        if not command:
            raise HomeAssistantError("CRP command cannot be empty")
        if len(command) > 255:
            raise HomeAssistantError("CRP command cannot exceed 255 bytes")

        try:
            async with self._operation_lock:
                try:
                    await self._async_request(command)
                except CRPResponseTimeout:
                    return False
                return True
        except (OSError, ConnectionError, TimeoutError) as err:
            raise HomeAssistantError(
                "Raw CRP command failed or timed out; it was sent at most once and was not retried"
            ) from err
        finally:
            await self.async_request_refresh()

    async def _async_read_state(self, category: int) -> bytes | None:
        """Select the requested state category from a matching response."""
        for frame in await self._async_request(bytes((3, category))):
            for item in frame.commands:
                if len(item) >= 3 and item[0] == 3 and item[2] == category:
                    return item
        return None

    async def _async_update_data(self) -> dict[str, object]:
        async with self._operation_lock:
            reconnected = False
            if self._transport_disconnected:
                await self._async_reconnect()
                reconnected = True

            try:
                return await self._async_poll()
            except UpdateFailed as err:
                if not self._transport_disconnected:
                    raise
                if reconnected:
                    await self.transport.async_close()
                    delay = self._schedule_reconnect()
                    raise UpdateFailed(
                        f"CRP communication failed after reconnect; retrying in {delay}s: {err}"
                    ) from err

                await self._async_reconnect()
                try:
                    return await self._async_poll()
                except UpdateFailed as retry_err:
                    if self._transport_disconnected:
                        await self.transport.async_close()
                        delay = self._schedule_reconnect()
                        raise UpdateFailed(
                            f"CRP communication failed after reconnect; retrying in {delay}s: "
                            f"{retry_err}"
                        ) from retry_err
                    raise

    def _schedule_reconnect(self) -> int:
        """Back off repeated reconnect attempts while the transport is offline."""
        index = min(self._reconnect_failures, len(self.RECONNECT_BACKOFF_SECONDS) - 1)
        delay = self.RECONNECT_BACKOFF_SECONDS[index]
        self._reconnect_failures += 1
        self._next_reconnect_at = asyncio.get_running_loop().time() + delay
        return delay

    async def _async_reconnect(self) -> None:
        """Reopen the stream and re-read identification without replaying commands."""
        now = asyncio.get_running_loop().time()
        if now < self._next_reconnect_at:
            delay = max(1, int(self._next_reconnect_at - now))
            raise UpdateFailed(f"CRP transport is offline; reconnecting in {delay}s")

        await self.transport.async_close()
        self._buffer.clear()
        self._rx_frames.clear()
        try:
            await self.async_connect()
        except (OSError, ConnectionError, TimeoutError) as err:
            await self.transport.async_close()
            self._transport_disconnected = True
            delay = self._schedule_reconnect()
            raise UpdateFailed(f"CRP reconnect failed; retrying in {delay}s: {err}") from err

        self._transport_disconnected = False
        self._reconnect_failures = 0
        self._next_reconnect_at = 0.0

    async def _async_poll(self) -> dict[str, object]:
        try:
            if self.info_raw is None:
                await self._async_read_information()
            has_gate_state = self.supports_gate or self.supports_motion_command("partial_open")
            state = await self._async_read_state(0x01)
            error = await self._async_read_state(0x03)
            maneuvers = await self._async_read_state(0x12)
            errors_list = await self._async_read_state(0x13)
            safety_state = (
                await self._async_read_state(0x06)
                if self._safety_input_monitoring and self.profile.safety_input_masks
                else None
            )
            safety_configuration = (
                await self._async_read_safety_input_configuration()
                if self._safety_input_monitoring
                else {}
            )
            direction = await self._async_read_direction() if self.supports_gate else None
            partial_opening = (
                await self._async_read_register(36) if self.supports_register(36) else None
            )
        except CRPResponseTimeout as err:
            raise UpdateFailed(f"CRP controller did not reply: {err}") from err
        except (OSError, ConnectionError, TimeoutError) as err:
            self._transport_disconnected = True
            raise UpdateFailed(f"CRP communication failed: {err}") from err
        return {
            "available": state is not None and len(state) >= 5 and state[:3] == b"\x03\x00\x01",
            "gate_state": decode_gate_state(state) if has_gate_state else None,
            "gate_position": decode_gate_position(state) if self.supports_gate else None,
            "direction": direction,
            "partial_opening_percentage": partial_opening.value if partial_opening else None,
            "partial_opening_min": partial_opening.minimum if partial_opening else None,
            "partial_opening_max": partial_opening.maximum if partial_opening else None,
            "state_raw": state.hex(" ").upper() if state else None,
            "firmware_version": self.firmware_version,
            "error_code": decode_error_code(error),
            "opening_count": decode_opening_count(maneuvers),
            "error_history": decode_error_history(errors_list),
            "safety_inputs": self._decode_safety_input_state(safety_state),
            "safety_input_configuration": safety_configuration,
            "last_seen": self.last_seen,
            ATTR_LAST_TX: self.last_tx,
            ATTR_LAST_RX: self.last_rx,
            ATTR_LAST_COMMANDS: self.last_commands,
            ATTR_INVALID_FRAMES: self.invalid_frames,
            "address": self.address,
            "transport": self.config.get("transport_kind"),
            "baudrate": self.baudrate,
            "model": self.model_name,
            "information_raw": self.info_raw,
            "information_signature": self.info_signature,
        }

    @property
    def supports_gate(self) -> bool:
        """Only expose controls for models with a validated command map."""
        commands = self.profile.motion_commands or {}
        return "open" in commands and "close" in commands

    def supports_register(self, register: int) -> bool:
        """Only expose settings declared by the selected/detected model profile."""
        return register in (self.profile.registers or {})

    def supports_motion_command(self, action: str) -> bool:
        """Return whether this controller profile has a mapped motion command."""
        return action in (self.profile.motion_commands or {})

    def enable_safety_input_monitoring(self) -> None:
        """Poll safety inputs when the binary-sensor platform is loaded."""
        self._safety_input_monitoring = bool(self.safety_input_registers)

    @property
    def safety_input_registers(self) -> dict[str, int]:
        """Return configuration registers for inputs enabled by this model's mask."""
        masks = self.profile.safety_input_masks
        registers = self.profile.safety_input_registers or {}
        if masks is None:
            return {}
        return {
            key: register
            for key, register in registers.items()
            if key in SAFETY_INPUT_BITS
            and masks[SAFETY_INPUT_BITS[key][0]] & (1 << SAFETY_INPUT_BITS[key][1])
        }

    async def _async_read_safety_input_configuration(self) -> dict[str, int | None]:
        """Read configured input functions occasionally, not on every fast poll."""
        if not self.safety_input_registers:
            return {}

        now = asyncio.get_running_loop().time()
        if (
            self._safety_configuration_last_read is None
            or now - self._safety_configuration_last_read >= self.SAFETY_CONFIGURATION_REFRESH
        ):
            values = {}
            for key, register in self.safety_input_registers.items():
                result = await self._async_read_register(register)
                values[key] = result.value if result is not None else None
            self._safety_input_configuration = values
            self._safety_configuration_last_read = now
        return dict(self._safety_input_configuration)

    def _decode_safety_input_state(self, response: bytes | None) -> dict[str, bool] | None:
        """Decode WIRED/RIO/BUS bits only for positions in the model mask."""
        masks = self.profile.safety_input_masks
        if (
            response is None
            or masks is None
            or len(response) != 6
            or response[:3] != b"\x03\x00\x06"
        ):
            return None

        result = {}
        for key in self.safety_input_registers:
            category, bit, _ = SAFETY_INPUT_BITS[key]
            result[key] = bool(response[3 + category] & (1 << bit))
        return result

    async def _async_read_register(self, register: int) -> RegisterValue | None:
        """Read a one-byte register, including the bounds reported by the controller."""
        for frame in await self._async_request(b"\x20\x00" + bytes((register,))):
            for item in frame.commands:
                if (
                    len(item) == 9
                    and item[:4] == b"\x20\x00\x00" + bytes((register,))
                    and item[1] == 0
                    and item[6] <= item[7]
                ):
                    return RegisterValue(value=item[8], minimum=item[6], maximum=item[7])
        return None

    async def async_set_partial_opening(self, value: int) -> None:
        """Write F36 once and verify it by reading the register back."""
        if not self.supports_register(36):
            raise HomeAssistantError("F36 is unsupported for this controller")
        try:
            async with self._operation_lock:
                state = decode_gate_state(await self._async_read_state(1))
                if state not in ("open", "closed", "partially_open", "stopped"):
                    raise HomeAssistantError("F36 can only be changed while the gate is stationary")
                current = await self._async_read_register(36)
                if current is None:
                    raise HomeAssistantError("Could not read the F36 range from the controller")
                if not current.minimum <= value <= current.maximum:
                    raise HomeAssistantError(
                        f"F36 must be between {current.minimum}% and {current.maximum}%"
                    )
                frames = await self._async_request(b"\x21\x00\x24" + bytes((value,)))
                if any(
                    item[:1] == b"\x21" and item[1:2] != b"\x00"
                    for frame in frames
                    for item in frame.commands
                ):
                    raise HomeAssistantError("Controller rejected the F36 change")
                verified = await self._async_read_register(36)
                if verified is None or verified.value != value:
                    raise HomeAssistantError("F36 change could not be verified; it was not retried")
        except (OSError, TimeoutError) as err:
            raise HomeAssistantError("F36 communication failed; write was not retried") from err
        finally:
            await self.async_request_refresh()

    async def _async_read_direction(self) -> str | None:
        for frame in await self._async_request(b"\x20\x00\x36"):
            for item in frame.commands:
                direction = decode_direction(item)
                if direction is not None:
                    return direction
        return None

    async def async_gate_command(self, action: str) -> None:
        """Send once; a missing acknowledgment must never cause a retry."""
        commands = self.profile.motion_commands or {}
        if action not in commands:
            raise HomeAssistantError("Gate control is unsupported for this controller")
        command = commands[action]
        try:
            async with self._operation_lock:
                if action == "partial_open":
                    try:
                        state = decode_gate_state(await self._async_read_state(1))
                    except CRPResponseTimeout:
                        if not self.config.get(CONF_ALLOW_COMMANDS_WITHOUT_STATE, False):
                            raise
                        state = None
                    if state is not None and state not in ("closed", "stopped"):
                        raise HomeAssistantError(
                            "Partial opening is only allowed when the gate is closed or stopped"
                        )
                frames = await self._async_request(command)
                if not any(command[:1] + b"\x00" in frame.commands for frame in frames):
                    raise HomeAssistantError(
                        "Gate command was not acknowledged; it was not retried"
                    )
        except (OSError, TimeoutError) as err:
            raise HomeAssistantError("Gate communication failed; command was not retried") from err
        finally:
            await self.async_request_refresh()

    async def async_set_direction(self, option: str) -> None:
        """Write ZBX7N F54 once and verify by reading the controller back."""
        if not self.supports_gate or option not in ("left", "right"):
            raise HomeAssistantError("Unsupported gate direction")
        try:
            async with self._operation_lock:
                state = decode_gate_state(await self._async_read_state(1))
                if state not in ("open", "closed", "partially_open", "stopped"):
                    raise HomeAssistantError(
                        "Direction can only be changed while the gate is stationary"
                    )
                # SetUp Pro pkt_WriteRegS removes the item size from the wire.
                frames = await self._async_request(b"\x21\x00\x36" + bytes([option == "right"]))
                if any(
                    item[:1] == b"\x21" and item[1:2] != b"\x00"
                    for frame in frames
                    for item in frame.commands
                ):
                    raise HomeAssistantError("Controller rejected the direction change")
                if await self._async_read_direction() != option:
                    raise HomeAssistantError(
                        "Direction change could not be verified; it was not retried"
                    )
        except (OSError, TimeoutError) as err:
            raise HomeAssistantError(
                "Direction communication failed; write was not retried"
            ) from err
        finally:
            await self.async_request_refresh()
