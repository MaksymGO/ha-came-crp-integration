"""Regression tests using physical ZBX7N diagnostic responses."""

from __future__ import annotations

import asyncio
import importlib
import types
from dataclasses import replace
from unittest.mock import AsyncMock, Mock

import pytest

diagnostics = importlib.import_module("custom_components.came_crp.diagnostics")
protocol = importlib.import_module("custom_components.came_crp.protocol")
INFO = bytes.fromhex("03 00 10 01 04 00 00 03 01 04 00 00 00 01")
STATE = bytes.fromhex("03 00 01 10 00")
ERROR = bytes.fromhex("03 00 03 00")
MANEUVERS = bytes.fromhex("03 00 12 00 00 05 5e 00 00 04 ca") + bytes(16)
ERROR_HISTORY = bytes.fromhex("03 00 13 08 08 08 08 0e 0e 0e 0e")


def test_live_information_version_byte_order():
    assert diagnostics.decode_information(INFO) == {
        "firmware_version": "1.3.4",
        "hardware_version": "1",
    }
    assert diagnostics.decode_information(INFO[:10]) == {
        "firmware_version": "1.3.4",
        "hardware_version": None,
    }


@pytest.mark.parametrize("command", [b"", INFO[:9], b"\x03\xff\x10", STATE])
def test_missing_or_failed_information_does_not_invent_version(command):
    assert diagnostics.decode_information(command)["firmware_version"] is None


def test_live_current_error_is_distinct_from_history():
    assert diagnostics.decode_error_code(ERROR) == 0
    assert diagnostics.decode_error_code(bytes.fromhex("03 00 03 0e")) == 14
    assert diagnostics.decode_error_code(bytes.fromhex("03 00 13 08 0e")) is None


def test_live_opening_counter_uses_first_big_endian_field():
    assert diagnostics.decode_opening_count(MANEUVERS) == 1374
    assert diagnostics.decode_opening_count(bytes.fromhex("03 00 12 ff ff ff ff")) == 2**32 - 1
    assert diagnostics.decode_opening_count(bytes.fromhex("03 00 12 00 00 00 00")) == 0


@pytest.mark.parametrize("command", [None, b"", b"\x03", b"\x03\xff\x12", MANEUVERS[:6]])
def test_missing_or_unsupported_count_is_not_zero(command):
    assert diagnostics.decode_opening_count(command) is None


@pytest.mark.parametrize("command", [None, b"", b"\x03\xff\x03", ERROR[:3]])
def test_missing_or_unsupported_error_is_not_healthy(command):
    assert diagnostics.decode_error_code(command) is None


def test_live_history_keeps_duplicates_and_is_not_current_error():
    codes = diagnostics.decode_error_history(ERROR_HISTORY)
    assert codes == [8, 8, 8, 8, 14, 14, 14, 14]
    assert diagnostics.format_error_history(codes) == "E8 \u00d74; E14 \u00d74"
    assert diagnostics.decode_error_code(ERROR_HISTORY) is None


@pytest.mark.parametrize("command", [None, b"", b"\x03", b"\x03\xff\x13", ERROR])
def test_unsupported_history_is_not_empty_history(command):
    assert diagnostics.decode_error_history(command) is None


def test_empty_history_and_unknown_error_codes():
    assert diagnostics.decode_error_history(bytes.fromhex("03 00 13 00 00")) == []
    assert diagnostics.format_error_history([]) == "No errors"
    assert diagnostics.decode_error_history(bytes.fromhex("03 00 13 ff 00 0e")) == [255, 14]
    assert diagnostics.format_error_history([255, 14]) == "E255 \u00d71; E14 \u00d71"
    assert len(diagnostics.format_error_history(list(range(1, 256)))) <= 255


@pytest.fixture
def runtime(hass, monkeypatch):
    """Use Home Assistant's real coordinator and entity classes in tests."""
    module = importlib.import_module("custom_components.came_crp.coordinator")
    monkeypatch.setattr(
        module,
        "CRPTransport",
        lambda *args: types.SimpleNamespace(
            async_connect=AsyncMock(),
            async_close=AsyncMock(),
            async_write=AsyncMock(),
            is_connected=True,
        ),
    )

    class Runtime:
        def __getattr__(self, name):
            return getattr(module, name)

    runtime = Runtime()
    runtime.hass = hass
    return runtime


def make_coordinator(runtime, model="auto"):
    return runtime.CAMECRPCoordinator(
        runtime.hass,
        {"transport_url": "socket://test:6638", "baudrate": 38400, "model": model},
    )


def response(command, counter=0):
    return protocol.decode_frame(
        protocol.encode_request(
            command,
            flags=0x60,
            source_type=1,
            source_address=1,
            target_type=0x13,
            address=5,
            counter=counter,
        )
    )


@pytest.mark.parametrize("model", ["auto", "zbx7n", "manual-model"])
async def test_information_read_for_auto_and_manual_models(runtime, model):
    coordinator = make_coordinator(runtime, model)
    coordinator._async_request = AsyncMock(return_value=[response(INFO)])
    await coordinator.async_connect()
    coordinator._async_request.assert_awaited_once_with(b"\x03\x10")
    assert coordinator.firmware_version == "1.3.4"
    assert coordinator.hardware_version == "1"
    assert coordinator.model_name == ("manual-model" if model == "manual-model" else "ZBX7N")


async def test_poll_decodes_live_values_and_does_not_keep_stale_error(runtime):
    coordinator = make_coordinator(runtime)
    payloads = {0x10: INFO, 1: STATE, 3: ERROR, 0x12: MANEUVERS, 0x13: ERROR_HISTORY}

    async def request(command):
        if command == b"\x20\x00\x36":
            return [response(bytes.fromhex("20 00 00 36 1b 01 00 01 01"))]
        if command == b"\x20\x00\x24":
            return [response(bytes.fromhex("20 00 00 24 1b 01 0a 50 14"))]
        return [response(payloads[command[1]])]

    coordinator._async_request = AsyncMock(side_effect=request)
    data = await coordinator._async_update_data()
    assert data["available"] is True
    assert data["model"] == "ZBX7N"
    assert data["firmware_version"] == "1.3.4"
    assert data["error_code"] == 0
    assert data["opening_count"] == 1374
    assert data["partial_opening_percentage"] == 20
    assert data["error_history"] == [8, 8, 8, 8, 14, 14, 14, 14]
    assert data["state_raw"] == "03 00 01 10 00"
    assert [call.args[0] for call in coordinator._async_request.await_args_list] == [
        b"\x03\x10",
        b"\x03\x01",
        b"\x03\x03",
        b"\x03\x12",
        b"\x03\x13",
        b"\x20\x00\x36",
        b"\x20\x00\x24",
    ]
    payloads[3] = b"\x03\xff\x03"
    payloads[0x12] = b"\x03"
    payloads[0x13] = b"\x03\xff\x13"
    data = await coordinator._async_update_data()
    assert data["available"] is True
    assert data["error_code"] is None
    assert data["opening_count"] is None
    assert data["error_history"] is None


async def test_request_rejects_echo_other_address_and_late_response(runtime):
    coordinator = make_coordinator(runtime)
    matching = response(ERROR)
    rejected = [
        replace(matching, flags=0xE0),
        replace(matching, counter=255),
        replace(matching, source_address=2),
        replace(matching, source_type=2),
        replace(matching, target_address=6),
        replace(matching, target_type=0xCA),
    ]

    async def receive():
        coordinator._rx_frames.extend([*rejected, matching])

    coordinator._async_receive = receive
    assert await coordinator._async_request(b"\x03\x03") == [matching]


async def test_error_entity_current_error_unknown_and_disconnection(runtime):
    binary = importlib.import_module(f"{runtime.__package__}.binary_sensor")
    coordinator = make_coordinator(runtime)
    entry = types.SimpleNamespace(entry_id="gate", data={"name": "Front gate"})
    sensor = binary.CAMECRPErrorSensor(coordinator, entry)
    assert sensor._attr_device_class == "problem"
    assert sensor._attr_entity_category == "diagnostic"
    for code, expected in ((0, False), (8, True), (14, True), (None, None)):
        coordinator.data = {
            "available": True,
            "error_code": code,
            "error_code_fresh": code is not None,
        }
        assert sensor.is_on is expected
        assert sensor.available is (code is not None)
        assert sensor.extra_state_attributes == {"error_code": code}
    coordinator.data = {"available": False, "error_code": 0}
    assert sensor.available is False
    coordinator.data = {"available": True, "error_code": 0}
    coordinator.last_update_success = False
    assert sensor.available is False


async def test_device_metadata_uses_discovered_model_and_version(runtime):
    entity = importlib.import_module(f"{runtime.__package__}.entity")
    coordinator = make_coordinator(runtime)
    coordinator.model_name = "ZBX7N"
    coordinator.firmware_version = "1.3.4"
    coordinator.hardware_version = "1"
    entry = types.SimpleNamespace(entry_id="gate", data={"name": "Front gate", "model": "auto"})
    device = entity.CAMECRPEntity(coordinator, entry).device_info
    assert device["identifiers"] == {("came_crp", "gate")}
    assert device["model"] == "ZBX7N"
    assert device["sw_version"] == "1.3.4"
    assert device["hw_version"] == "1"
    assert device["manufacturer"] == "CAME"
    assert "serial_number" not in device


async def test_history_entity_and_metadata_sensor_removal(runtime):
    sensors = importlib.import_module(f"{runtime.__package__}.sensor")
    descriptions = {description.key: description for description in sensors.DESCRIPTIONS}
    assert "model" not in descriptions
    assert "firmware_version" not in descriptions
    assert descriptions["error_history"].entity_category == "diagnostic"
    coordinator = make_coordinator(runtime)
    entry = types.SimpleNamespace(entry_id="gate", data={})
    history = sensors.CAMECRPSensor(coordinator, entry, descriptions["error_history"])
    coordinator.data = {"available": True, "error_history": [8, 8, 14]}
    assert history.available is True
    assert history.native_value == "E8 \u00d72; E14 \u00d71"
    assert history.extra_state_attributes == {
        "error_codes": [8, 8, 14],
        "errors": ["E8", "E8", "E14"],
    }
    coordinator.data["error_history"] = []
    assert history.available is True
    assert history.native_value == "No errors"
    coordinator.data["error_history"] = None
    assert history.available is False
    assert history.native_value is None
    assert history.extra_state_attributes == {"error_codes": None, "errors": None}


async def test_reload_retires_only_metadata_entities_for_this_entry(runtime, hass):
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant.common import MockConfigEntry

    entry = MockConfigEntry(domain="came_crp", data={})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    for key in ("model", "firmware_version", "valid_frames"):
        registry.async_get_or_create(
            "sensor", "came_crp", f"{entry.entry_id}_{key}", config_entry=entry
        )

    entrypoint = importlib.import_module("custom_components.came_crp")
    entrypoint._remove_metadata_sensors(hass, entry)
    assert registry.async_get_entity_id("sensor", "came_crp", f"{entry.entry_id}_model") is None
    assert (
        registry.async_get_entity_id("sensor", "came_crp", f"{entry.entry_id}_firmware_version")
        is None
    )
    assert (
        registry.async_get_entity_id("sensor", "came_crp", f"{entry.entry_id}_valid_frames")
        is not None
    )
    entrypoint._remove_valid_frame_sensor(hass, entry)
    assert (
        registry.async_get_entity_id("sensor", "came_crp", f"{entry.entry_id}_valid_frames") is None
    )


@pytest.mark.parametrize(
    "code, expected",
    [
        (0x10, "open"),
        (0x11, "closed"),
        (0x12, "partially_open"),
        (0x13, "stopped"),
        (0x20, "opening"),
        (0x21, "closing"),
        (0x22, "partially_opening"),
        (0xFF, None),
        (0, None),
    ],
)
async def test_gate_state_from_controller(runtime, code, expected):
    gate = importlib.import_module(f"{runtime.__package__}.gate")
    assert gate.decode_gate_state(bytes([3, 0, 1, code, 0])) == expected
    assert gate.decode_gate_state(bytes([3, 255, 1, code, 0])) is None
    assert gate.decode_gate_state(None) is None
    assert gate.decode_gate_state(b"\x03\x00\x01\x10") is None


async def test_gate_controls_use_exact_verified_commands_and_refresh(runtime):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator._async_request = AsyncMock(
        side_effect=[
            [response(STATE)],
            [response(b"\x10\x00")],
            [response(STATE)],
            [response(b"\x10\x00")],
            [response(STATE)],
            [response(b"\x01\x00")],
        ]
    )
    coordinator.async_request_refresh = AsyncMock()
    for action, command in (("open", b"\x10\x02"), ("close", b"\x10\x05"), ("stop", b"\x01")):
        await coordinator.async_gate_command(action)
    assert [call.args[0] for call in coordinator._async_request.await_args_list] == [
        b"\x03\x01",
        b"\x10\x02",
        b"\x03\x01",
        b"\x10\x05",
        b"\x03\x01",
        b"\x01",
    ]
    assert coordinator._async_request.await_count == 6
    assert coordinator.async_request_refresh.await_count == 3


@pytest.mark.parametrize("reply", [[], [b"\x10\xff"], [b"\x03\x00\x01\x10\x00"]])
async def test_gate_command_requires_ack_without_retry(runtime, reply):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator._async_request = AsyncMock(
        side_effect=[[response(STATE)], [response(item) for item in reply]]
    )
    coordinator.async_request_refresh = AsyncMock()
    with pytest.raises(Exception, match="not acknowledged"):
        await coordinator.async_gate_command("open")
    assert [call.args[0] for call in coordinator._async_request.await_args_list] == [
        b"\x03\x01",
        b"\x10\x02",
    ]
    coordinator.async_request_refresh.assert_awaited_once()


async def test_gate_timeout_does_not_repeat_or_claim_movement(runtime):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator.data = {"available": True, "gate_state": "closed"}
    coordinator._async_request = AsyncMock(side_effect=TimeoutError())
    coordinator.async_request_refresh = AsyncMock()
    with pytest.raises(Exception, match="not retried"):
        await coordinator.async_gate_command("open")
    assert coordinator._async_request.await_count == 1
    assert coordinator.data["gate_state"] == "closed"


async def test_unknown_profile_cannot_move_or_write(runtime):
    coordinator = make_coordinator(runtime, "generic")
    coordinator._async_request = AsyncMock()
    for operation in (
        coordinator.async_gate_command("open"),
        coordinator.async_set_direction("right"),
    ):
        with pytest.raises(Exception, match="[Uu]nsupported"):
            await operation
    coordinator._async_request.assert_not_awaited()


@pytest.mark.parametrize("option, value", [("left", 0), ("right", 1)])
async def test_direction_write_matches_original_app_serializer_and_readback(runtime, option, value):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator.async_request_refresh = AsyncMock()
    coordinator._async_request = AsyncMock(
        side_effect=[
            [response(bytes.fromhex("03 00 01 11 00"))],
            [response(bytes.fromhex("21 00 00 36"))],
            [response(bytes.fromhex("20 00 00 36 1b 01 00 01") + bytes([value]))],
        ]
    )
    await coordinator.async_set_direction(option)
    assert [call.args[0] for call in coordinator._async_request.await_args_list] == [
        b"\x03\x01",
        b"\x21\x00\x36" + bytes([value]),
        b"\x20\x00\x36",
    ]
    coordinator.async_request_refresh.assert_awaited_once()


@pytest.mark.parametrize(
    "state",
    [b"\x03\x00\x01\x20\x00", b"\x03\x00\x01\x21\x00", b"\x03\xff\x01", b"\x03\x00\x01\xff\x00"],
)
async def test_direction_change_rejects_movement_or_unknown_state(runtime, state):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator.async_request_refresh = AsyncMock()
    coordinator._async_request = AsyncMock(return_value=[response(state)])
    with pytest.raises(Exception, match="stationary"):
        await coordinator.async_set_direction("left")
    coordinator._async_request.assert_awaited_once_with(b"\x03\x01")


@pytest.mark.parametrize(
    "readback", [[], [bytes.fromhex("20 00 00 36 1b 01 00 01 00")], [b"\x20\xf0\x00\x36"]]
)
async def test_direction_must_be_verified_without_retry(runtime, readback):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator.async_request_refresh = AsyncMock()
    coordinator._async_request = AsyncMock(
        side_effect=[
            [response(STATE)],
            [response(bytes.fromhex("21 00 00 36"))],
            [response(item) for item in readback],
        ]
    )
    with pytest.raises(Exception, match="could not be verified"):
        await coordinator.async_set_direction("right")
    assert coordinator._async_request.await_count == 3


async def test_cover_and_select_entities(runtime):
    cover = importlib.import_module(f"{runtime.__package__}.cover")
    select = importlib.import_module(f"{runtime.__package__}.select")
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator.async_gate_command = AsyncMock()
    coordinator.async_set_direction = AsyncMock()
    entry = types.SimpleNamespace(
        entry_id="gate",
        data={"show_config_entities": True},
        runtime_data=coordinator,
    )
    entity = cover.CAMECRPGate(coordinator, entry)
    direction = select.CAMECRPDirection(coordinator, entry)
    for state, closed, opening, closing, position in [
        ("open", False, False, False, 100),
        ("closed", True, False, False, 0),
        ("opening", False, True, False, None),
        ("closing", False, False, True, None),
        ("partially_open", False, False, False, None),
        ("partially_opening", False, True, False, None),
        ("stopped", None, False, False, None),
        (None, None, False, False, None),
    ]:
        coordinator.data = {
            "available": True,
            "gate_state": state,
            "gate_state_fresh": True,
            "direction": "right",
        }
        assert entity.is_closed is closed
        assert entity.is_opening is opening
        assert entity.is_closing is closing
        assert entity.current_cover_position == position
        assert direction.current_option == "right"
    await entity.async_open_cover()
    await entity.async_close_cover()
    await entity.async_stop_cover()
    assert [call.args[0] for call in coordinator.async_gate_command.await_args_list] == [
        "open",
        "close",
        "stop",
    ]
    await direction.async_select_option("left")
    coordinator.async_set_direction.assert_awaited_once_with("left")
    coordinator.data = {"available": False, "gate_state": "closed", "direction": "right"}
    assert entity.available is False
    assert direction.available is False
    coordinator.data = {"available": True, "direction": None}
    assert direction.available is False
    for platform in (cover, select):
        add = Mock()
        coordinator.profile = runtime.PROFILES["zbx7n"]
        await platform.async_setup_entry(object(), entry, add)
        add.assert_called_once()
        coordinator.profile = runtime.PROFILES["generic"]
        add.reset_mock()
        await platform.async_setup_entry(object(), entry, add)
        add.assert_not_called()
        coordinator.profile = runtime.PROFILES["zbx7n"]


async def test_poll_and_gate_commands_do_not_interleave(runtime):
    async def scenario():
        coordinator = make_coordinator(runtime, "zbx7n")
        entered = asyncio.Event()
        release = asyncio.Event()
        timeline = []

        async def poll():
            timeline.append("poll start")
            entered.set()
            await release.wait()
            timeline.append("poll end")
            return {}

        async def request(command):
            timeline.append(command.hex(" "))
            return [response(STATE if command == b"\x03\x01" else b"\x10\x00")]

        coordinator._async_poll = poll
        coordinator._async_request = request
        coordinator.async_request_refresh = AsyncMock()
        polling = asyncio.create_task(coordinator._async_update_data())
        await entered.wait()
        moving = asyncio.create_task(coordinator.async_gate_command("open"))
        await asyncio.sleep(0)
        assert timeline == ["poll start"]
        release.set()
        await asyncio.gather(polling, moving)
        assert timeline == ["poll start", "poll end", "03 01", "10 02"]

    await scenario()


async def test_receive_skips_echo_late_and_corrupt_frames_then_returns_promptly(runtime):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator.counter = 255
    stale = protocol.encode_request(
        ERROR, flags=0x60, source_type=1, source_address=1, target_type=19, address=5, counter=254
    )
    valid = protocol.encode_request(
        ERROR, flags=0x60, source_type=1, source_address=1, target_type=19, address=5, counter=255
    )
    damaged = bytearray(valid)
    damaged[-2] ^= 1
    echo = protocol.encode_request(b"\x03\x03", address=1, counter=255)
    coordinator.transport.async_read = AsyncMock(
        side_effect=[
            echo + stale + bytes(damaged) + valid[:4],
            valid[4:],
        ]
    )
    frames = await coordinator._async_request(b"\x03\x03")
    assert len(frames) == 1
    assert list(frames[0].commands) == [ERROR]
    assert coordinator.invalid_frames == 1
    assert coordinator.transport.async_read.await_count == 2
