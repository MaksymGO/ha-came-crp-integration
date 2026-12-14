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
    CONF_SHOW_CONFIG_ENTITIES,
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
from .models import (
    ENCODER_VALUES_BY_MODEL,
    PROFILES,
    SAFETY_INPUT_BITS,
    detect_profile,
    information_signature,
)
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
    CONFIGURATION_SETTINGS_REFRESH = 60
    SIGNAL_FRESHNESS_MINIMUM = 15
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
        self.signal_freshness_timeout = max(self.SIGNAL_FRESHNESS_MINIMUM, 2 * scan_interval)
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
        self._configuration_settings_cache: dict[str, RegisterValue | None] = {}
        self._configuration_settings_last_read: float | None = None
        self._signal_cache: dict[str, tuple[object, float]] = {}
        self._transport_disconnected = False
        self._reconnect_failures = 0
        self._next_reconnect_at = 0.0

    async def async_connect(self) -> None:
        await self.transport.async_connect()
        try:
            await self._async_read_information()
        except CRPResponseTimeout:
            # Identification is retried during polling; a missed INFORMATION
            # reply should not prevent an otherwise open serial connection.
            return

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

    def _cached_signal(
        self, key: str, value: object | None, *, max_age: float | None = None
    ) -> tuple[object | None, bool, float | None]:
        """Keep a last good value briefly and report whether this poll refreshed it."""
        now = asyncio.get_running_loop().time()
        if value is not None:
            self._signal_cache[key] = (value, now)
            return value, True, 0.0

        cached = self._signal_cache.get(key)
        if cached is None:
            return None, False, None
        age = now - cached[1]
        if age <= (max_age if max_age is not None else self.signal_freshness_timeout):
            return cached[0], False, age
        return None, False, age

    def _valid_state_reply(self, category: int, response: bytes | None) -> bool:
        """Reject malformed/unsupported frames so they cannot refresh stale data."""
        if response is None:
            return False
        if category == 0x01:
            return decode_gate_state(response) is not None
        if category == 0x03:
            return decode_error_code(response) is not None
        if category == 0x06:
            return self._decode_safety_input_state(response) is not None
        if category == 0x12:
            return decode_opening_count(response) is not None
        if category == 0x13:
            return decode_error_history(response) is not None
        return len(response) >= 3 and response[:2] == b"\x03\x00" and response[2] == category

    async def _async_read_cached_state(
        self, category: int
    ) -> tuple[bytes | None, bool, float | None]:
        """Read state, retaining only gate motion briefly across a missed reply."""
        try:
            response = await self._async_read_state(category)
        except CRPResponseTimeout:
            response = None
        if not self._valid_state_reply(category, response):
            response = None
        if category != 0x01:
            return response, response is not None, 0.0 if response is not None else None
        value, fresh, age = self._cached_signal(f"state_{category:02x}", response)
        return value if isinstance(value, bytes) else None, fresh, age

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
                try:
                    await self._async_read_information()
                except CRPResponseTimeout:
                    pass
            has_gate_state = self.supports_gate or self.supports_motion_command("partial_open")
            state, state_fresh, state_age = await self._async_read_cached_state(0x01)
            error, error_fresh, error_age = await self._async_read_cached_state(0x03)
            maneuvers, maneuvers_fresh, maneuvers_age = await self._async_read_cached_state(0x12)
            errors_list, errors_fresh, errors_age = await self._async_read_cached_state(0x13)
            if self._safety_input_monitoring and self.profile.safety_input_masks:
                safety_state, safety_fresh, safety_age = await self._async_read_cached_state(0x06)
            else:
                safety_state, safety_fresh, safety_age = None, False, None
            safety_configuration = (
                await self._async_read_safety_input_configuration()
                if self._safety_input_monitoring
                else {}
            )
            if self.supports_configuration_setting("opening_direction"):
                try:
                    direction_read = await self._async_read_direction()
                except CRPResponseTimeout:
                    direction_read = None
                direction, direction_fresh, direction_age = self._cached_signal(
                    "opening_direction", direction_read
                )
            else:
                direction, direction_fresh, direction_age = None, False, None
            if self.supports_configuration_setting("partial_opening_percentage"):
                try:
                    partial_read = await self._async_read_register(36)
                except CRPResponseTimeout:
                    partial_read = None
                partial_opening, partial_fresh, partial_age = self._cached_signal(
                    "partial_opening_percentage", partial_read
                )
            else:
                partial_opening, partial_fresh, partial_age = None, False, None
            configuration_settings = (
                await self._async_read_configuration_settings()
                if self.config.get(CONF_SHOW_CONFIG_ENTITIES, False)
                else {}
            )
        except CRPResponseTimeout as err:
            raise UpdateFailed(f"CRP controller did not reply: {err}") from err
        except (OSError, ConnectionError, TimeoutError) as err:
            self._transport_disconnected = True
            raise UpdateFailed(f"CRP communication failed: {err}") from err
        return {
            "available": bool(self.transport.is_connected),
            "gate_state": decode_gate_state(state) if has_gate_state else None,
            "gate_state_fresh": state_fresh,
            "gate_state_age_seconds": state_age,
            "gate_position": decode_gate_position(state) if self.supports_position else None,
            "direction": direction,
            "partial_opening_percentage": partial_opening.value if partial_opening else None,
            "partial_opening_min": partial_opening.minimum if partial_opening else None,
            "partial_opening_max": partial_opening.maximum if partial_opening else None,
            "partial_opening_fresh": partial_fresh,
            "partial_opening_age_seconds": partial_age,
            "direction_fresh": direction_fresh,
            "direction_age_seconds": direction_age,
            **{
                field: setting.value if setting is not None else None
                for key, setting in configuration_settings.items()
                for field in (f"setting_{key}",)
            },
            **{
                field: getattr(setting, bound) if setting is not None else None
                for key, setting in configuration_settings.items()
                for bound in ("minimum", "maximum")
                for field in (f"setting_{key}_{bound}",)
            },
            "state_raw": state.hex(" ").upper() if state else None,
            "state_raw_fresh": state_fresh,
            "error_code_fresh": error_fresh,
            "error_code_age_seconds": error_age,
            "opening_count_fresh": maneuvers_fresh,
            "opening_count_age_seconds": maneuvers_age,
            "error_history_fresh": errors_fresh,
            "error_history_age_seconds": errors_age,
            "safety_inputs_fresh": safety_fresh,
            "safety_inputs_age_seconds": safety_age,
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
        """Expose a cover when XML or an override maps Open and Close."""
        commands = self.profile.motion_commands or {}
        return "open" in commands and "close" in commands

    @property
    def supports_position(self) -> bool:
        """Only decode position for profiles where its AUTOMATION byte is known."""
        return self.profile.position_supported

    def supports_register(self, register: int) -> bool:
        """Only expose settings declared by the selected/detected model profile."""
        return (
            register in (self.profile.registers or {})
            or register in (self.profile.configuration_settings or {}).values()
        )

    def supports_configuration_setting(self, key: str) -> bool:
        """Return whether this model maps a setting to a supported register."""
        return key in (self.profile.configuration_settings or {})

    def supports_motion_command(self, action: str) -> bool:
        """Return whether this controller profile has a mapped motion command."""
        return action in (self.profile.motion_commands or {})

    def supports_configuration_command(self, action: str) -> bool:
        """Return whether this profile maps a configuration/setup action."""
        return action in (self.profile.configuration_commands or {})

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
                try:
                    result = await self._async_read_register(register)
                except CRPResponseTimeout:
                    result = None
                value, _, _ = self._cached_signal(
                    f"safety_configuration_{key}",
                    result.value if result is not None else None,
                    max_age=2 * self.SAFETY_CONFIGURATION_REFRESH,
                )
                values[key] = value if isinstance(value, int) else None
            self._safety_input_configuration = values
            self._safety_configuration_last_read = now
        return dict(self._safety_input_configuration)

    async def _async_read_configuration_settings(
        self,
    ) -> dict[str, RegisterValue | None]:
        """Read optional settings at a slower cadence to limit bus traffic."""
        now = asyncio.get_running_loop().time()
        if (
            self._configuration_settings_last_read is None
            or now - self._configuration_settings_last_read >= self.CONFIGURATION_SETTINGS_REFRESH
        ):
            settings = self.profile.configuration_settings or {}
            values = {}
            for key, register in settings.items():
                if key in {"partial_opening_percentage", "opening_direction"}:
                    continue
                try:
                    result = await self._async_read_register(register)
                except CRPResponseTimeout:
                    result = None
                setting, _, _ = self._cached_signal(
                    f"configuration_{key}",
                    result,
                    max_age=2 * self.CONFIGURATION_SETTINGS_REFRESH,
                )
                values[key] = setting if isinstance(setting, RegisterValue) else None
            self._configuration_settings_cache = values
            self._configuration_settings_last_read = now
        return dict(self._configuration_settings_cache)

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
        if not self.supports_configuration_setting("partial_opening_percentage"):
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
                try:
                    state = decode_gate_state(await self._async_read_state(1))
                except CRPResponseTimeout:
                    state = None
                if (
                    state is None
                    and action != "stop"
                    and not self.config.get(CONF_ALLOW_COMMANDS_WITHOUT_STATE, False)
                ):
                    raise HomeAssistantError(
                        "A fresh controller state is required; the command was not sent"
                    )
                if (
                    action == "partial_open"
                    and state is not None
                    and state
                    not in (
                        "closed",
                        "stopped",
                    )
                ):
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

    async def async_calibrate(self) -> None:
        """Start the mapped calibration action once from a confirmed closed state."""
        command = (self.profile.configuration_commands or {}).get("calibrate")
        if command is None:
            raise HomeAssistantError("Calibration is unsupported for this controller")
        try:
            async with self._operation_lock:
                state = decode_gate_state(await self._async_read_state(1))
                if state != "closed":
                    raise HomeAssistantError(
                        "Calibration can only be started when the gate is confirmed closed"
                    )
                frames = await self._async_request(command)
                if not any(command[:1] + b"\x00" in frame.commands for frame in frames):
                    raise HomeAssistantError("Calibration was not acknowledged; it was not retried")
        except (OSError, TimeoutError) as err:
            raise HomeAssistantError(
                "Calibration communication failed; command was not retried"
            ) from err
        finally:
            await self.async_request_refresh()

    async def async_set_direction(self, option: str) -> None:
        """Write model-mapped F54 once and verify by reading the controller back."""
        if not self.supports_configuration_setting("opening_direction") or option not in (
            "left",
            "right",
        ):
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

    async def async_set_configuration_setting(self, key: str, value: int | str) -> None:
        """Write one mapped setting once, then verify by reading it back."""
        register = (self.profile.configuration_settings or {}).get(key)
        if register is None or key in {"partial_opening_percentage", "opening_direction"}:
            raise HomeAssistantError(f"{key} is unsupported for this controller")

        if key == "encoder":
            options = ENCODER_VALUES_BY_MODEL.get(self.profile.key, {})
            if value not in options:
                raise HomeAssistantError("Unsupported encoder option")
            raw_value = options[str(value)]
        elif isinstance(value, int) and not isinstance(value, bool):
            raw_value = value
        else:
            raise HomeAssistantError("Invalid controller setting value")

        try:
            async with self._operation_lock:
                state = decode_gate_state(await self._async_read_state(1))
                if state not in ("open", "closed", "partially_open", "stopped"):
                    raise HomeAssistantError(
                        "Controller settings can only be changed while the gate is stationary"
                    )
                current = await self._async_read_register(register)
                if current is None:
                    raise HomeAssistantError(f"Could not read F{register} from the controller")
                if not current.minimum <= raw_value <= current.maximum:
                    raise HomeAssistantError(
                        f"F{register} must be between {current.minimum} and {current.maximum}"
                    )
                if (
                    key == "encoder"
                    and raw_value not in ENCODER_VALUES_BY_MODEL[self.profile.key].values()
                ):
                    raise HomeAssistantError("Unsupported encoder option")
                await self._async_request(b"\x21\x00" + bytes((register, raw_value)))
                verified = await self._async_read_register(register)
                if verified is None or verified.value != raw_value:
                    raise HomeAssistantError(
                        f"F{register} change could not be verified; it was not retried"
                    )
        except (OSError, TimeoutError) as err:
            raise HomeAssistantError(
                f"F{register} communication failed; write was not retried"
            ) from err
        finally:
            self._configuration_settings_last_read = None
            await self.async_request_refresh()
