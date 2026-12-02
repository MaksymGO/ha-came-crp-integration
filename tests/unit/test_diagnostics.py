"""Regression tests using physical ZBX7N diagnostic responses."""

from __future__ import annotations

import asyncio
import importlib
import importlib.util
import sys
import types
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

COMPONENT = Path(__file__).resolve().parents[2] / "custom_components/came_crp"


def load_helper(name):
    spec = importlib.util.spec_from_file_location(name, COMPONENT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


diagnostics = load_helper("diagnostics")
protocol = load_helper("protocol")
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
def runtime(monkeypatch):
    """Exercise coordinator logic offline with a minimal HA coordinator shell."""
    package_name = "came_crp_diagnostics_runtime"
    package = types.ModuleType(package_name)
    package.__path__ = [str(COMPONENT)]
    monkeypatch.setitem(sys.modules, package_name, package)

    class Coordinator:
        def __class_getitem__(cls, item):
            return cls

        async def async_request_refresh(self):
            pass

        def __init__(self, *args, **kwargs):
            self.data = None
            self.last_update_success = True

    core = types.ModuleType("homeassistant.core")
    exceptions = types.ModuleType("homeassistant.exceptions")
    exceptions.HomeAssistantError = type("HomeAssistantError", (Exception,), {})
    monkeypatch.setitem(sys.modules, exceptions.__name__, exceptions)
    core.HomeAssistant = object
    update = types.ModuleType("homeassistant.helpers.update_coordinator")
    update.DataUpdateCoordinator = Coordinator
    update.UpdateFailed = type("UpdateFailed", (Exception,), {})
    monkeypatch.setitem(sys.modules, "homeassistant.core", core)
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.update_coordinator", update)

    class CoordinatorEntity:
        def __class_getitem__(cls, item):
            return cls

        def __init__(self, coordinator):
            self.coordinator = coordinator

        @property
        def available(self):
            return self.coordinator.last_update_success

    update.CoordinatorEntity = CoordinatorEntity
    entries = types.ModuleType("homeassistant.config_entries")
    entries.ConfigEntry = object
    const = types.ModuleType("homeassistant.const")
    const.PERCENTAGE = "%"
    monkeypatch.setitem(sys.modules, const.__name__, const)
    registry = types.ModuleType("homeassistant.helpers.device_registry")
    registry.DeviceInfo = dict
    entity = types.ModuleType("homeassistant.helpers.entity")
    entity.EntityCategory = types.SimpleNamespace(DIAGNOSTIC="diagnostic", CONFIG="config")
    platform = types.ModuleType("homeassistant.helpers.entity_platform")
    platform.AddEntitiesCallback = object
    binary = types.ModuleType("homeassistant.components.binary_sensor")
    binary.BinarySensorEntity = type("BinarySensorEntity", (), {})
    binary.BinarySensorDeviceClass = types.SimpleNamespace(PROBLEM="problem")
    sensor = types.ModuleType("homeassistant.components.sensor")
    sensor.SensorDeviceClass = types.SimpleNamespace(ENUM="enum")
    sensor.SensorEntity = type("SensorEntity", (), {})
    sensor.SensorEntityDescription = lambda **kwargs: types.SimpleNamespace(
        **({"translation_key": None} | kwargs)
    )
    sensor.SensorStateClass = types.SimpleNamespace(
        MEASUREMENT="measurement", TOTAL_INCREASING="total_increasing"
    )
    for stub in (entries, registry, entity, platform, binary, sensor):
        monkeypatch.setitem(sys.modules, stub.__name__, stub)
    transport = types.ModuleType(f"{package_name}.transport")
    transport.CRPTransport = lambda *args: types.SimpleNamespace(
        async_connect=AsyncMock(), async_close=AsyncMock(), async_write=AsyncMock()
    )
    monkeypatch.setitem(sys.modules, transport.__name__, transport)
    module = importlib.import_module(f"{package_name}.coordinator")
    yield module
    for name in list(sys.modules):
        if name.startswith(f"{package_name}."):
            monkeypatch.delitem(sys.modules, name)


def make_coordinator(runtime, model="auto"):
    return runtime.CAMECRPCoordinator(
        object(), {"transport_url": "socket://test:6638", "baudrate": 38400, "model": model}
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
def test_information_read_for_auto_and_manual_models(runtime, model):
    coordinator = make_coordinator(runtime, model)
    coordinator._async_request = AsyncMock(return_value=[response(INFO)])
    asyncio.run(coordinator.async_connect())
    coordinator._async_request.assert_awaited_once_with(b"\x03\x10")
    assert coordinator.firmware_version == "1.3.4"
    assert coordinator.hardware_version == "1"
    assert coordinator.model_name == ("manual-model" if model == "manual-model" else "ZBX7N")


def test_poll_decodes_live_values_and_does_not_keep_stale_error(runtime):
    coordinator = make_coordinator(runtime)
    payloads = {0x10: INFO, 1: STATE, 3: ERROR, 0x12: MANEUVERS, 0x13: ERROR_HISTORY}

    async def request(command):
        if command == b"\x20\x00\x36":
            return [response(bytes.fromhex("20 00 00 36 1b 01 00 01 01"))]
        if command == b"\x20\x00\x24":
            return [response(bytes.fromhex("20 00 00 24 1b 01 0a 50 14"))]
        return [response(payloads[command[1]])]

    coordinator._async_request = AsyncMock(side_effect=request)
    data = asyncio.run(coordinator._async_update_data())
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
    data = asyncio.run(coordinator._async_update_data())
    assert data["available"] is True
    assert data["error_code"] is None
    assert data["opening_count"] is None
    assert data["error_history"] is None


def test_request_rejects_echo_other_address_and_late_response(runtime):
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
    assert asyncio.run(coordinator._async_request(b"\x03\x03")) == [matching]


def test_error_entity_current_error_unknown_and_disconnection(runtime):
    binary = importlib.import_module(f"{runtime.__package__}.binary_sensor")
    coordinator = make_coordinator(runtime)
    entry = types.SimpleNamespace(entry_id="gate", data={"name": "Front gate"})
    sensor = binary.CAMECRPErrorSensor(coordinator, entry)
    assert sensor._attr_device_class == "problem"
    assert sensor._attr_entity_category == "diagnostic"
    for code, expected in ((0, False), (8, True), (14, True), (None, None)):
        coordinator.data = {"available": True, "error_code": code}
        assert sensor.is_on is expected
        assert sensor.available is (code is not None)
        assert sensor.extra_state_attributes == {"error_code": code}
    coordinator.data = {"available": False, "error_code": 0}
    assert sensor.available is False
    coordinator.data = {"available": True, "error_code": 0}
    coordinator.last_update_success = False
    assert sensor.available is False


def test_device_metadata_uses_discovered_model_and_version(runtime):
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


def test_history_entity_and_metadata_sensor_removal(runtime):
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


def test_reload_retires_only_metadata_entities_for_this_entry(runtime, monkeypatch):
    helpers = types.ModuleType("homeassistant.helpers")
    registry = types.SimpleNamespace(
        entities={
            "sensor.gate_model": types.SimpleNamespace(config_entry_id="gate"),
            "sensor.gate_firmware": types.SimpleNamespace(config_entry_id="gate"),
            "sensor.gate_valid_frames": types.SimpleNamespace(config_entry_id="gate"),
        },
        async_get_entity_id=Mock(
            side_effect=["sensor.gate_model", "sensor.gate_firmware", "sensor.gate_valid_frames"]
        ),
        async_remove=Mock(),
    )
    helpers.entity_registry = types.SimpleNamespace(async_get=lambda hass: registry)
    helpers.config_validation = types.SimpleNamespace(config_entry_only_config_schema=lambda _: {})
    const = types.ModuleType("homeassistant.const")
    const.Platform = types.SimpleNamespace(
        SENSOR="sensor",
        BINARY_SENSOR="binary_sensor",
        COVER="cover",
        BUTTON="button",
        SELECT="select",
        NUMBER="number",
    )
    monkeypatch.setitem(sys.modules, "homeassistant.helpers", helpers)
    monkeypatch.setitem(sys.modules, "homeassistant.const", const)
    entrypoint = types.ModuleType(f"{runtime.__package__}.entrypoint")
    entrypoint.__package__ = runtime.__package__
    exec(
        compile((COMPONENT / "__init__.py").read_text(), "__init__.py", "exec"), entrypoint.__dict__
    )
    entry = types.SimpleNamespace(entry_id="gate")
    entrypoint._remove_metadata_sensors(object(), entry)
    assert registry.async_remove.call_args_list == [
        (("sensor.gate_model",),),
        (("sensor.gate_firmware",),),
    ]
    registry.entities["sensor.gate_model"].config_entry_id = "other"
    registry.async_get_entity_id = Mock(side_effect=["sensor.gate_model", None])
    registry.async_remove.reset_mock()
    entrypoint._remove_metadata_sensors(object(), entry)
    registry.async_remove.assert_not_called()

    registry.async_get_entity_id = Mock(return_value="sensor.gate_valid_frames")
    entrypoint._remove_valid_frame_sensor(object(), entry)
    registry.async_remove.assert_called_once_with("sensor.gate_valid_frames")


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
def test_gate_state_from_controller(runtime, code, expected):
    gate = importlib.import_module(f"{runtime.__package__}.gate")
    assert gate.decode_gate_state(bytes([3, 0, 1, code, 0])) == expected
    assert gate.decode_gate_state(bytes([3, 255, 1, code, 0])) is None
    assert gate.decode_gate_state(None) is None
    assert gate.decode_gate_state(b"\x03\x00\x01\x10") is None


def test_gate_controls_use_exact_verified_commands_and_refresh(runtime):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator._async_request = AsyncMock(return_value=[response(b"\x10\x00")])
    coordinator.async_request_refresh = AsyncMock()
    for action, command in (("open", b"\x10\x02"), ("close", b"\x10\x05"), ("stop", b"\x01")):
        coordinator._async_request.return_value = [response(command[:1] + b"\x00")]
        asyncio.run(coordinator.async_gate_command(action))
        coordinator._async_request.assert_awaited_with(command)
    assert coordinator._async_request.await_count == 3
    assert coordinator.async_request_refresh.await_count == 3


@pytest.mark.parametrize("reply", [[], [b"\x10\xff"], [b"\x03\x00\x01\x10\x00"]])
def test_gate_command_requires_ack_without_retry(runtime, reply):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator._async_request = AsyncMock(return_value=[response(item) for item in reply])
    coordinator.async_request_refresh = AsyncMock()
    with pytest.raises(Exception, match="not acknowledged"):
        asyncio.run(coordinator.async_gate_command("open"))
    coordinator._async_request.assert_awaited_once_with(b"\x10\x02")
    coordinator.async_request_refresh.assert_awaited_once()


def test_gate_timeout_does_not_repeat_or_claim_movement(runtime):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator.data = {"available": True, "gate_state": "closed"}
    coordinator._async_request = AsyncMock(side_effect=TimeoutError())
    coordinator.async_request_refresh = AsyncMock()
    with pytest.raises(Exception, match="not retried"):
        asyncio.run(coordinator.async_gate_command("open"))
    assert coordinator._async_request.await_count == 1
    assert coordinator.data["gate_state"] == "closed"


def test_unknown_profile_cannot_move_or_write(runtime):
    coordinator = make_coordinator(runtime, "generic")
    coordinator._async_request = AsyncMock()
    for operation in (
        coordinator.async_gate_command("open"),
        coordinator.async_set_direction("right"),
    ):
        with pytest.raises(Exception, match="[Uu]nsupported"):
            asyncio.run(operation)
    coordinator._async_request.assert_not_awaited()


@pytest.mark.parametrize("option, value", [("left", 0), ("right", 1)])
def test_direction_write_matches_original_app_serializer_and_readback(runtime, option, value):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator.async_request_refresh = AsyncMock()
    coordinator._async_request = AsyncMock(
        side_effect=[
            [response(bytes.fromhex("03 00 01 11 00"))],
            [response(bytes.fromhex("21 00 00 36"))],
            [response(bytes.fromhex("20 00 00 36 1b 01 00 01") + bytes([value]))],
        ]
    )
    asyncio.run(coordinator.async_set_direction(option))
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
def test_direction_change_rejects_movement_or_unknown_state(runtime, state):
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator.async_request_refresh = AsyncMock()
    coordinator._async_request = AsyncMock(return_value=[response(state)])
    with pytest.raises(Exception, match="stationary"):
        asyncio.run(coordinator.async_set_direction("left"))
    coordinator._async_request.assert_awaited_once_with(b"\x03\x01")


@pytest.mark.parametrize(
    "readback", [[], [bytes.fromhex("20 00 00 36 1b 01 00 01 00")], [b"\x20\xf0\x00\x36"]]
)
def test_direction_must_be_verified_without_retry(runtime, readback):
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
        asyncio.run(coordinator.async_set_direction("right"))
    assert coordinator._async_request.await_count == 3


def test_cover_and_select_entities(runtime, monkeypatch):
    from enum import IntFlag

    class Feature(IntFlag):
        OPEN = 1
        CLOSE = 2
        STOP = 4

    cover_stub = types.ModuleType("homeassistant.components.cover")
    cover_stub.CoverEntity = type("CoverEntity", (), {})
    cover_stub.CoverDeviceClass = types.SimpleNamespace(GATE="gate")
    cover_stub.CoverEntityFeature = Feature
    select_stub = types.ModuleType("homeassistant.components.select")
    select_stub.SelectEntity = type("SelectEntity", (), {})
    monkeypatch.setitem(sys.modules, cover_stub.__name__, cover_stub)
    monkeypatch.setitem(sys.modules, select_stub.__name__, select_stub)
    cover = importlib.import_module(f"{runtime.__package__}.cover")
    select = importlib.import_module(f"{runtime.__package__}.select")
    coordinator = make_coordinator(runtime, "zbx7n")
    coordinator.async_gate_command = AsyncMock()
    coordinator.async_set_direction = AsyncMock()
    entry = types.SimpleNamespace(entry_id="gate", data={}, runtime_data=coordinator)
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
        coordinator.data = {"available": True, "gate_state": state, "direction": "right"}
        assert entity.is_closed is closed
        assert entity.is_opening is opening
        assert entity.is_closing is closing
        assert entity.current_cover_position == position
        assert direction.current_option == "right"
    asyncio.run(entity.async_open_cover())
    asyncio.run(entity.async_close_cover())
    asyncio.run(entity.async_stop_cover())
    assert [call.args[0] for call in coordinator.async_gate_command.await_args_list] == [
        "open",
        "close",
        "stop",
    ]
    asyncio.run(direction.async_select_option("left"))
    coordinator.async_set_direction.assert_awaited_once_with("left")
    coordinator.data = {"available": False, "gate_state": "closed", "direction": "right"}
    assert entity.available is False
    assert direction.available is False
    coordinator.data = {"available": True, "direction": None}
    assert direction.available is False
    for platform in (cover, select):
        add = Mock()
        asyncio.run(platform.async_setup_entry(object(), entry, add))
        add.assert_called_once()
        coordinator.profile = runtime.PROFILES["generic"]
        add.reset_mock()
        asyncio.run(platform.async_setup_entry(object(), entry, add))
        add.assert_not_called()
        coordinator.profile = runtime.PROFILES["zbx7n"]


def test_poll_and_gate_commands_do_not_interleave(runtime):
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
            return [response(b"\x10\x00")]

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
        assert timeline == ["poll start", "poll end", "10 02"]

    asyncio.run(scenario())


def test_receive_skips_echo_late_and_corrupt_frames_then_returns_promptly(runtime):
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
    frames = asyncio.run(coordinator._async_request(b"\x03\x03"))
    assert len(frames) == 1
    assert list(frames[0].commands) == [ERROR]
    assert coordinator.invalid_frames == 1
    assert coordinator.transport.async_read.await_count == 2
