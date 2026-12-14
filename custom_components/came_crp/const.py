"""Constants for CAME CRP."""

DOMAIN = "came_crp"

CONF_DEVICE_ADDRESS = "device_address"
CONF_BAUDRATE = "baudrate"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_DEBUG_SENSORS = "debug_sensors"
CONF_SHOW_CONFIG_ENTITIES = "show_config_entities"
CONF_ALLOW_COMMANDS_WITHOUT_STATE = "allow_commands_without_state"
DEFAULT_SCAN_INTERVAL = 5

DEFAULT_BAUDRATE = 38400
DEFAULT_ADDRESS = 1
DEFAULT_SOURCE_TYPE = 0x13
DEFAULT_SOURCE_ADDRESS = 0x05

ATTR_LAST_TX = "last_transmitted_frame"
ATTR_LAST_RX = "last_received_frame"
ATTR_INVALID_FRAMES = "invalid_frames"
ATTR_LAST_COMMANDS = "last_commands"
