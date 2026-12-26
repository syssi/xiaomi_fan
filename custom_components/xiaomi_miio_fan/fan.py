"""Support for Xiaomi Mi Smart Pedestal Fan.

For more details about this platform, please refer to the documentation
https://home-assistant.io/components/fan.xiaomi_miio/
"""

from enum import Enum
from functools import partial, wraps
import logging
import math
from typing import Any

from homeassistant.components.fan import PLATFORM_SCHEMA, FanEntity, FanEntityFeature
from homeassistant.config_entries import SOURCE_IMPORT
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_MODE,
    CONF_HOST,
    CONF_NAME,
    CONF_TOKEN,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
import homeassistant.helpers.config_validation as cv
from homeassistant.util.percentage import (
    ordered_list_item_to_percentage,
    percentage_to_ordered_list_item,
    percentage_to_ranged_value,
    ranged_value_to_percentage,
)
from miio import DeviceException, Fan, Fan1C, FanLeshow, FanMiot, FanP5
from miio.fan_common import FanException
from miio.fan_common import LedBrightness as FanLedBrightness
from miio.fan_common import MoveDirection as FanMoveDirection
from miio.fan_common import OperationMode as FanOperationMode
from miio.integrations.fan.leshow.fan_leshow import (
    OperationMode as FanLeshowOperationMode,
)
from miio.miot_device import DeviceStatus, MiotDevice
import voluptuous as vol

from .const import (
    CONF_MODEL,
    CONF_PRESET_MODES_OVERRIDE,
    CONF_RETRIES,
    CONF_SCAN_INTERVAL,
    DEFAULT_NAME,
    DEFAULT_RETRIES,
    DOMAIN,
    MODEL_FAN_1C,
    MODEL_FAN_2LITE,
    MODEL_FAN_LESHOW_SS4,
    MODEL_FAN_LESHOW_SS310,
    MODEL_FAN_P5,
    MODEL_FAN_P8,
    MODEL_FAN_P9,
    MODEL_FAN_P10,
    MODEL_FAN_P11,
    MODEL_FAN_P15,
    MODEL_FAN_P18,
    MODEL_FAN_P28,
    MODEL_FAN_P30,
    MODEL_FAN_P33,
    MODEL_FAN_P39,
    MODEL_FAN_P43,
    MODEL_FAN_P44,
    MODEL_FAN_P45,
    MODEL_FAN_P51,
    MODEL_FAN_P70,
    MODEL_FAN_P76,
    MODEL_FAN_P85,
    MODEL_FAN_SA1,
    MODEL_FAN_V2,
    MODEL_FAN_V3,
    MODEL_FAN_XIAOMI_P30,
    MODEL_FAN_ZA1,
    MODEL_FAN_ZA3,
    MODEL_FAN_ZA4,
    MODEL_FAN_ZA5,
    SUPPORTED_MODELS,
)

_LOGGER = logging.getLogger(__name__)

DATA_KEY = "fan.xiaomi_miio_fan"

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Required(CONF_TOKEN): vol.All(cv.string, vol.Length(min=32, max=32)),
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
        vol.Optional(CONF_MODEL): vol.In(SUPPORTED_MODELS),
        vol.Optional(CONF_RETRIES, default=DEFAULT_RETRIES): cv.positive_int,
        vol.Optional(CONF_PRESET_MODES_OVERRIDE, default=None): vol.Any(
            None, [cv.string]
        ),
    }
)

SPEED_OFF = "off"

ATTR_MODEL = "model"
ATTR_BRIGHTNESS = "brightness"
ATTR_DIRECTION = "direction"

ATTR_TEMPERATURE = "temperature"
ATTR_HUMIDITY = "humidity"
ATTR_LED = "led"
ATTR_LED_BRIGHTNESS = "led_brightness"
ATTR_RAW_LED_BRIGHTNESS = "raw_led_brightness"
ATTR_BUZZER = "buzzer"
ATTR_CHILD_LOCK = "child_lock"
ATTR_NATURAL_SPEED = "natural_speed"
ATTR_OSCILLATE = "oscillate"
ATTR_BATTERY = "battery"
ATTR_BATTERY_CHARGE = "battery_charge"
ATTR_BATTERY_STATE = "battery_state"
ATTR_AC_POWER = "ac_power"
ATTR_DELAY_OFF_COUNTDOWN = "delay_off_countdown"
ATTR_ANGLE = "angle"
ATTR_DIRECT_SPEED = "direct_speed"
ATTR_USE_TIME = "use_time"
ATTR_BUTTON_PRESSED = "button_pressed"
ATTR_RAW_SPEED = "raw_speed"
ATTR_IONIZER = "anion"
ATTR_AIR_COOLER = "air_cooler"
ATTR_WATER_TANK_EMPTY = "water_tank_empty"
ATTR_VERTICAL_OSCILLATE = "vertical_oscillate"
ATTR_VERTICAL_ANGLE = "vertical_angle"

# Fan Leshow SS4
ATTR_ERROR_DETECTED = "error_detected"

AVAILABLE_ATTRIBUTES_FAN = {
    ATTR_ANGLE: "angle",
    ATTR_RAW_SPEED: "speed",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_off_countdown",
    ATTR_AC_POWER: "ac_power",
    ATTR_OSCILLATE: "oscillate",
    ATTR_DIRECT_SPEED: "direct_speed",
    ATTR_NATURAL_SPEED: "natural_speed",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_BUZZER: "buzzer",
    ATTR_LED_BRIGHTNESS: "led_brightness",
    ATTR_USE_TIME: "use_time",
    # Additional properties of version 2 and 3
    ATTR_TEMPERATURE: "temperature",
    ATTR_HUMIDITY: "humidity",
    ATTR_BATTERY: "battery",
    ATTR_BATTERY_CHARGE: "battery_charge",
    ATTR_BUTTON_PRESSED: "button_pressed",
    # Additional properties of version 2
    ATTR_LED: "led",
    ATTR_BATTERY_STATE: "battery_state",
}

AVAILABLE_ATTRIBUTES_FAN_P5 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "oscillate",
    ATTR_ANGLE: "angle",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_off_countdown",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "speed",
}


AVAILABLE_ATTRIBUTES_FAN_P33 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "oscillate",
    ATTR_ANGLE: "angle",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_off_countdown",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "speed",
}

AVAILABLE_ATTRIBUTES_FAN_P39 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "oscillate",
    ATTR_ANGLE: "angle",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_off_countdown",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "speed",
}

AVAILABLE_ATTRIBUTES_FAN_P45 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "horizontal_swing",
    ATTR_ANGLE: "horizontal_swing_angle",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_time",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "fan_speed",
}

AVAILABLE_ATTRIBUTES_FAN_XIAOMI_P30 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "horizontal_swing",
    ATTR_ANGLE: "horizontal_swing_angle",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_time",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "fan_speed",
}

AVAILABLE_ATTRIBUTES_FAN_P76 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "horizontal_swing",
    ATTR_ANGLE: "horizontal_swing_angle",
    ATTR_VERTICAL_OSCILLATE: "vertical_swing",
    ATTR_VERTICAL_ANGLE: "vertical_swing_angle",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_time",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "fan_speed",
}

AVAILABLE_ATTRIBUTES_FAN_P70 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "horizontal_swing",
    ATTR_ANGLE: "horizontal_swing_angle",
    ATTR_VERTICAL_OSCILLATE: "vertical_swing",
    ATTR_VERTICAL_ANGLE: "vertical_swing_angle",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_time",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "fan_speed",
}

AVAILABLE_ATTRIBUTES_FAN_2LITE = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "horizontal_swing",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_time",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
}

AVAILABLE_ATTRIBUTES_FAN_P85 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "horizontal_swing",
    ATTR_ANGLE: "horizontal_swing_angle",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_time",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "fan_speed",
}

AVAILABLE_ATTRIBUTES_FAN_P43 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "horizontal_swing",
    ATTR_ANGLE: "horizontal_swing_angle",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_time",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "fan_speed",
}

AVAILABLE_ATTRIBUTES_FAN_P44 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "horizontal_swing",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_time",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "fan_level",
    ATTR_AIR_COOLER: "air_cooler",
    ATTR_ERROR_DETECTED: "error_detected",
    ATTR_WATER_TANK_EMPTY: "water_tank_empty",
}

AVAILABLE_ATTRIBUTES_FAN_P51 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "horizontal_swing",
    ATTR_ANGLE: "horizontal_swing_angle",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_time",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "fan_speed",
}

AVAILABLE_ATTRIBUTES_FAN_P28 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "horizontal_swing",
    ATTR_ANGLE: "horizontal_swing_angle",
    ATTR_VERTICAL_OSCILLATE: "vertical_swing",
    ATTR_VERTICAL_ANGLE: "vertical_swing_angle",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_time",
    ATTR_LED: "led",
    ATTR_BUZZER: "buzzer",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_RAW_SPEED: "speed",
    ATTR_TEMPERATURE: "temperature",
    ATTR_HUMIDITY: "humidity",
}

AVAILABLE_ATTRIBUTES_FAN_LESHOW_SS4 = {
    ATTR_MODE: "mode",
    ATTR_RAW_SPEED: "speed",
    ATTR_BUZZER: "buzzer",
    ATTR_OSCILLATE: "oscillate",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_off_countdown",
    ATTR_ERROR_DETECTED: "error_detected",
}

AVAILABLE_ATTRIBUTES_FAN_LESHOW_SS310 = {
    ATTR_MODE: "mode",
    ATTR_OSCILLATE: "horizontal_swing",
    ATTR_VERTICAL_OSCILLATE: "vertical_swing",
    ATTR_RAW_SPEED: "fan_level",
}

AVAILABLE_ATTRIBUTES_FAN_1C = {
    ATTR_MODE: "mode",
    ATTR_RAW_SPEED: "speed",
    ATTR_BUZZER: "buzzer",
    ATTR_OSCILLATE: "oscillate",
    ATTR_DELAY_OFF_COUNTDOWN: "delay_off_countdown",
    ATTR_LED: "led",
    ATTR_CHILD_LOCK: "child_lock",
}

AVAILABLE_ATTRIBUTES_FAN_ZA5 = {
    ATTR_ANGLE: "swing_mode_angle",
    ATTR_DIRECT_SPEED: "fan_speed",
    ATTR_NATURAL_SPEED: "fan_speed",
    ATTR_DELAY_OFF_COUNTDOWN: "power_off_time",
    ATTR_AC_POWER: "powersupply_attached",
    ATTR_OSCILLATE: "swing_mode",
    ATTR_MODE: "mode",
    ATTR_CHILD_LOCK: "child_lock",
    ATTR_BUZZER: "buzzer",
    ATTR_RAW_LED_BRIGHTNESS: "light",
    ATTR_LED_BRIGHTNESS: "light_enum",
    ATTR_TEMPERATURE: "temperature",
    ATTR_HUMIDITY: "humidity",
    ATTR_BUTTON_PRESSED: "buttons_pressed",
    # Fixed attributes
    ATTR_LED: "led",
    ATTR_RAW_SPEED: "speed_rpm",
    ATTR_BATTERY: "battery_supported",
    ATTR_BATTERY_STATE: "battery_state",
    ATTR_IONIZER: "anion",
}

FAN_SPEED_LEVEL1 = "Level 1"
FAN_SPEED_LEVEL2 = "Level 2"
FAN_SPEED_LEVEL3 = "Level 3"
FAN_SPEED_LEVEL4 = "Level 4"
FAN_SPEED_LEVEL5 = "Level 5"

FAN_SPEED_NATURAL1 = "Natural 1"
FAN_SPEED_NATURAL2 = "Natural 2"
FAN_SPEED_NATURAL3 = "Natural 3"
FAN_SPEED_NATURAL4 = "Natural 4"

FAN_PRESET_MODES = {
    SPEED_OFF: range(0, 1),
    FAN_SPEED_LEVEL1: range(1, 26),
    FAN_SPEED_LEVEL2: range(26, 51),
    FAN_SPEED_LEVEL3: range(51, 76),
    FAN_SPEED_LEVEL4: range(76, 101),
}

FAN_PRESET_MODE_VALUES = {
    SPEED_OFF: 0,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 35,
    FAN_SPEED_LEVEL3: 74,
    FAN_SPEED_LEVEL4: 100,
}

FAN_PRESET_MODE_VALUES_P5 = {
    SPEED_OFF: 0,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 35,
    FAN_SPEED_LEVEL3: 70,
    FAN_SPEED_LEVEL4: 100,
}

FAN_PRESET_MODES_1C = {
    SPEED_OFF: 0,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 2,
    FAN_SPEED_LEVEL3: 3,
}

FAN_PRESET_MODES_ZA5 = {
    SPEED_OFF: 0,
    FAN_SPEED_LEVEL1: 25,
    FAN_SPEED_LEVEL2: 50,
    FAN_SPEED_LEVEL3: 75,
    FAN_SPEED_LEVEL4: 100,
}

FAN_PRESET_MODES_P33 = {
    SPEED_OFF: 0,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 35,
    FAN_SPEED_LEVEL3: 70,
    FAN_SPEED_LEVEL4: 100,
}

FAN_PRESET_MODES_P39 = {
    SPEED_OFF: 0,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 35,
    FAN_SPEED_LEVEL3: 70,
    FAN_SPEED_LEVEL4: 100,
}

FAN_SPEEDS_1C = list(FAN_PRESET_MODES_1C)
FAN_SPEEDS_1C.remove(SPEED_OFF)

FAN_PRESET_MODES_P76 = {
    SPEED_OFF: -1,
    FAN_SPEED_LEVEL1: 0,
    FAN_SPEED_LEVEL2: 1,
    FAN_SPEED_LEVEL3: 2,
    FAN_SPEED_LEVEL4: 3,
    FAN_SPEED_NATURAL1: 0,
    FAN_SPEED_NATURAL2: 1,
    FAN_SPEED_NATURAL3: 2,
    FAN_SPEED_NATURAL4: 3,
}

FAN_PRESET_MODES_XIAOMI_P30 = {
    SPEED_OFF: -1,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 2,
    FAN_SPEED_LEVEL3: 3,
    FAN_SPEED_LEVEL4: 4,
    FAN_SPEED_NATURAL1: 1,
    FAN_SPEED_NATURAL2: 2,
    FAN_SPEED_NATURAL3: 3,
    FAN_SPEED_NATURAL4: 4,
}

FAN_PRESET_MODES_P70 = {
    SPEED_OFF: -1,
    FAN_SPEED_LEVEL1: 0,
    FAN_SPEED_LEVEL2: 1,
    FAN_SPEED_LEVEL3: 2,
    FAN_SPEED_LEVEL4: 3,
}

FAN_PRESET_MODES_P85 = {
    SPEED_OFF: -1,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 2,
    FAN_SPEED_LEVEL3: 3,
    FAN_SPEED_LEVEL4: 4,
    FAN_SPEED_NATURAL1: 1,
    FAN_SPEED_NATURAL2: 2,
    FAN_SPEED_NATURAL3: 3,
    FAN_SPEED_NATURAL4: 4,
}

FAN_PRESET_MODES_P43 = {
    SPEED_OFF: -1,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 2,
    FAN_SPEED_LEVEL3: 3,
    FAN_SPEED_LEVEL4: 4,
    FAN_SPEED_NATURAL1: 1,
    FAN_SPEED_NATURAL2: 2,
    FAN_SPEED_NATURAL3: 3,
    FAN_SPEED_NATURAL4: 4,
}

FAN_PRESET_MODE_SLEEP = "Sleep"

# Smart Tower Fan 2 (xiaomi.fan.p45) — fan-level enum: Level1..Level4 (1..4).
# Sleep is a standalone mode (no level selector) and is treated as a single
# preset that maps to mode=Sleep.
FAN_PRESET_MODES_P45 = {
    SPEED_OFF: -1,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 2,
    FAN_SPEED_LEVEL3: 3,
    FAN_SPEED_LEVEL4: 4,
    FAN_SPEED_NATURAL1: 1,
    FAN_SPEED_NATURAL2: 2,
    FAN_SPEED_NATURAL3: 3,
    FAN_SPEED_NATURAL4: 4,
    FAN_PRESET_MODE_SLEEP: 1,
}

FAN_PRESET_MODES_2LITE = [FAN_PRESET_MODE_SLEEP]

FAN_2LITE_SPEED_COUNT = 3

FAN_PRESET_MODE_COLD_AIR = "ColdAir"

FAN_PRESET_MODES_P44 = {
    SPEED_OFF: -1,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 2,
    FAN_SPEED_LEVEL3: 3,
    FAN_SPEED_LEVEL4: 4,
    FAN_SPEED_NATURAL1: 1,
    FAN_SPEED_NATURAL2: 2,
    FAN_SPEED_NATURAL3: 3,
    FAN_SPEED_NATURAL4: 4,
    FAN_PRESET_MODE_SLEEP: 1,
    FAN_PRESET_MODE_COLD_AIR: 1,
}

FAN_P44_SPEED_COUNT = 4

FAN_PRESET_MODES_P51 = {
    SPEED_OFF: -1,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 2,
    FAN_SPEED_LEVEL3: 3,
    FAN_SPEED_LEVEL4: 4,
    FAN_SPEED_NATURAL1: 1,
    FAN_SPEED_NATURAL2: 2,
    FAN_SPEED_NATURAL3: 3,
    FAN_SPEED_NATURAL4: 4,
}

# Raw fan_level values of the leshow.fan.ss310 MIoT spec
FAN_LEVELS_SS310 = {
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 25,
    FAN_SPEED_LEVEL3: 50,
    FAN_SPEED_LEVEL4: 75,
    FAN_SPEED_LEVEL5: 100,
}

FAN_SPEEDS_SS310 = list(FAN_LEVELS_SS310)

FAN_PRESET_MODES_P28 = {
    SPEED_OFF: -1,
    FAN_SPEED_LEVEL1: 1,
    FAN_SPEED_LEVEL2: 2,
    FAN_SPEED_LEVEL3: 3,
    FAN_SPEED_LEVEL4: 4,
    FAN_SPEED_NATURAL1: 1,
    FAN_SPEED_NATURAL2: 2,
    FAN_SPEED_NATURAL3: 3,
    FAN_SPEED_NATURAL4: 4,
    FAN_PRESET_MODE_SLEEP: 1,
}

SUCCESS = ["ok"]

FEATURE_SET_BUZZER = 1
FEATURE_SET_LED = 2
FEATURE_SET_CHILD_LOCK = 4
FEATURE_SET_LED_BRIGHTNESS = 8
FEATURE_SET_OSCILLATION_ANGLE = 16
FEATURE_SET_NATURAL_MODE = 32
FEATURE_SET_ANION = 64
FEATURE_SET_VERTICAL_OSCILLATION = 128
FEATURE_TURN = 256
FEATURE_SET_VERTICAL_OSCILLATION_ANGLE = 512
FEATURE_SET_AIR_COOLER = 1024

FEATURE_FLAGS_FAN = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED_BRIGHTNESS
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
)

FEATURE_FLAGS_FAN_P5 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_NATURAL_MODE
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_LED
)

FEATURE_FLAGS_FAN_LESHOW_SS4 = FEATURE_SET_BUZZER
FEATURE_FLAGS_FAN_LESHOW_SS310 = FEATURE_SET_VERTICAL_OSCILLATION
FEATURE_FLAGS_FAN_1C = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
)

FEATURE_FLAGS_FAN_ZA5 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED_BRIGHTNESS
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
    | FEATURE_SET_ANION
)

FEATURE_FLAGS_FAN_P33 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
)

FEATURE_FLAGS_FAN_P39 = (
    FEATURE_SET_CHILD_LOCK | FEATURE_SET_OSCILLATION_ANGLE | FEATURE_SET_NATURAL_MODE
)

# Xiaomi Smart Tower Fan 2 (xiaomi.fan.p45). Canonical spec exposes
# 30/60/90/120/150 swing angles and three modes (Straight / Natural / Sleep).
FEATURE_FLAGS_FAN_P45 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
    | FEATURE_TURN
)

FEATURE_FLAGS_FAN_XIAOMI_P30 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
    | FEATURE_TURN
)

FEATURE_FLAGS_FAN_P76 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
    | FEATURE_SET_VERTICAL_OSCILLATION
    | FEATURE_TURN
    | FEATURE_SET_VERTICAL_OSCILLATION_ANGLE
)

FEATURE_FLAGS_FAN_P70 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
    | FEATURE_SET_VERTICAL_OSCILLATION
    | FEATURE_TURN
    | FEATURE_SET_VERTICAL_OSCILLATION_ANGLE
)

FEATURE_FLAGS_FAN_2LITE = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_NATURAL_MODE
)

FEATURE_FLAGS_FAN_P85 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
    | FEATURE_TURN
)

FEATURE_FLAGS_FAN_P43 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
    | FEATURE_TURN
)

FEATURE_FLAGS_FAN_P44 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_NATURAL_MODE
    | FEATURE_SET_AIR_COOLER
)

FEATURE_FLAGS_FAN_P51 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
    | FEATURE_TURN
)

# fan_turn is deliberately omitted: start-left/right/up/down (dm-service,
# siid 8) are write-only bool properties with unverified movement semantics.
FEATURE_FLAGS_FAN_P28 = (
    FEATURE_SET_BUZZER
    | FEATURE_SET_CHILD_LOCK
    | FEATURE_SET_LED
    | FEATURE_SET_OSCILLATION_ANGLE
    | FEATURE_SET_NATURAL_MODE
    | FEATURE_SET_VERTICAL_OSCILLATION
    | FEATURE_SET_VERTICAL_OSCILLATION_ANGLE
)

SERVICE_SET_BUZZER_ON = "fan_set_buzzer_on"
SERVICE_SET_BUZZER_OFF = "fan_set_buzzer_off"
SERVICE_SET_CHILD_LOCK_ON = "fan_set_child_lock_on"
SERVICE_SET_CHILD_LOCK_OFF = "fan_set_child_lock_off"
SERVICE_SET_LED_BRIGHTNESS = "fan_set_led_brightness"
SERVICE_SET_RAW_LED_BRIGHTNESS = "fan_set_raw_led_brightness"
SERVICE_SET_OSCILLATION_ANGLE = "fan_set_oscillation_angle"
SERVICE_SET_DELAY_OFF = "fan_set_delay_off"
SERVICE_SET_NATURAL_MODE_ON = "fan_set_natural_mode_on"
SERVICE_SET_NATURAL_MODE_OFF = "fan_set_natural_mode_off"
SERVICE_SET_ANION_ON = "fan_set_anion_on"
SERVICE_SET_ANION_OFF = "fan_set_anion_off"
SERVICE_SET_AIR_COOLER_ON = "fan_set_air_cooler_on"
SERVICE_SET_AIR_COOLER_OFF = "fan_set_air_cooler_off"
SERVICE_SET_VERTICAL_OSCILLATION_ON = "fan_set_vertical_oscillation_on"
SERVICE_SET_VERTICAL_OSCILLATION_OFF = "fan_set_vertical_oscillation_off"
SERVICE_TURN = "fan_turn"
SERVICE_SET_VERTICAL_OSCILLATION_ANGLE = "fan_set_vertical_oscillation_angle"

AIRPURIFIER_SERVICE_SCHEMA = vol.Schema({vol.Optional(ATTR_ENTITY_ID): cv.entity_ids})

SERVICE_SCHEMA_LED_BRIGHTNESS = AIRPURIFIER_SERVICE_SCHEMA.extend(
    {vol.Required(ATTR_BRIGHTNESS): vol.All(vol.Coerce(int), vol.Range(min=0, max=2))}
)

SERVICE_SCHEMA_RAW_LED_BRIGHTNESS = AIRPURIFIER_SERVICE_SCHEMA.extend(
    {vol.Required(ATTR_BRIGHTNESS): vol.All(vol.Coerce(int), vol.Range(min=0, max=100))}
)

SERVICE_SCHEMA_OSCILLATION_ANGLE = AIRPURIFIER_SERVICE_SCHEMA.extend(
    {vol.Required(ATTR_ANGLE): cv.positive_int}
)

SERVICE_SCHEMA_DELAY_OFF = AIRPURIFIER_SERVICE_SCHEMA.extend(
    {
        vol.Required(ATTR_DELAY_OFF_COUNTDOWN): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=600)
        )
    }
)

SERVICE_SCHEMA_TURN = AIRPURIFIER_SERVICE_SCHEMA.extend(
    {
        vol.Required(ATTR_DIRECTION): vol.All(
            vol.Coerce(str), vol.In(["left", "right", "up", "down"])
        )
    }
)

SERVICE_SCHEMA_VERTICAL_OSCILLATION_ANGLE = AIRPURIFIER_SERVICE_SCHEMA.extend(
    {vol.Required(ATTR_VERTICAL_ANGLE): cv.positive_int}
)

SERVICE_TO_METHOD = {
    SERVICE_SET_BUZZER_ON: {"method": "async_set_buzzer_on"},
    SERVICE_SET_BUZZER_OFF: {"method": "async_set_buzzer_off"},
    SERVICE_SET_CHILD_LOCK_ON: {"method": "async_set_child_lock_on"},
    SERVICE_SET_CHILD_LOCK_OFF: {"method": "async_set_child_lock_off"},
    SERVICE_SET_LED_BRIGHTNESS: {
        "method": "async_set_led_brightness",
        "schema": SERVICE_SCHEMA_LED_BRIGHTNESS,
    },
    SERVICE_SET_RAW_LED_BRIGHTNESS: {
        "method": "async_set_raw_led_brightness",
        "schema": SERVICE_SCHEMA_RAW_LED_BRIGHTNESS,
    },
    SERVICE_SET_OSCILLATION_ANGLE: {
        "method": "async_set_oscillation_angle",
        "schema": SERVICE_SCHEMA_OSCILLATION_ANGLE,
    },
    SERVICE_SET_DELAY_OFF: {
        "method": "async_set_delay_off",
        "schema": SERVICE_SCHEMA_DELAY_OFF,
    },
    SERVICE_SET_NATURAL_MODE_ON: {"method": "async_set_natural_mode_on"},
    SERVICE_SET_NATURAL_MODE_OFF: {"method": "async_set_natural_mode_off"},
    SERVICE_SET_ANION_ON: {"method": "async_set_anion_on"},
    SERVICE_SET_ANION_OFF: {"method": "async_set_anion_off"},
    SERVICE_SET_AIR_COOLER_ON: {"method": "async_set_air_cooler_on"},
    SERVICE_SET_AIR_COOLER_OFF: {"method": "async_set_air_cooler_off"},
    SERVICE_SET_VERTICAL_OSCILLATION_ON: {
        "method": "async_set_vertical_oscillation_on"
    },
    SERVICE_SET_VERTICAL_OSCILLATION_OFF: {
        "method": "async_set_vertical_oscillation_off"
    },
    SERVICE_TURN: {
        "method": "async_turn",
        "schema": SERVICE_SCHEMA_TURN,
    },
    SERVICE_SET_VERTICAL_OSCILLATION_ANGLE: {
        "method": "async_set_vertical_oscillation_angle",
        "schema": SERVICE_SCHEMA_VERTICAL_OSCILLATION_ANGLE,
    },
}


# backported from current master
def _filter_request_fields(req):
    """Return only the parts that belong to the request."""
    return {k: v for k, v in req.items() if k in ["did", "siid", "piid"]}


def create_fan_entity(
    name: str,
    host: str,
    token: str,
    model: str,
    unique_id: str | None,
    *,
    retries: int = DEFAULT_RETRIES,
    preset_modes_override: list[str] | None = None,
) -> "XiaomiGenericDevice | None":
    """Create the fan entity matching the device model.

    Returns None for unsupported models.
    """
    if model in [
        MODEL_FAN_V2,
        MODEL_FAN_V3,
        MODEL_FAN_SA1,
        MODEL_FAN_ZA1,
        MODEL_FAN_ZA3,
        MODEL_FAN_ZA4,
    ]:
        fan = Fan(host, token, model=model)
        device = XiaomiFan(name, fan, model, unique_id, retries, preset_modes_override)
    elif model == MODEL_FAN_P5:
        fan = FanP5(host, token, model=model)
        device = XiaomiFanP5(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_P9:
        fan = FanMiot(host, token, model=model)
        device = XiaomiFanMiot(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model in [MODEL_FAN_P10, MODEL_FAN_P18, MODEL_FAN_P30]:
        fan = FanMiot(host, token, model=MODEL_FAN_P10)
        device = XiaomiFanMiot(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_XIAOMI_P30:
        fan = FanXiaomiP30(host, token, model=model)
        device = XiaomiFanXiaomiP30(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model in [MODEL_FAN_P11, MODEL_FAN_P15]:
        fan = FanMiot(host, token, model=MODEL_FAN_P11)
        device = XiaomiFanMiot(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_LESHOW_SS4:
        fan = FanLeshow(host, token, model=model)
        device = XiaomiFanLeshow(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_LESHOW_SS310:
        fan = FanSS310(host, token, model=model)
        device = XiaomiFanLeshowSS310(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model in [MODEL_FAN_1C, MODEL_FAN_P8]:
        fan = Fan1C(host, token, model=model)
        device = XiaomiFan1C(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_ZA5:
        fan = FanZA5(host, token, model=model)
        device = XiaomiFanZA5(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_P33:
        fan = FanP33(host, token, model=model)
        device = XiaomiFanP33(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_P39:
        fan = FanP39(host, token, model=model)
        device = XiaomiFanP39(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_P45:
        fan = FanP45(host, token, model=model)
        device = XiaomiFanP45(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_P76:
        fan = FanP76(host, token, model=model)
        device = XiaomiFanP76(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_P70:
        fan = FanP70(host, token, model=model)
        device = XiaomiFanP70(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_P85:
        fan = FanP85(host, token, model=model)
        device = XiaomiFanP85(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_P43:
        fan = FanP43(host, token, model=model)
        device = XiaomiFanP43(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_P44:
        fan = FanP44(host, token, model=model)
        device = XiaomiFanP44(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_P51:
        fan = FanP51(host, token, model=model)
        device = XiaomiFanP51(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_P28:
        fan = FanP28(host, token, model=model)
        device = XiaomiFanP28(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    elif model == MODEL_FAN_2LITE:
        fan = Fan2Lite(host, token, model=model)
        device = XiaomiFan2Lite(
            name, fan, model, unique_id, retries, preset_modes_override
        )
    else:
        _LOGGER.error(
            "Unsupported device found! Please create an issue at "
            "https://github.com/syssi/xiaomi_fan/issues "
            "and provide the following data: %s",
            model,
        )
        return None

    return device


# pylint: disable=unused-argument
async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    """Import a fan configured in configuration.yaml into a config entry.

    The fan keeps working as before (same entity, services and attributes),
    but it is set up from the UI config entry from now on.
    """
    import_data = {
        key: value
        for key, value in config.items()
        if key
        in (
            CONF_HOST,
            CONF_TOKEN,
            CONF_NAME,
            CONF_MODEL,
            CONF_RETRIES,
            CONF_PRESET_MODES_OVERRIDE,
        )
    }
    if (scan_interval := config.get(CONF_SCAN_INTERVAL)) is not None:
        import_data[CONF_SCAN_INTERVAL] = int(scan_interval.total_seconds())

    hass.async_create_task(_async_import_yaml(hass, import_data), eager_start=True)


async def _async_import_yaml(hass: HomeAssistant, import_data: dict) -> None:
    """Run the import flow and inform the user about the result."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_IMPORT}, data=import_data
    )
    host = import_data[CONF_HOST]
    name = import_data.get(CONF_NAME, DEFAULT_NAME)
    if (
        result["type"] is FlowResultType.CREATE_ENTRY
        or result.get("reason") == "already_configured"
    ):
        ir.async_create_issue(
            hass,
            DOMAIN,
            f"deprecated_yaml_{host}",
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="deprecated_yaml",
            translation_placeholders={"name": name, "host": host},
        )
        return

    _LOGGER.error(
        "Importing the YAML configuration of %s (%s) failed: %s",
        name,
        host,
        result.get("reason"),
    )
    ir.async_create_issue(
        hass,
        DOMAIN,
        f"deprecated_yaml_import_failed_{host}",
        is_fixable=False,
        is_persistent=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key="deprecated_yaml_import_failed",
        translation_placeholders={
            "name": name,
            "host": host,
            "reason": str(result.get("reason")),
        },
    )


async def async_setup_entry(hass, entry, async_add_entities):
    """Add the fan entity of a config entry."""
    async_add_entities([entry.runtime_data.fan])


def _refresh_after_command(func):
    """Refresh the state after a command called by Home Assistant.

    The legacy platform polled and Home Assistant refreshed it right after a
    fan service call. With the config entry the integration polls on its own,
    so the refresh after a command is done here, with the same semantics.
    """
    if getattr(func, "_xiaomi_refresh_wrapped", False):
        return func

    @wraps(func)
    async def wrapper(self, *args, **kwargs):
        self._command_depth += 1
        try:
            return await func(self, *args, **kwargs)
        finally:
            self._command_depth -= 1
            if self._command_depth == 0 and self._runtime is not None:
                await self._runtime.async_refresh()

    wrapper._xiaomi_refresh_wrapped = True
    return wrapper


_COMMANDS_CALLED_BY_HA = (
    "async_turn_on",
    "async_turn_off",
    "async_set_percentage",
    "async_set_preset_mode",
    "async_set_direction",
    "async_oscillate",
)


class XiaomiGenericDevice(FanEntity):
    """Representation of a generic Xiaomi device."""

    _enable_turn_on_off_backwards_compatibility = False

    # Set when the entity belongs to a config entry (see attach_to_entry).
    _runtime = None
    _command_depth = 0
    _command_failed = False

    def __init_subclass__(cls, **kwargs):
        """Refresh the state after the fan commands of all device classes."""
        super().__init_subclass__(**kwargs)
        for method_name in _COMMANDS_CALLED_BY_HA:
            if method_name in cls.__dict__:
                setattr(
                    cls, method_name, _refresh_after_command(cls.__dict__[method_name])
                )

    def attach_to_entry(self, runtime, device_info) -> None:
        """Bind the entity to a config entry and its device.

        The entity is then polled by the integration together with the other
        entities of the device and named after the device.
        """
        self._runtime = runtime
        self._attr_has_entity_name = True
        self._attr_device_info = device_info
        # Names the direction control of the fan dialog after what it does:
        # turning the head, or the vertical oscillation of P70 and P76.
        self._attr_translation_key = (
            "fan_vertical" if isinstance(self, (XiaomiFanP70, XiaomiFanP76)) else "fan"
        )

    async def async_added_to_hass(self) -> None:
        """Write the state whenever the integration fetched new data."""
        await super().async_added_to_hass()
        if self._runtime is not None:
            self.async_on_remove(
                self._runtime.async_add_listener(self.async_write_ha_state)
            )

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the generic Xiaomi device."""
        self._name = name
        self._device = device
        self._model = model
        self._unique_id = unique_id
        self._retry = 0
        self._retries = retries
        self._preset_modes_override = preset_modes_override

        self._available = False
        self._state = None
        self._state_attrs = {ATTR_MODEL: self._model}
        self._device_features = FEATURE_SET_BUZZER
        self._skip_update = False

    @property
    def supported_features(self):
        """Flag supported features."""
        return 0

    @property
    def should_poll(self):
        """Poll the device, unless the integration polls it (config entry)."""
        return self._runtime is None

    @property
    def unique_id(self):
        """Return an unique ID."""
        return self._unique_id

    @property
    def name(self):
        """Return the name of the device if any."""
        if self._runtime is not None:
            # The main entity of the device carries the device name.
            return None
        return self._name

    @property
    def available(self):
        """Return true when state is known."""
        return self._available

    @property
    def extra_state_attributes(self):
        """Return the extra state attributes of the device."""
        return self._state_attrs

    @property
    def is_on(self):
        """Return true if device is on."""
        return self._state

    @staticmethod
    def _extract_value_from_attribute(state, attribute):
        value = getattr(state, attribute, None)
        if isinstance(value, Enum):
            return value.value

        return value

    async def _try_command(self, mask_error, func, *args, **kwargs):
        """Call a miio device command handling error messages."""
        try:
            result = await self.hass.async_add_executor_job(
                partial(func, *args, **kwargs)
            )

            _LOGGER.debug("Response received from miio device: %s", result)

            return result == SUCCESS
        except FanException as exc:
            _LOGGER.warning("%s %s", mask_error, exc)
            self._command_failed = True
            return False
        except DeviceException as exc:
            _LOGGER.error("%s %s", mask_error, exc)
            self._available = False
            self._command_failed = True
            return False

    @_refresh_after_command
    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Turn the device on."""
        if percentage == 0 or preset_mode == SPEED_OFF:
            await self.async_turn_off(**kwargs)
            return

        if percentage is not None:
            await self.async_set_percentage(percentage)
        elif preset_mode is not None:
            await self.async_set_preset_mode(preset_mode)
        else:
            result = await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

            if not result:
                return

        self._state = True
        self._skip_update = True

    @_refresh_after_command
    async def async_turn_off(self, **kwargs) -> None:
        """Turn the device off."""
        result = await self._try_command(
            "Turning the miio device off failed.", self._device.off
        )

        if result:
            self._state = False
            self._skip_update = True

    async def async_set_buzzer_on(self):
        """Turn the buzzer on."""
        if self._device_features & FEATURE_SET_BUZZER == 0:
            return

        await self._try_command(
            "Turning the buzzer of the miio device on failed.",
            self._device.set_buzzer,
            True,
        )

    async def async_set_buzzer_off(self):
        """Turn the buzzer off."""
        if self._device_features & FEATURE_SET_BUZZER == 0:
            return

        await self._try_command(
            "Turning the buzzer of the miio device off failed.",
            self._device.set_buzzer,
            False,
        )

    async def async_set_child_lock_on(self):
        """Turn the child lock on."""
        if self._device_features & FEATURE_SET_CHILD_LOCK == 0:
            return

        await self._try_command(
            "Turning the child lock of the miio device on failed.",
            self._device.set_child_lock,
            True,
        )

    async def async_set_child_lock_off(self):
        """Turn the child lock off."""
        if self._device_features & FEATURE_SET_CHILD_LOCK == 0:
            return

        await self._try_command(
            "Turning the child lock of the miio device off failed.",
            self._device.set_child_lock,
            False,
        )


class XiaomiFan(XiaomiGenericDevice):
    """Representation of a Xiaomi Pedestal Fan."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False

        self._state_attrs.update(
            {attribute: None for attribute in self._available_attributes}
        )

    @property
    def supported_features(self) -> int:
        """Supported features."""
        return (
            FanEntityFeature.SET_SPEED
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.OSCILLATE
            | FanEntityFeature.DIRECTION
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        # On state change the device doesn't provide the new state immediately.
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._oscillate = state.oscillate
            self._natural_mode = state.natural_speed != 0
            self._state = state.is_on

            if self._natural_mode:
                for preset_mode, range in FAN_PRESET_MODES.items():
                    if state.natural_speed in range:
                        self._preset_mode = preset_mode
                        self._percentage = state.natural_speed
                        break
            else:
                for preset_mode, range in FAN_PRESET_MODES.items():
                    if state.direct_speed in range:
                        self._preset_mode = preset_mode
                        self._percentage = state.direct_speed
                        break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    @property
    def percentage(self):
        """Return the current speed."""
        return self._percentage

    @property
    def preset_modes(self):
        """Get the list of available preset modes."""
        return self._preset_modes

    @property
    def preset_mode(self):
        """Get the current preset mode."""
        return self._preset_mode

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if preset_mode == SPEED_OFF:
            await self.async_turn_off()
            return

        if self._natural_mode:
            await self._try_command(
                "Setting fan speed of the miio device failed.",
                self._device.set_natural_speed,
                FAN_PRESET_MODE_VALUES[preset_mode],
            )
        else:
            await self._try_command(
                "Setting fan speed of the miio device failed.",
                self._device.set_direct_speed,
                FAN_PRESET_MODE_VALUES[preset_mode],
            )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan speed percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        if self._natural_mode:
            await self._try_command(
                "Setting fan speed percentage of the miio device failed.",
                self._device.set_natural_speed,
                percentage,
            )
        else:
            await self._try_command(
                "Setting fan speed percentage of the miio device failed.",
                self._device.set_direct_speed,
                percentage,
            )

    async def async_set_direction(self, direction: str) -> None:
        """Set the direction of the fan."""
        if direction == "forward":
            direction = "right"

        if direction == "reverse":
            direction = "left"

        if self._oscillate:
            await self._try_command(
                "Setting oscillate off of the miio device failed.",
                self._device.set_oscillate,
                False,
            )

        await self._try_command(
            "Setting move direction of the miio device failed.",
            self._rotate,
            FanMoveDirection(direction),
        )

    def _rotate(self, direction: FanMoveDirection):
        """Turn the fan head by one step (blocking).

        The MIoT fans keep the last move direction in a property and ignore a
        write of the same value, so only the first of several steps to the
        same side moved the fan. Resetting the property to "none" first makes
        every step count.
        """
        if isinstance(self._device, (FanMiot, FanP33, FanP39)):
            try:
                self._device.set_property("set_move", 0)
            except DeviceException as exc:
                _LOGGER.debug("Resetting the move direction failed: %s", exc)
        return self._device.set_rotate(direction)

    @property
    def oscillating(self):
        """Return the oscillation state."""
        return self._oscillate

    async def async_oscillate(self, oscillating: bool) -> None:
        """Set oscillation."""
        if oscillating:
            await self._try_command(
                "Setting oscillate on of the miio device failed.",
                self._device.set_oscillate,
                True,
            )
        else:
            await self._try_command(
                "Setting oscillate off of the miio device failed.",
                self._device.set_oscillate,
                False,
            )

    async def async_set_oscillation_angle(self, angle: int) -> None:
        """Set oscillation angle."""
        if self._device_features & FEATURE_SET_OSCILLATION_ANGLE == 0:
            return

        await self._try_command(
            "Setting angle of the miio device failed.", self._device.set_angle, angle
        )

    async def async_set_delay_off(self, delay_off_countdown: int) -> None:
        """Set scheduled off timer in minutes."""

        await self._try_command(
            "Setting delay off miio device failed.",
            self._device.delay_off,
            delay_off_countdown * 60,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set the led brightness."""
        if self._device_features & FEATURE_SET_LED_BRIGHTNESS == 0:
            return

        await self._try_command(
            "Setting the led brightness of the miio device failed.",
            self._device.set_led_brightness,
            FanLedBrightness(brightness),
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        self._natural_mode = True
        await self.async_set_percentage(self._percentage)

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        self._natural_mode = False
        await self.async_set_percentage(self._percentage)

    async def async_set_vertical_oscillation_angle(self, vertical_angle: int) -> None:
        """Set vertical oscillation angle."""
        if self._device_features & FEATURE_SET_VERTICAL_OSCILLATION_ANGLE == 0:
            return

        await self._try_command(
            "Setting vertical oscillation angle of the miio device failed.",
            self._device.set_vertical_angle,
            vertical_angle,
        )


class XiaomiFanP5(XiaomiFan):
    """Representation of a Xiaomi Pedestal Fan P5."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_P5
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_P5
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False

        self._state_attrs.update(
            {attribute: None for attribute in self._available_attributes}
        )

    async def async_update(self):
        """Fetch state from the device."""
        # On state change the device doesn't provide the new state immediately.
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.speed
            self._oscillate = state.oscillate
            self._natural_mode = state.mode == FanOperationMode.Nature
            self._state = state.is_on

            for preset_mode, range in FAN_PRESET_MODES.items():
                if state.speed in range:
                    self._preset_mode = preset_mode
                    break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                }
            )

            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if preset_mode == SPEED_OFF:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )
        await self._try_command(
            "Setting fan speed of the miio device failed.",
            self._device.set_speed,
            FAN_PRESET_MODE_VALUES_P5[preset_mode],
        )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan speed percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )
        await self._try_command(
            "Setting fan speed percentage of the miio device failed.",
            self._device.set_speed,
            percentage,
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        await self._try_command(
            "Turning on natural mode of the miio device failed.",
            self._device.set_mode,
            FanOperationMode.Nature,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        await self._try_command(
            "Turning on natural mode of the miio device failed.",
            self._device.set_mode,
            FanOperationMode.Normal,
        )

    async def async_set_delay_off(self, delay_off_countdown: int) -> None:
        """Set scheduled off timer in minutes."""

        await self._try_command(
            "Setting delay off miio device failed.",
            self._device.delay_off,
            delay_off_countdown,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set LED on (brightness != 2) or off (brightness == 2)."""
        if self._device_features & FEATURE_SET_LED == 0:
            return
        await self._try_command(
            "Setting LED of the miio device failed.",
            self._device.set_led,
            brightness != 2,
        )


class XiaomiFanMiot(XiaomiFanP5):
    """Representation of a Xiaomi Pedestal Fan P9, P10, P11, P18, P30."""

    pass


class XiaomiFanLeshow(XiaomiGenericDevice):
    """Representation of a Xiaomi Fan Leshow SS4."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_LESHOW_SS4
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_LESHOW_SS4
        self._percentage = None
        self._preset_modes = [mode.name for mode in FanLeshowOperationMode]
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override
        self._oscillate = None

        self._state_attrs.update(
            {attribute: None for attribute in self._available_attributes}
        )

    @property
    def supported_features(self) -> int:
        """Supported features."""
        return (
            FanEntityFeature.SET_SPEED
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.OSCILLATE
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        # On state change the device doesn't provide the new state immediately.
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.speed
            self._oscillate = state.oscillate
            self._state = state.is_on

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    @property
    def percentage(self):
        """Return the current speed."""
        return self._percentage

    @property
    def preset_modes(self):
        """Get the list of available preset modes."""
        return self._preset_modes

    @property
    def preset_mode(self):
        """Get the current preset mode."""
        if self._state:
            return FanLeshowOperationMode(self._state_attrs[ATTR_MODE]).name

        return None

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        await self._try_command(
            "Setting preset mode of the miio device failed.",
            self._device.set_mode,
            FanLeshowOperationMode[preset_mode.title()],
        )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan speed percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        await self._try_command(
            "Setting fan speed percentage of the miio device failed.",
            self._device.set_speed,
            percentage,
        )

    @property
    def oscillating(self):
        """Return the oscillation state."""
        return self._oscillate

    async def async_oscillate(self, oscillating: bool) -> None:
        """Set oscillation."""
        if oscillating:
            await self._try_command(
                "Setting oscillate on of the miio device failed.",
                self._device.set_oscillate,
                True,
            )
        else:
            await self._try_command(
                "Setting oscillate off of the miio device failed.",
                self._device.set_oscillate,
                False,
            )

    async def async_set_delay_off(self, delay_off_countdown: int) -> None:
        """Set scheduled off timer in minutes."""

        await self._try_command(
            "Setting delay off miio device failed.",
            self._device.delay_off,
            delay_off_countdown,
        )


class XiaomiFan1C(XiaomiFan):
    """Representation of a Xiaomi Fan 1C."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_1C
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_1C
        self._preset_modes = list(FAN_PRESET_MODES_1C)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._oscillate = None

        self._state_attrs.update(
            {attribute: None for attribute in self._available_attributes}
        )

    @property
    def supported_features(self) -> int:
        """Supported features."""
        return (
            FanEntityFeature.SET_SPEED
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.OSCILLATE
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        # On state change the device doesn't provide the new state immediately.
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._oscillate = state.oscillate
            self._state = state.is_on

            for preset_mode, value in FAN_PRESET_MODES_1C.items():
                if state.speed == value:
                    self._preset_mode = preset_mode

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    @property
    def percentage(self) -> int | None:
        """Return the current speed percentage."""
        if self._preset_mode not in FAN_SPEEDS_1C:
            return None
        return ordered_list_item_to_percentage(FAN_SPEEDS_1C, self._preset_mode)

    @property
    def speed_count(self) -> int:
        """Return the number of speeds the fan supports."""
        return len(FAN_SPEEDS_1C)

    @property
    def preset_modes(self):
        """Get the list of available preset modes."""
        return self._preset_modes

    @property
    def preset_mode(self):
        """Get the current preset mode."""
        if self._state:
            return self._preset_mode

        return None

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )
        await self._try_command(
            "Setting preset mode of the miio device failed.",
            self._device.set_speed,
            FAN_PRESET_MODES_1C[preset_mode],
        )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan speed percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )
        await self._try_command(
            "Setting preset mode of the miio device failed.",
            self._device.set_speed,
            FAN_PRESET_MODES_1C[
                percentage_to_ordered_list_item(FAN_SPEEDS_1C, percentage)
            ],
        )

    @property
    def oscillating(self):
        """Return the oscillation state."""
        return self._oscillate

    async def async_oscillate(self, oscillating: bool) -> None:
        """Set oscillation."""
        if oscillating:
            await self._try_command(
                "Setting oscillate on of the miio device failed.",
                self._device.set_oscillate,
                True,
            )
        else:
            await self._try_command(
                "Setting oscillate off of the miio device failed.",
                self._device.set_oscillate,
                False,
            )

    async def async_set_delay_off(self, delay_off_countdown: int) -> None:
        """Set scheduled off timer in minutes."""

        await self._try_command(
            "Setting delay off miio device failed.",
            self._device.delay_off,
            delay_off_countdown,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set LED on (brightness != 2) or off (brightness == 2)."""
        if self._device_features & FEATURE_SET_LED == 0:
            return
        await self._try_command(
            "Setting LED of the miio device failed.",
            self._device.set_led,
            brightness != 2,
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            FanOperationMode.Nature,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            FanOperationMode.Normal,
        )


class XiaomiFanZA5(XiaomiFan):
    """Representation of a Xiaomi Fan ZA5."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_ZA5
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_ZA5
        self._preset_modes = list(FAN_PRESET_MODES_ZA5)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._state_attrs.update(
            {attribute: None for attribute in self._available_attributes}
        )

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.DIRECTION
            | FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.fan_speed
            self._oscillate = state.swing_mode
            self._natural_mode = state.mode == OperationModeFanZA5.Nature.name
            self._state = state.power

            for preset_mode, speed_range in FAN_PRESET_MODES.items():
                if state.fan_speed in speed_range:
                    self._preset_mode = preset_mode
                    break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0
        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    @property
    def percentage(self) -> int | None:
        """Return the current speed as a percentage."""
        return self._percentage

    @property
    def speed_count(self) -> int:
        """Return the number of speeds the fan supports."""
        return 100

    @property
    def preset_modes(self):
        """Return the list of available preset modes."""
        return self._preset_modes

    @property
    def preset_mode(self):
        """Return the current preset mode."""
        if self._state:
            return self._preset_mode
        return None

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )
        await self._try_command(
            "Setting preset mode of the miio device failed.",
            self._device.set_speed,
            FAN_PRESET_MODES_ZA5[preset_mode],
        )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan speed percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )
        await self._try_command(
            "Setting preset mode of the miio device failed.",
            self._device.set_speed,
            percentage,
        )

    async def async_oscillate(self, oscillating: bool) -> None:
        """Set oscillation."""
        if oscillating:
            await self._try_command(
                "Setting oscillate on of the miio device failed.",
                self._device.set_oscillate,
                True,
            )
        else:
            await self._try_command(
                "Setting oscillate off of the miio device failed.",
                self._device.set_oscillate,
                False,
            )

    async def async_set_delay_off(self, delay_off_countdown: int) -> None:
        """Set scheduled off timer in minutes."""

        await self._try_command(
            "Setting delay off miio device failed.",
            self._device.delay_off,
            delay_off_countdown * 60,
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            FanOperationMode.Nature,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            FanOperationMode.Normal,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set the led brightness."""
        brightness = FanLedBrightness(brightness)
        if brightness == FanLedBrightness.Bright:
            brightness = 100
        elif brightness == FanLedBrightness.Dim:
            brightness = 1
        else:
            brightness = 0
        await self.async_set_raw_led_brightness(brightness)

    async def async_set_raw_led_brightness(self, brightness: int):
        """Set the raw led brightness."""
        if self._device_features & FEATURE_SET_LED_BRIGHTNESS == 0:
            return

        await self._try_command(
            "Setting the led brightness of the miio device failed.",
            self._device.set_light,
            brightness,
        )

    async def async_set_anion_on(self):
        """Turn anion on."""
        if self._device_features & FEATURE_SET_ANION == 0:
            return

        await self._try_command(
            "Setting anion of the miio device failed.",
            self._device.set_anion,
            True,
        )

    async def async_set_anion_off(self):
        """Turn anion off."""
        if self._device_features & FEATURE_SET_ANION == 0:
            return

        await self._try_command(
            "Setting anion of the miio device failed.",
            self._device.set_anion,
            False,
        )


class OperationModeFanZA5(Enum):
    """Operation mode enum for FanZA5."""

    Nature = 0
    Normal = 1


class FanStatusZA5(DeviceStatus):
    """Container for status reports for FanZA5."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Initialize."""
        self.data = data

    @property
    def anion(self) -> bool:
        """Return the anion state."""
        return self.data["anion"]

    @property
    def battery_supported(self) -> bool:
        """Return whether battery is supported."""
        return self.data["battery_supported"]

    @property
    def buttons_pressed(self) -> str:
        """Return the buttons currently pressed."""
        code = self.data["buttons_pressed"]
        if code == 0:
            return "None"
        if code == 1:
            return "Power"
        if code == 2:
            return "Swing"
        return "Unknown"

    @property
    def buzzer(self) -> bool:
        """Return the buzzer state."""
        return self.data["buzzer"]

    @property
    def child_lock(self) -> bool:
        """Return the child lock state."""
        return self.data["child_lock"]

    @property
    def fan_level(self) -> int:
        """Return the fan level."""
        return self.data["fan_level"]

    @property
    def fan_speed(self) -> int:
        """Return the fan speed."""
        return self.data["fan_speed"]

    @property
    def humidity(self) -> int:
        """Return the humidity."""
        return self.data["humidity"]

    @property
    def light(self) -> int:
        """Return the light level."""
        return self.data["light"]

    @property
    def light_enum(self) -> str:
        """Return the light level as a named brightness."""
        if self.light == 1:
            brightness = 1
        elif self.light == 0:
            brightness = 2
        else:
            brightness = 0
        return FanLedBrightness(brightness).name

    @property
    def mode(self) -> str:
        """Return the operation mode."""
        return OperationModeFanZA5(self.data["mode"]).name

    @property
    def power(self) -> bool:
        """Return the power state."""
        return self.data["power"]

    @property
    def power_off_time(self) -> int:
        """Return the power off time."""
        return self.data["power_off_time"]

    @property
    def powersupply_attached(self) -> bool:
        """Return whether the power supply is attached."""
        return self.data["powersupply_attached"]

    @property
    def speed_rpm(self) -> int:
        """Return the fan speed in RPM."""
        return self.data["speed_rpm"]

    @property
    def swing_mode(self) -> bool:
        """Return the swing mode state."""
        return self.data["swing_mode"]

    @property
    def swing_mode_angle(self) -> int:
        """Return the swing mode angle."""
        return self.data["swing_mode_angle"]

    @property
    def temperature(self) -> Any:
        """Return the temperature."""
        return self.data["temperature"]

    @property
    def led(self) -> bool | None:
        """Return the LED state."""
        if self.light is None:
            return
        return self.light > 0

    @property
    def battery_state(self) -> str:
        """Return the battery state."""
        if self.powersupply_attached:
            return "Charging"
        return "Discharging"


class FanZA5(MiotDevice):
    """Main class representing the Xiaomi Fan ZA5 (zhimi.fan.za5)."""

    mapping = {
        # https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:device:fan:0000A005:zhimi-za5:1
        "power": {"siid": 2, "piid": 1},
        "fan_level": {"siid": 2, "piid": 2},
        "swing_mode": {"siid": 2, "piid": 3},
        "swing_mode_angle": {"siid": 2, "piid": 5},
        "mode": {"siid": 2, "piid": 7},
        "power_off_time": {"siid": 2, "piid": 10},
        "anion": {"siid": 2, "piid": 11},
        "child_lock": {"siid": 3, "piid": 1},
        "light": {"siid": 4, "piid": 3},
        "buzzer": {"siid": 5, "piid": 1},
        "buttons_pressed": {"siid": 6, "piid": 1},
        "battery_supported": {"siid": 6, "piid": 2},
        "set_move": {"siid": 6, "piid": 3},
        "speed_rpm": {"siid": 6, "piid": 4},
        "powersupply_attached": {"siid": 6, "piid": 5},
        "fan_speed": {"siid": 6, "piid": 8},
        "humidity": {"siid": 7, "piid": 1},
        "temperature": {"siid": 7, "piid": 7},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        model: str = MODEL_FAN_ZA5,
    ) -> None:
        """Initialize."""
        super().__init__(ip, token, start_id, debug, lazy_discover, model=model)

    def status(self):
        """Retrieve properties."""
        return FanStatusZA5(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def on(self):
        """Power on."""
        return self.set_property("power", True)

    def off(self):
        """Power off."""
        return self.set_property("power", False)

    def set_anion(self, anion: bool):
        """Set anion on/off."""
        return self.set_property("anion", anion)

    def set_speed(self, speed: int):
        """Set fan speed."""
        if speed < 0 or speed > 100:
            raise FanException(f"Invalid speed: {speed}")

        return self.set_property("fan_speed", speed)

    def set_angle(self, angle: int):
        """Set the oscillation angle."""
        if angle not in [30, 60, 90, 120]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(f"{i}" for i in [30, 60, 90, 120])
            )

        return self.set_property("swing_mode_angle", angle)

    def set_oscillate(self, oscillate: bool):
        """Set oscillate on/off."""
        if oscillate:
            return self.set_property("swing_mode", True)
        else:
            return self.set_property("swing_mode", False)

    def set_buzzer(self, buzzer: bool):
        """Set buzzer on/off."""
        if buzzer:
            return self.set_property("buzzer", True)
        else:
            return self.set_property("buzzer", False)

    def set_child_lock(self, lock: bool):
        """Set child lock on/off."""
        return self.set_property("child_lock", lock)

    def set_light(self, light: int):
        """Set indicator brightness."""
        if light < 0 or light > 100:
            raise FanException(f"Invalid light: {light}")

        return self.set_property("light", light)

    def set_mode(self, mode: FanOperationMode):
        """Set mode."""
        return self.set_property("mode", OperationModeFanZA5[mode.name].value)

    def delay_off(self, seconds: int):
        """Set delay off seconds."""

        if seconds < 0 or seconds > 10 * 60 * 60:
            raise FanException(f"Invalid value for a delayed turn off: {seconds}")

        return self.set_property("power_off_time", seconds)

    def set_rotate(self, direction: FanMoveDirection):
        """Rotate fan 7.5 degrees horizontally to given direction."""
        return self.set_property("set_move", direction.name.lower())


class XiaomiFanP33(XiaomiFanMiot):
    """Representation of a Xiaomi Fan P33."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_P33
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_P33
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_P33)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False

        self._state_attrs.update(
            {attribute: None for attribute in self._available_attributes}
        )

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.DIRECTION
            | FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    """
    TODO:
    - setting child lock works, but HA always reads the value as null
    """

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.percentage
            self._oscillate = state.oscillate
            self._natural_mode = state.mode == OperationModeFanP33.Nature.name
            self._state = state.power

            for preset_mode, speed_range in FAN_PRESET_MODES.items():
                if state.percentage in speed_range:
                    self._preset_mode = preset_mode
                    break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    @property
    def percentage(self) -> int | None:
        """Return the current speed as a percentage."""
        return self._percentage

    @property
    def preset_modes(self):
        """Return the list of available preset modes."""
        return self._preset_modes

    @property
    def preset_mode(self):
        """Return the current preset mode."""
        if self._state:
            return self._preset_mode
        return None

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP33.Nature,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP33.Normal,
        )


class OperationModeFanP33(Enum):
    """Operation mode enum for FanP33."""

    Normal = 0
    Nature = 1


class FanStatusP33(DeviceStatus):
    """Container for status reports for FanP33."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Initialize with response from Fan (dmaker.fan.p33, fw: 2.1.3).

        {'did': 'power', 'siid': 2, 'piid': 1, 'code': 0, 'value': True},
        {'did': 'fan_level', 'siid': 2, 'piid': 2, 'code': 0, 'value': 1},
        {'did': 'swing_mode', 'siid': 2, 'piid': 4, 'code': 0, 'value': False},
        {'did': 'swing_mode_angle', 'siid': 2, 'piid': 5, 'code': 0, 'value': 120},
        {'did': 'mode', 'siid': 2, 'piid': 3, 'code': 0, 'value': 1},
        {'did': 'power_off_time', 'siid': 3, 'piid': 1, 'code': 0, 'value': 0},
        {'did': 'child_lock', 'siid': 7, 'piid': 1, 'code': 0, 'value': False},
        {'did': 'light', 'siid': 4, 'piid': 1, 'code': 0, 'value': True},
        {'did': 'buzzer', 'siid': 5, 'piid': 1, 'code': 0, 'value': True},
        {'did': 'set_move', 'siid': 6, 'piid': 1, 'code': -4003},
        {'did': 'fan_speed', 'siid': 2, 'piid': 6, 'code': 0, 'value': 20},
        """
        self.data = data

    @property
    def buzzer(self) -> bool:
        """Return the buzzer state."""
        return self.data["buzzer"]

    @property
    def child_lock(self) -> bool:
        """Return the child lock state."""
        return self.data["child_lock"]

    @property
    def fan_level(self) -> int:
        """Return the fan level."""
        return self.data["fan_level"]

    @property
    def percentage(self) -> int:
        """Return the current speed as a percentage."""
        return self.data["fan_speed"]

    @property
    def light(self) -> bool:
        """Return the light state."""
        return self.data["light"]

    @property
    def led(self) -> bool:
        """Return the LED state."""
        return self.light

    @property
    def mode(self) -> str:
        """Return the operation mode."""
        return OperationModeFanP33(self.data["mode"]).name

    @property
    def power(self) -> bool:
        """Return the power state."""
        return self.data["power"]

    @property
    def delay_off_countdown(self) -> int:
        """Return the delay off countdown."""
        return self.data["power_off_time"]

    @property
    def oscillate(self) -> bool:
        """Return the oscillation state."""
        return self.data["swing_mode"]

    @property
    def angle(self) -> int:
        """Return the oscillation angle."""
        return self.data["swing_mode_angle"]


class FanP33(MiotDevice):
    """Main class representing the Xiaomi Fan P33 (dmaker.fan.p33)."""

    mapping = {
        # https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:device:fan:0000A005:dmaker-p33:1
        "power": {"siid": 2, "piid": 1},
        "fan_level": {"siid": 2, "piid": 2},
        "swing_mode": {"siid": 2, "piid": 4},
        "swing_mode_angle": {"siid": 2, "piid": 5},
        "mode": {"siid": 2, "piid": 3},
        "power_off_time": {"siid": 3, "piid": 1},
        "child_lock": {"siid": 7, "piid": 1},
        "light": {"siid": 4, "piid": 1},
        "buzzer": {"siid": 5, "piid": 1},
        "set_move": {"siid": 6, "piid": 1},
        "fan_speed": {"siid": 2, "piid": 6},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        model: str = MODEL_FAN_P33,
    ) -> None:
        """Initialize."""
        super().__init__(ip, token, start_id, debug, lazy_discover, model=model)

    def status(self):
        """Retrieve properties."""
        return FanStatusP33(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def on(self):
        """Power on."""
        return self.set_property("power", True)

    def off(self):
        """Power off."""
        return self.set_property("power", False)

    def set_speed(self, speed: int):
        """Set fan speed, needed to wrap next method."""
        return self.set_percentage(speed)

    def set_percentage(self, percentage: int):
        """Set fan percentage."""
        if percentage < 0 or percentage > 100:
            raise FanException(f"Invalid percentage: {percentage}")

        return self.set_property("fan_speed", percentage)

    def set_angle(self, angle: int):
        """Set the oscillation angle."""
        if angle not in [30, 60, 90, 120, 140]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(f"{i}" for i in [30, 60, 90, 120, 140])
            )

        return self.set_property("swing_mode_angle", angle)

    def set_oscillate(self, oscillate: bool):
        """Set oscillate on/off."""
        if oscillate:
            return self.set_property("swing_mode", True)
        else:
            return self.set_property("swing_mode", False)

    def set_buzzer(self, buzzer: bool):
        """Set buzzer on/off."""
        if buzzer:
            return self.set_property("buzzer", True)
        else:
            return self.set_property("buzzer", False)

    def set_child_lock(self, lock: bool):
        """Set child lock on/off."""
        self.status()
        return self.set_property("child_lock", lock)

    def set_light(self, light: bool):
        """Set indicator state."""
        return self.set_property("light", light)

    def set_led(self, led: bool):
        """Set indicator state through the common fan LED interface."""
        return self.set_light(led)

    def set_mode(self, mode: OperationModeFanP33):
        """Set mode."""
        return self.set_property("mode", OperationModeFanP33[mode.name].value)

    def delay_off(self, minutes: int):
        """Set delay off minutes."""

        if minutes < 0 or minutes > 480:
            raise FanException(f"Invalid value for a delayed turn off: {minutes}")

        return self.set_property("power_off_time", minutes)

    def set_rotate(self, direction: FanMoveDirection):
        """Rotate fan 7.5 degrees horizontally to given direction."""
        # Values for P33
        # { "value": 0, "description": "NONE" },
        # { "value": 1, "description": "LEFT" },
        # { "value": 2, "description": "RIGHT" }
        value = 0
        if direction == FanMoveDirection.Left:
            value = 1
        elif direction == FanMoveDirection.Right:
            value = 2
        return self.set_property("set_move", value)


class XiaomiFanP39(XiaomiFanMiot):
    """Representation of a Xiaomi Fan P39."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_P39
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_P39
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_P39)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False

        self._state_attrs.update(
            {attribute: None for attribute in self._available_attributes}
        )

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.DIRECTION
            | FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.fan_speed
            self._oscillate = state.oscillate
            self._natural_mode = state.mode == OperationModeFanP39.Nature.name
            self._state = state.power

            for preset_mode, speed_range in FAN_PRESET_MODES.items():
                if state.fan_speed in speed_range:
                    self._preset_mode = preset_mode
                    break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    @property
    def percentage(self) -> int | None:
        """Return the current speed as a percentage."""
        return self._percentage

    @property
    def preset_modes(self):
        """Return the list of available preset modes."""
        return self._preset_modes

    @property
    def preset_mode(self):
        """Return the current preset mode."""
        if self._state:
            return self._preset_mode
        return None

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP39.Nature,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return

        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP39.Normal,
        )


class OperationModeFanP39(Enum):
    """Operation mode enum for FanP39."""

    Normal = 0
    Nature = 1
    Sleep = 2


class FanStatusP39(DeviceStatus):
    """Container for status reports for FanP39."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Initialize."""
        self.data = data

    @property
    def child_lock(self) -> bool:
        """Return the child lock state."""
        return self.data["child_lock"]

    @property
    def fan_level(self) -> int:
        """Return the fan level."""
        return self.data["fan_level"]

    @property
    def fan_speed(self) -> int:
        """Return the fan speed."""
        return self.data["fan_speed"]

    @property
    def mode(self) -> str:
        """Return the operation mode."""
        return OperationModeFanP39(self.data["mode"]).name

    @property
    def power(self) -> bool:
        """Return the power state."""
        return self.data["power"]

    @property
    def delay_off_countdown(self) -> int:
        """Return the delay off countdown."""
        return self.data["power_off_time"]

    @property
    def oscillate(self) -> bool:
        """Return the oscillation state."""
        return self.data["swing_mode"]

    @property
    def angle(self) -> int:
        """Return the oscillation angle."""
        return self.data["swing_mode_angle"]


class FanP39(MiotDevice):
    """Main class representing the Xiaomi Fan P39 (dmaker.fan.p39)."""

    mapping = {
        # https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:device:fan:0000A005:dmaker-p39:1
        "power": {"siid": 2, "piid": 1},
        "fan_level": {"siid": 2, "piid": 2},
        "mode": {"siid": 2, "piid": 4},
        "swing_mode": {"siid": 2, "piid": 5},
        "swing_mode_angle": {"siid": 2, "piid": 6},
        "power_off_time": {"siid": 2, "piid": 8},
        "set_move": {"siid": 2, "piid": 10, "access": ["write"]},
        "fan_speed": {"siid": 2, "piid": 11},
        "child_lock": {"siid": 3, "piid": 1},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        model: str = MODEL_FAN_P39,
    ) -> None:
        """Initialize."""
        super().__init__(ip, token, start_id, debug, lazy_discover, model=model)

    # backported and adapted from current master
    def get_properties_for_mapping(self, *, max_properties=15) -> list:
        """Retrieve raw properties based on mapping."""
        mapping = self._get_mapping()

        # We send property key in "did" because it's sent back via response and we can identify the property.
        properties = [
            {"did": k, **_filter_request_fields(v)}
            for k, v in mapping.items()
            if "aiid" not in v and ("access" not in v or "read" in v["access"])
        ]

        return self.get_properties(
            properties, property_getter="get_properties", max_properties=max_properties
        )

    def status(self):
        """Retrieve properties."""
        return FanStatusP39(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def on(self):
        """Power on."""
        return self.set_property("power", True)

    def off(self):
        """Power off."""
        return self.set_property("power", False)

    def set_speed(self, speed: int):
        """Set fan speed."""
        if speed < 0 or speed > 100:
            raise FanException(f"Invalid speed: {speed}")

        return self.set_property("fan_speed", speed)

    def set_angle(self, angle: int):
        """Set the oscillation angle."""
        if angle not in [30, 60, 90, 120, 140]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(f"{i}" for i in [30, 60, 90, 120, 140])
            )

        return self.set_property("swing_mode_angle", angle)

    def set_oscillate(self, oscillate: bool):
        """Set oscillate on/off."""
        if oscillate:
            return self.set_property("swing_mode", True)
        else:
            return self.set_property("swing_mode", False)

    def set_child_lock(self, lock: bool):
        """Set child lock on/off."""
        self.status()
        return self.set_property("child_lock", lock)

    def set_mode(self, mode: OperationModeFanP39):
        """Set mode."""
        return self.set_property("mode", OperationModeFanP39[mode.name].value)

    def delay_off(self, minutes: int):
        """Set delay off minutes."""

        if minutes < 0 or minutes > 480:
            raise FanException(f"Invalid value for a delayed turn off: {minutes}")

        return self.set_property("power_off_time", minutes)

    def set_rotate(self, direction: FanMoveDirection):
        """Rotate fan 7.5 degrees horizontally to given direction."""
        # Values for P39
        # { "value": 0, "description": "None" },
        # { "value": 1, "description": "Left" },
        # { "value": 2, "description": "Right" }
        value = 0
        if direction == FanMoveDirection.Left:
            value = 1
        elif direction == FanMoveDirection.Right:
            value = 2
        return self.set_property("set_move", value)


class OperationModeFanP45(Enum):
    """Operating modes for the Xiaomi Smart Tower Fan 2 (xiaomi.fan.p45)."""

    Straight = 0
    Natural = 1
    Sleep = 2


class FanStatusP45(DeviceStatus):
    """Container for status reports for FanP45 (Xiaomi Smart Tower Fan 2)."""

    def __init__(self, data):
        """Initialize."""
        self.data = data

    @property
    def power(self) -> bool:
        """Return the power state."""
        return self.data["power"]

    @property
    def fault(self) -> int:
        """Return the fault code."""
        return self.data["fault"]

    @property
    def fan_level(self) -> int:
        """4-step preset level (1..4)."""
        return self.data["fan_level"]

    @property
    def fan_speed(self) -> int:
        """Fine-grained fan speed percentage (1..100)."""
        return self.data["fan_speed"]

    @property
    def mode(self) -> str:
        """Return the operation mode."""
        return OperationModeFanP45(self.data["mode"]).name

    @property
    def horizontal_swing(self) -> bool:
        """Return the horizontal swing state."""
        return self.data["horizontal_swing"]

    @property
    def horizontal_swing_angle(self) -> int:
        """Return the horizontal swing angle."""
        return self.data["horizontal_swing_angle"]

    @property
    def child_lock(self) -> bool:
        """Return the child lock state."""
        return self.data["child_lock"]

    @property
    def led(self) -> bool:
        """Return the LED state."""
        return self.data["led"]

    @property
    def buzzer(self) -> bool:
        """Return the buzzer state."""
        return self.data["buzzer"]

    @property
    def delay(self) -> bool:
        """Return the delay state."""
        return self.data["delay"]

    @property
    def delay_time(self) -> int:
        """Configured off-delay in minutes (0..480)."""
        return self.data["delay_time"]

    @property
    def delay_remain_time(self) -> int:
        """Remaining off-delay countdown in seconds."""
        return self.data["delay_remain_time"]


class FanP45(MiotDevice):
    """Xiaomi Smart Tower Fan 2 (xiaomi.fan.p45, BHR8846EU).

    Implemented against the canonical xiaomi.fan.p45 MIoT spec instance
    urn:miot-spec-v2:device:fan:0000A005:xiaomi-p45:1:0000D062 (the bare
    ``:1`` URN is not registered on miot-spec.org; only the full instance
    with the ``:0000D062`` suffix resolves). The CN counterpart reports as
    dmaker.fan.p45 and uses a different profile, so this class is
    intentionally only registered for the xiaomi.fan.p45 model string.

    The spec exposes all five horizontal swing angles (30/60/90/120/150)
    and three modes (Straight / Natural / Sleep).
    """

    mapping = {
        # urn:miot-spec-v2:device:fan:0000A005:xiaomi-p45:1:0000D062
        "power": {"siid": 2, "piid": 1},
        "fault": {"siid": 2, "piid": 2, "access": ["read"]},
        "mode": {"siid": 2, "piid": 3},
        "fan_level": {"siid": 2, "piid": 4},
        "fan_speed": {"siid": 2, "piid": 5},
        "horizontal_swing": {"siid": 2, "piid": 6},
        "horizontal_swing_angle": {"siid": 2, "piid": 7},
        "led": {"siid": 5, "piid": 1},
        "buzzer": {"siid": 7, "piid": 1},
        "child_lock": {"siid": 11, "piid": 1},
        "delay": {"siid": 12, "piid": 1},
        "delay_time": {"siid": 12, "piid": 2},
        "delay_remain_time": {"siid": 12, "piid": 3},
        "turn_left": {"siid": 2, "aiid": 4},
        "turn_right": {"siid": 2, "aiid": 5},
    }

    def __init__(
        self,
        ip=None,
        token=None,
        start_id=0,
        debug=0,
        lazy_discover=True,
        timeout=5,
        model=MODEL_FAN_P45,
    ):
        """Initialize."""
        super().__init__(
            ip, token, start_id, debug, lazy_discover, timeout, model=model
        )

    def get_properties_for_mapping(self, *, max_properties=15):
        """Retrieve raw properties, skipping action-only entries."""
        mapping = self._get_mapping()
        properties = [
            {"did": k, **_filter_request_fields(v)}
            for k, v in mapping.items()
            if "aiid" not in v and ("access" not in v or "read" in v["access"])
        ]
        return self.get_properties(
            properties, property_getter="get_properties", max_properties=max_properties
        )

    def status(self):
        """Retrieve properties."""
        return FanStatusP45(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def on(self):
        """Power on."""
        return self.set_property("power", True)

    def off(self):
        """Power off."""
        return self.set_property("power", False)

    def set_speed(self, speed: int):
        """Set fan speed percentage (1..100)."""
        if speed < 1 or speed > 100:
            raise FanException(f"Invalid speed: {speed}")
        return self.set_property("fan_speed", speed)

    def set_fan_level(self, fan_level: int):
        """Set preset fan level (1..4)."""
        if fan_level < 1 or fan_level > 4:
            raise FanException(f"Invalid fan level: {fan_level}")
        return self.set_property("fan_level", fan_level)

    def set_oscillate(self, oscillate: bool):
        """Set horizontal oscillation on/off."""
        return self.set_property("horizontal_swing", bool(oscillate))

    def set_angle(self, angle: int):
        """Set horizontal oscillation included angle.

        Canonical xiaomi.fan.p45 spec exposes 30/60/90/120/150 degrees.
        Region-locked firmware may reject some values at runtime.
        """
        if angle not in [30, 60, 90, 120, 150]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(str(i) for i in [30, 60, 90, 120, 150])
            )
        return self.set_property("horizontal_swing_angle", angle)

    def set_mode(self, mode: OperationModeFanP45):
        """Set mode."""
        return self.set_property("mode", OperationModeFanP45[mode.name].value)

    def set_child_lock(self, lock: bool):
        """Set child lock on/off."""
        return self.set_property("child_lock", bool(lock))

    def set_buzzer(self, buzzer: bool):
        """Set buzzer on/off."""
        return self.set_property("buzzer", bool(buzzer))

    def set_light(self, light: bool):
        """Set indicator state."""
        return self.set_property("led", bool(light))

    def set_led(self, led: bool):
        """Set indicator state through the common fan LED interface."""
        return self.set_light(led)

    def delay_off(self, minutes: int):
        """Set delayed turn-off in minutes (0..480; 0 disables)."""
        if minutes < 0 or minutes > 480:
            raise FanException(f"Invalid value for a delayed turn off: {minutes}")
        # Toggle the delay enable flag in sync with the time value.
        if minutes == 0:
            self.set_property("delay", False)
        else:
            self.set_property("delay", True)
        return self.set_property("delay_time", minutes)

    def turn(self, direction: str):
        """Step the fan 7.5 degrees to the given direction (action call)."""
        if direction == "left":
            return self.call_action("turn_left")
        elif direction == "right":
            return self.call_action("turn_right")
        else:
            raise FanException(
                "Unsupported direction. Supported values: "
                + ", ".join(["left", "right"])
            )


class XiaomiFanP45(XiaomiFanMiot):
    """Representation of the Xiaomi Smart Tower Fan 2 (xiaomi.fan.p45)."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_P45
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_P45
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_P45)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False

        self._state_attrs = {
            ATTR_MODEL: self._model,
            **{attribute: None for attribute in self._available_attributes},
        }

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.fan_speed
            self._oscillate = state.horizontal_swing
            self._natural_mode = state.mode == OperationModeFanP45.Natural.name
            self._state = state.power

            if state.mode == OperationModeFanP45.Sleep.name:
                self._preset_mode = FAN_PRESET_MODE_SLEEP
            else:
                self._preset_mode = None
                for preset_mode, value in FAN_PRESET_MODES_P45.items():
                    if preset_mode in (SPEED_OFF, FAN_PRESET_MODE_SLEEP):
                        continue
                    is_natural = preset_mode.startswith("Natural")
                    if state.fan_level == value and is_natural == self._natural_mode:
                        self._preset_mode = preset_mode
                        break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    @property
    def percentage(self):
        """Return the current percentage."""
        return self._percentage

    @property
    def preset_modes(self):
        """Return the list of available preset modes."""
        return self._preset_modes

    @property
    def preset_mode(self):
        """Return the current preset mode."""
        if self._state:
            return self._preset_mode
        return None

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set preset mode.

        Combines level (1..4) with Straight/Natural mode, or selects standalone Sleep mode.
        """
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if preset_mode == SPEED_OFF:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        if preset_mode == FAN_PRESET_MODE_SLEEP:
            await self._try_command(
                "Setting fan mode failed.",
                self._device.set_mode,
                OperationModeFanP45.Sleep,
            )
            return

        natural = preset_mode.startswith("Natural")
        await self._try_command(
            "Setting fan mode failed.",
            self._device.set_mode,
            OperationModeFanP45.Natural if natural else OperationModeFanP45.Straight,
        )
        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            FAN_PRESET_MODES_P45[preset_mode],
        )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan speed percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        await self._try_command(
            "Setting fan speed percentage of the miio device failed.",
            self._device.set_speed,
            percentage,
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP45.Natural,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP45.Straight,
        )

    async def async_turn(self, direction: str):
        """Turn fan in the given direction."""
        if self._device_features & FEATURE_TURN == 0:
            return
        await self._try_command(
            "Turning the miio device failed.",
            self._device.turn,
            direction,
        )


class OperationModeFanP76(Enum):
    """Operation mode enum for FanP76."""

    Straight = 0
    Natural = 1


class FanStatusP76(DeviceStatus):
    """Container for status reports for FanP76."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Initialize."""
        self.data = data

    @property
    def power(self) -> bool:
        """Return the power state."""
        return self.data["power"]

    @property
    def fault(self) -> int:
        """Return the fault code."""
        return self.data["fault"]

    @property
    def mode(self) -> str:
        """Return the operation mode."""
        return OperationModeFanP76(self.data["mode"]).name

    @property
    def fan_level(self) -> int:
        """Return the fan level."""
        return self.data["fan_level"]

    @property
    def fan_speed(self) -> int:
        """Return the fan speed."""
        return self.data["fan_speed"]

    @property
    def horizontal_swing(self) -> bool:
        """Return the horizontal swing state."""
        return self.data["horizontal_swing"]

    @property
    def horizontal_swing_angle(self) -> int:
        """Return the horizontal swing angle."""
        return self.data["horizontal_swing_angle"]

    @property
    def vertical_swing(self) -> bool:
        """Return the vertical swing state."""
        return self.data["vertical_swing"]

    @property
    def vertical_swing_angle(self) -> int:
        """Return the vertical swing angle."""
        return self.data["vertical_swing_angle"]

    @property
    def child_lock(self) -> bool:
        """Return the child lock state."""
        return self.data["child_lock"]

    @property
    def led(self) -> bool:
        """Return the LED state."""
        return self.data["led"]

    @property
    def buzzer(self) -> bool:
        """Return the buzzer state."""
        return self.data["buzzer"]

    @property
    def delay_time(self) -> int:
        """Return the delay time."""
        return self.data["delay_time"]

    @property
    def delay_remain_time(self) -> int:
        """Return the remaining delay time."""
        return self.data["delay_remain_time"]


class FanP76(MiotDevice):
    """Main class representing the Xiaomi Fan P76 (xiaomi.fan.p76)."""

    mapping = {
        # urn:miot-spec-v2:device:fan:0000A005:xiaomi-p76:1
        "power": {"siid": 2, "piid": 1},
        "fan_level": {"siid": 2, "piid": 4},
        "child_lock": {"siid": 8, "piid": 1},
        "fan_speed": {"siid": 2, "piid": 5},
        "fault": {"siid": 2, "piid": 2},
        "mode": {"siid": 2, "piid": 3},
        "horizontal_swing": {"siid": 2, "piid": 6},
        "horizontal_swing_angle": {"siid": 2, "piid": 7},
        "vertical_swing": {"siid": 2, "piid": 8},
        "vertical_swing_angle": {"siid": 2, "piid": 9},
        "led": {"siid": 5, "piid": 1},
        "buzzer": {"siid": 7, "piid": 1},
        "delay": {"siid": 9, "piid": 1},
        "delay_time": {"siid": 9, "piid": 2},
        "delay_remain_time": {"siid": 9, "piid": 4},
        "turn_left": {"siid": 2, "aiid": 4},
        "turn_right": {"siid": 2, "aiid": 5},
        "turn_up": {"siid": 2, "aiid": 6},
        "turn_down": {"siid": 2, "aiid": 7},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        timeout: int = 5,
        model: str = MODEL_FAN_P76,
    ):
        """Initialize."""
        super().__init__(
            ip, token, start_id, debug, lazy_discover, timeout, model=model
        )

    # backported and adapted from current master
    def get_properties_for_mapping(self, *, max_properties=15) -> list:
        """Retrieve raw properties based on mapping."""
        mapping = self._get_mapping()

        # We send property key in "did" because it's sent back via response and we can identify the property.
        properties = [
            {"did": k, **_filter_request_fields(v)}
            for k, v in mapping.items()
            if "aiid" not in v and ("access" not in v or "read" in v["access"])
        ]

        return self.get_properties(
            properties, property_getter="get_properties", max_properties=max_properties
        )

    def status(self):
        """Retrieve properties."""
        return FanStatusP76(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def on(self):
        """Power on."""
        return self.set_property("power", True)

    def off(self):
        """Power off."""
        return self.set_property("power", False)

    def set_speed(self, speed: int):
        """Set fan speed (1-100)."""
        return self.set_property("fan_speed", speed)

    def set_fan_level(self, fan_level: int):
        """Set fan level (0-3)."""
        return self.set_property("fan_level", fan_level)

    def set_oscillate(self, oscillate: bool):
        """Set horizontal oscillation on/off."""
        return self.set_property("horizontal_swing", oscillate)

    def set_vertical_oscillate(self, oscillate: bool):
        """Set vertical oscillation on/off."""
        return self.set_property("vertical_swing", oscillate)

    def set_buzzer(self, buzzer: bool):
        """Set buzzer on/off."""
        if buzzer:
            return self.set_property("buzzer", True)
        else:
            return self.set_property("buzzer", False)

    def set_child_lock(self, lock: bool):
        """Set child lock on/off."""
        self.status()
        return self.set_property("child_lock", lock)

    def set_angle(self, angle: int):
        """Set the horizontal oscillation angle."""
        if angle not in [30, 60, 90, 120]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(f"{i}" for i in [30, 60, 90, 120])
            )
        return self.set_property("horizontal_swing_angle", angle)

    def set_vertical_angle(self, angle: int):
        """Set vertical oscillation angle."""
        if angle not in [30, 60, 90, 100]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(str(i) for i in [30, 60, 90, 100])
            )
        return self.set_property("vertical_swing_angle", angle)

    def set_light(self, light: bool):
        """Set indicator state."""
        return self.set_property("led", light)

    def set_mode(self, mode: OperationModeFanP76):
        """Set mode."""
        return self.set_property("mode", mode.value)

    def delay_off(self, minutes: int):
        """Set delay off in minutes (0-480)."""
        if minutes < 0 or minutes > 480:
            raise FanException(f"Invalid value for a delayed turn off: {minutes}")
        return self.set_property("delay_time", minutes)

    def turn(self, direction: str):
        """Turn to the given direction."""
        if direction == "left":
            return self.call_action("turn_left")
        elif direction == "right":
            return self.call_action("turn_right")
        elif direction == "up":
            return self.call_action("turn_up")
        elif direction == "down":
            return self.call_action("turn_down")
        else:
            raise FanException(
                "Unsupported direction. Supported values: "
                + ", ".join(["left", "right", "up", "down"])
            )


class XiaomiFanP76(XiaomiFanP33):
    """Representation of a Xiaomi Fan P76."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_P76
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_P76
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_P76)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._vertical_oscillate = None
        self._natural_mode = False

        self._state_attrs = {
            ATTR_MODEL: self._model,
            **{attribute: None for attribute in self._available_attributes},
        }

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.DIRECTION
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    @property
    def current_direction(self) -> str | None:
        """Return the current direction."""
        if self._vertical_oscillate is None:
            return None
        return "forward" if self._vertical_oscillate else "reverse"

    async def async_set_direction(self, direction: str) -> None:
        """Set the fan direction."""
        if direction == "forward":
            await self.async_set_vertical_oscillation_on()
            self._vertical_oscillate = True
        else:
            await self.async_set_vertical_oscillation_off()
            self._vertical_oscillate = False
        self.async_write_ha_state()

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.fan_speed
            self._oscillate = state.horizontal_swing
            self._vertical_oscillate = state.vertical_swing
            self._natural_mode = state.mode == OperationModeFanP76.Natural.name
            self._state = state.power

            for preset_mode, value in FAN_PRESET_MODES_P76.items():
                if preset_mode == SPEED_OFF:
                    continue
                is_natural = preset_mode.startswith("Natural")
                if state.fan_level == value and is_natural == self._natural_mode:
                    self._preset_mode = preset_mode
                    break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if preset_mode == SPEED_OFF:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        natural = preset_mode.startswith("Natural")
        await self._try_command(
            "Setting fan mode failed.",
            self._device.set_mode,
            OperationModeFanP76.Natural if natural else OperationModeFanP76.Straight,
        )
        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            FAN_PRESET_MODES_P76[preset_mode],
        )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan speed percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )
        await self._try_command(
            "Setting fan speed percentage of the miio device failed.",
            self._device.set_speed,
            percentage,
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP76.Natural,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP76.Straight,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set LED on (brightness != 2) or off (brightness == 2)."""
        if self._device_features & FEATURE_SET_LED == 0:
            return
        await self._try_command(
            "Setting LED of the miio device failed.",
            self._device.set_light,
            brightness != 2,
        )

    async def async_set_vertical_oscillation_on(self):
        """Turn vertical oscillation on."""
        if self._device_features & FEATURE_SET_VERTICAL_OSCILLATION == 0:
            return
        await self._try_command(
            "Setting vertical oscillation on of the miio device failed.",
            self._device.set_vertical_oscillate,
            True,
        )

    async def async_set_vertical_oscillation_off(self):
        """Turn vertical oscillation off."""
        if self._device_features & FEATURE_SET_VERTICAL_OSCILLATION == 0:
            return
        await self._try_command(
            "Setting vertical oscillation off of the miio device failed.",
            self._device.set_vertical_oscillate,
            False,
        )

    async def async_turn(self, direction: str):
        """Turn fan in the given direction."""
        if self._device_features & FEATURE_TURN == 0:
            return
        await self._try_command(
            "Turning the miio device failed.",
            self._device.turn,
            direction,
        )


class OperationModeFanXiaomiP30(Enum):
    """Operation mode enum for FanXiaomiP30."""

    Normal = 0
    Nature = 1


class FanStatusXiaomiP30(DeviceStatus):
    """Container for status reports for FanXiaomiP30."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Initialize."""
        self.data = data

    @property
    def power(self) -> bool:
        """Return the power state."""
        return self.data["power"]

    @property
    def fault(self) -> int:
        """Return the fault code."""
        return self.data["fault"]

    @property
    def mode(self) -> str:
        """Return the operation mode."""
        return OperationModeFanXiaomiP30(self.data["mode"]).name

    @property
    def fan_level(self) -> int:
        """Return the fan level."""
        return self.data["fan_level"]

    @property
    def fan_speed(self) -> int:
        """Return the fan speed."""
        return self.data["fan_speed"]

    @property
    def percentage(self) -> int:
        """Return the current speed as a percentage."""
        return self.data["fan_speed"]

    @property
    def horizontal_swing(self) -> bool:
        """Return the horizontal swing state."""
        return self.data["horizontal_swing"]

    @property
    def oscillate(self) -> bool:
        """Return the oscillation state."""
        return self.data["horizontal_swing"]

    @property
    def horizontal_swing_angle(self) -> int:
        """Return the horizontal swing angle."""
        return self.data["horizontal_swing_angle"]

    @property
    def angle(self) -> int:
        """Return the oscillation angle."""
        return self.data["horizontal_swing_angle"]

    @property
    def led(self) -> bool:
        """Return the LED state."""
        return self.data["led"]

    @property
    def buzzer(self) -> bool:
        """Return the buzzer state."""
        return self.data["buzzer"]

    @property
    def child_lock(self) -> bool:
        """Return the child lock state."""
        return self.data["child_lock"]

    @property
    def delay(self) -> bool:
        """Return the delay state."""
        return self.data["delay"]

    @property
    def delay_time(self) -> int:
        """Return the delay time."""
        return self.data["delay_time"]

    @property
    def delay_remain_time(self) -> int:
        """Return the remaining delay time."""
        return self.data["delay_remain_time"]


class FanXiaomiP30(MiotDevice):
    """Main class representing the Xiaomi Fan P30 (xiaomi.fan.p30)."""

    # https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:device:fan:0000A005:xiaomi-p30:1:0000D062
    mapping = {
        "power": {"siid": 2, "piid": 1},
        "fault": {"siid": 2, "piid": 2},
        "mode": {"siid": 2, "piid": 3},
        "fan_level": {"siid": 2, "piid": 4},
        "fan_speed": {"siid": 2, "piid": 5},
        "horizontal_swing": {"siid": 2, "piid": 6},
        "horizontal_swing_angle": {"siid": 2, "piid": 7},
        "led": {"siid": 5, "piid": 1},
        "buzzer": {"siid": 7, "piid": 1},
        "child_lock": {"siid": 8, "piid": 1},
        "delay": {"siid": 9, "piid": 1},
        "delay_time": {"siid": 9, "piid": 2},
        "delay_remain_time": {"siid": 9, "piid": 4},
        "turn_left": {"siid": 2, "aiid": 4},
        "turn_right": {"siid": 2, "aiid": 5},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        timeout: int = 5,
        model: str = MODEL_FAN_XIAOMI_P30,
    ):
        """Initialize."""
        super().__init__(
            ip, token, start_id, debug, lazy_discover, timeout, model=model
        )

    # backported and adapted from current master
    def get_properties_for_mapping(self, *, max_properties=15) -> list:
        """Retrieve raw properties based on mapping."""
        mapping = self._get_mapping()

        # We send property key in "did" because it's sent back via response and we can identify the property.
        properties = [
            {"did": k, **_filter_request_fields(v)}
            for k, v in mapping.items()
            if "aiid" not in v and ("access" not in v or "read" in v["access"])
        ]

        return self.get_properties(
            properties, property_getter="get_properties", max_properties=max_properties
        )

    def status(self):
        """Retrieve properties."""
        return FanStatusXiaomiP30(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def on(self):
        """Power on."""
        return self.set_property("power", True)

    def off(self):
        """Power off."""
        return self.set_property("power", False)

    def set_speed(self, speed: int):
        """Set fan speed in percent (1-100), used in direct/normal mode."""
        if speed < 1 or speed > 100:
            raise FanException(f"Invalid speed: {speed}")

        return self.set_property("fan_speed", speed)

    def set_fan_level(self, level: int):
        """Set the discrete fan level (1-4)."""
        if level < 1 or level > 4:
            raise FanException(f"Invalid fan level: {level}")

        return self.set_property("fan_level", level)

    def set_oscillate(self, oscillate: bool):
        """Set horizontal oscillation on/off."""
        return self.set_property("horizontal_swing", oscillate)

    def set_angle(self, angle: int):
        """Set the horizontal oscillation angle."""
        if angle not in [30, 60, 90, 120, 140]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(str(i) for i in [30, 60, 90, 120, 140])
            )

        return self.set_property("horizontal_swing_angle", angle)

    def set_buzzer(self, buzzer: bool):
        """Set buzzer on/off."""
        return self.set_property("buzzer", buzzer)

    def set_child_lock(self, lock: bool):
        """Set child lock on/off."""
        return self.set_property("child_lock", lock)

    def set_light(self, light: bool):
        """Set indicator LED on/off."""
        return self.set_property("led", light)

    def set_mode(self, mode: OperationModeFanXiaomiP30):
        """Set mode."""
        return self.set_property("mode", mode.value)

    def delay_off(self, minutes: int):
        """Set delay off in minutes (0-480)."""
        if minutes < 0 or minutes > 480:
            raise FanException(f"Invalid value for a delayed turn off: {minutes}")

        return self.set_property("delay_time", minutes)

    def turn(self, direction: str):
        """Turn to the given direction."""
        if direction == "left":
            return self.call_action("turn_left")
        elif direction == "right":
            return self.call_action("turn_right")
        else:
            raise FanException(
                "Unsupported direction. Supported values: "
                + ", ".join(["left", "right"])
            )


class XiaomiFanXiaomiP30(XiaomiFanP33):
    """Representation of the Xiaomi Fan P30 (xiaomi.fan.p30)."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_XIAOMI_P30
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_XIAOMI_P30
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_XIAOMI_P30)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False

        self._state_attrs.update(
            {attribute: None for attribute in self._available_attributes}
        )

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.fan_speed
            self._oscillate = state.horizontal_swing
            self._natural_mode = state.mode == OperationModeFanXiaomiP30.Nature.name
            self._state = state.power

            for preset_mode, value in FAN_PRESET_MODES_XIAOMI_P30.items():
                if preset_mode == SPEED_OFF:
                    continue
                is_natural = preset_mode.startswith("Natural")
                if state.fan_level == value and is_natural == self._natural_mode:
                    self._preset_mode = preset_mode
                    break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if preset_mode == SPEED_OFF:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        natural = preset_mode.startswith("Natural")
        await self._try_command(
            "Setting fan mode failed.",
            self._device.set_mode,
            OperationModeFanXiaomiP30.Nature
            if natural
            else OperationModeFanXiaomiP30.Normal,
        )
        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            FAN_PRESET_MODES_XIAOMI_P30[preset_mode],
        )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan speed percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )
        await self._try_command(
            "Setting fan speed percentage of the miio device failed.",
            self._device.set_speed,
            percentage,
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanXiaomiP30.Nature,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanXiaomiP30.Normal,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set LED on (brightness != 2) or off (brightness == 2)."""
        if self._device_features & FEATURE_SET_LED == 0:
            return
        await self._try_command(
            "Setting LED of the miio device failed.",
            self._device.set_light,
            brightness != 2,
        )

    async def async_turn(self, direction: str):
        """Turn fan in the given direction."""
        if self._device_features & FEATURE_TURN == 0:
            return
        await self._try_command(
            "Turning the miio device failed.",
            self._device.turn,
            direction,
        )


class OperationModeFanP70(Enum):
    """Operation mode enum for FanP70."""

    Straight = 0
    Natural = 1


class FanStatusP70(DeviceStatus):
    """Container for status reports for FanP70."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Initialize."""
        self.data = data

    @property
    def power(self) -> bool:
        """Return the power state."""
        return self.data["power"]

    @property
    def fault(self) -> int:
        """Return the fault code."""
        return self.data["fault"]

    @property
    def mode(self) -> str:
        """Return the operation mode."""
        return OperationModeFanP70(self.data["mode"]).name

    @property
    def fan_level(self) -> int:
        """Return the fan level."""
        return self.data["fan_level"]

    @property
    def fan_speed(self) -> int:
        """Return the fan speed."""
        return self.data["fan_speed"]

    @property
    def horizontal_swing(self) -> bool:
        """Return the horizontal swing state."""
        return self.data["horizontal_swing"]

    @property
    def horizontal_swing_angle(self) -> int:
        """Return the horizontal swing angle."""
        return self.data["horizontal_swing_angle"]

    @property
    def vertical_swing(self) -> bool:
        """Return the vertical swing state."""
        return self.data["vertical_swing"]

    @property
    def vertical_swing_angle(self) -> int:
        """Return the vertical swing angle."""
        return self.data["vertical_swing_angle"]

    @property
    def led(self) -> bool:
        """Return the LED state."""
        return self.data["led"]

    @property
    def buzzer(self) -> bool:
        """Return the buzzer state."""
        return self.data["buzzer"]

    @property
    def child_lock(self) -> bool:
        """Return the child lock state."""
        return self.data["child_lock"]

    @property
    def delay_time(self) -> int:
        """Return the delay time."""
        return self.data["delay_time"]


class FanP70(MiotDevice):
    """Main class representing the Xiaomi Fan P70 (xiaomi.fan.p70)."""

    # https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:device:fan:0000A005:xiaomi-p70:1:0000D062
    mapping = {
        "power": {"siid": 2, "piid": 1},
        "fault": {"siid": 2, "piid": 2},
        "mode": {"siid": 2, "piid": 3},
        "fan_level": {"siid": 2, "piid": 4},
        "fan_speed": {"siid": 2, "piid": 5},
        "horizontal_swing": {"siid": 2, "piid": 6},
        "horizontal_swing_angle": {"siid": 2, "piid": 7},
        "vertical_swing": {"siid": 2, "piid": 8},
        "vertical_swing_angle": {"siid": 2, "piid": 9},
        "led": {"siid": 5, "piid": 1},
        "buzzer": {"siid": 7, "piid": 1},
        "child_lock": {"siid": 8, "piid": 1},
        "delay_time": {"siid": 9, "piid": 2},
        "turn_left": {"siid": 2, "aiid": 4},
        "turn_right": {"siid": 2, "aiid": 5},
        "turn_up": {"siid": 2, "aiid": 6},
        "turn_down": {"siid": 2, "aiid": 7},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        timeout: int = 5,
        model: str = MODEL_FAN_P70,
    ) -> None:
        """Initialize."""
        super().__init__(
            ip, token, start_id, debug, lazy_discover, timeout, model=model
        )

    # backported and adapted from current master
    def get_properties_for_mapping(self, *, max_properties=15) -> list:
        """Retrieve raw properties based on mapping."""
        mapping = self._get_mapping()

        # We send property key in "did" because it's sent back via response and we can identify the property.
        properties = [
            {"did": k, **_filter_request_fields(v)}
            for k, v in mapping.items()
            if "aiid" not in v and ("access" not in v or "read" in v["access"])
        ]

        return self.get_properties(
            properties, property_getter="get_properties", max_properties=max_properties
        )

    def status(self):
        """Retrieve properties."""
        return FanStatusP70(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def on(self):
        """Power on."""
        return self.set_property("power", True)

    def off(self):
        """Power off."""
        return self.set_property("power", False)

    def set_speed(self, speed: int):
        """Set fan speed (1-100)."""
        if speed < 1 or speed > 100:
            raise FanException(f"Invalid speed: {speed}")
        return self.set_property("fan_speed", speed)

    def set_fan_level(self, level: int):
        """Set fan level (0-3)."""
        if level not in [0, 1, 2, 3]:
            raise FanException(f"Invalid fan level: {level}")
        return self.set_property("fan_level", level)

    def set_oscillate(self, oscillate: bool):
        """Set horizontal oscillation on/off."""
        return self.set_property("horizontal_swing", oscillate)

    def set_vertical_oscillate(self, oscillate: bool):
        """Set vertical oscillation on/off."""
        return self.set_property("vertical_swing", oscillate)

    def set_angle(self, angle: int):
        """Set horizontal oscillation angle."""
        if angle not in [30, 60, 90, 120]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(str(i) for i in [30, 60, 90, 120])
            )
        return self.set_property("horizontal_swing_angle", angle)

    def set_vertical_angle(self, angle: int):
        """Set vertical oscillation angle."""
        if angle not in [30, 60, 90, 100]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(str(i) for i in [30, 60, 90, 100])
            )
        return self.set_property("vertical_swing_angle", angle)

    def set_buzzer(self, buzzer: bool):
        """Set buzzer on/off."""
        if buzzer:
            return self.set_property("buzzer", True)
        else:
            return self.set_property("buzzer", False)

    def set_child_lock(self, lock: bool):
        """Set child lock on/off."""
        return self.set_property("child_lock", lock)

    def set_light(self, light: bool):
        """Set indicator state."""
        return self.set_property("led", light)

    def set_mode(self, mode: OperationModeFanP70):
        """Set mode."""
        return self.set_property("mode", mode.value)

    def delay_off(self, minutes: int):
        """Set delay off in minutes (0-480). 0 deactivates the timer."""
        if minutes < 0 or minutes > 480:
            raise FanException(f"Invalid value for a delayed turn off: {minutes}")
        return self.set_property("delay_time", minutes)

    def turn(self, direction: str):
        """Turn to the given direction."""
        if direction == "left":
            return self.call_action("turn_left")
        elif direction == "right":
            return self.call_action("turn_right")
        elif direction == "up":
            return self.call_action("turn_up")
        elif direction == "down":
            return self.call_action("turn_down")
        else:
            raise FanException(
                "Unsupported direction. Supported values: "
                + ", ".join(["left", "right", "up", "down"])
            )


class XiaomiFanP70(XiaomiFanP33):
    """Representation of a Xiaomi Smart Desktop Air Circulation Fan P70."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_P70
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_P70
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_P70)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._vertical_oscillate = None
        self._natural_mode = False

        self._state_attrs = {
            ATTR_MODEL: self._model,
            **{attribute: None for attribute in self._available_attributes},
        }

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
            | FanEntityFeature.DIRECTION
        )

    @property
    def current_direction(self) -> str | None:
        """Return the current direction."""
        if self._vertical_oscillate is None:
            return None
        return "forward" if self._vertical_oscillate else "reverse"

    async def async_set_direction(self, direction: str) -> None:
        """Set the fan direction."""
        if direction == "forward":
            await self.async_set_vertical_oscillation_on()
            self._vertical_oscillate = True
        else:
            await self.async_set_vertical_oscillation_off()
            self._vertical_oscillate = False
        self.async_write_ha_state()

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.fan_speed
            self._oscillate = state.horizontal_swing
            self._vertical_oscillate = state.vertical_swing
            self._natural_mode = state.mode == OperationModeFanP70.Natural.name
            self._state = state.power

            for preset_mode, value in FAN_PRESET_MODES_P70.items():
                if state.fan_level == value:
                    self._preset_mode = preset_mode
                    break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if preset_mode == SPEED_OFF:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )
        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            FAN_PRESET_MODES_P70[preset_mode],
        )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan speed percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )
        await self._try_command(
            "Setting fan speed percentage of the miio device failed.",
            self._device.set_speed,
            percentage,
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP70.Natural,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP70.Straight,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set LED on (brightness != 2) or off (brightness == 2)."""
        if self._device_features & FEATURE_SET_LED == 0:
            return
        await self._try_command(
            "Setting LED of the miio device failed.",
            self._device.set_light,
            brightness != 2,
        )

    async def async_set_vertical_oscillation_on(self):
        """Turn vertical oscillation on."""
        if self._device_features & FEATURE_SET_VERTICAL_OSCILLATION == 0:
            return
        await self._try_command(
            "Setting vertical oscillation on of the miio device failed.",
            self._device.set_vertical_oscillate,
            True,
        )

    async def async_set_vertical_oscillation_off(self):
        """Turn vertical oscillation off."""
        if self._device_features & FEATURE_SET_VERTICAL_OSCILLATION == 0:
            return
        await self._try_command(
            "Setting vertical oscillation off of the miio device failed.",
            self._device.set_vertical_oscillate,
            False,
        )

    async def async_turn(self, direction: str):
        """Turn fan in the given direction."""
        if self._device_features & FEATURE_TURN == 0:
            return
        await self._try_command(
            "Turning the miio device failed.",
            self._device.turn,
            direction,
        )


class OperationModeFan2Lite(Enum):
    """Operation mode enum for Fan2Lite."""

    Straight = 0
    Natural = 1


class FanStatus2Lite(DeviceStatus):
    """Container for status reports for Fan2Lite."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Initialize."""
        self.data = data

    @property
    def power(self) -> bool:
        """Return the power state."""
        return self.data["power"]

    @property
    def fault(self) -> int:
        """Return the fault code."""
        return self.data["fault"]

    @property
    def mode(self) -> str:
        """Return the operation mode."""
        return OperationModeFan2Lite(self.data["mode"]).name

    @property
    def fan_level(self) -> int:
        """Return the fan level."""
        return self.data["fan_level"]

    @property
    def horizontal_swing(self) -> bool:
        """Return the horizontal swing state."""
        return self.data["horizontal_swing"]

    @property
    def led(self) -> bool:
        """Return the LED state."""
        return self.data["led"]

    @property
    def buzzer(self) -> bool:
        """Return the buzzer state."""
        return self.data["buzzer"]

    @property
    def child_lock(self) -> bool:
        """Return the child lock state."""
        return self.data["child_lock"]

    @property
    def delay_time(self) -> int:
        """Return the delay time."""
        return self.data["delay_time"]


class Fan2Lite(MiotDevice):
    """Main class representing the Mi Smart Standing Fan 2 Lite (xiaomi.fan.2lite)."""

    mapping = {
        # urn:miot-spec-v2:device:fan:0000A005:xiaomi-2lite:1
        "power": {"siid": 2, "piid": 1},
        "fault": {"siid": 2, "piid": 2},
        "mode": {"siid": 2, "piid": 3},
        "fan_level": {"siid": 2, "piid": 4},
        "horizontal_swing": {"siid": 2, "piid": 6},
        "led": {"siid": 5, "piid": 1},
        "buzzer": {"siid": 7, "piid": 1},
        "child_lock": {"siid": 8, "piid": 1},
        "delay": {"siid": 9, "piid": 1},
        "delay_time": {"siid": 9, "piid": 2},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        timeout: int = 5,
        model: str = MODEL_FAN_2LITE,
    ) -> None:
        """Initialize."""
        super().__init__(
            ip, token, start_id, debug, lazy_discover, timeout, model=model
        )

    def get_properties_for_mapping(self, *, max_properties=15) -> list:
        """Retrieve raw properties based on mapping."""
        mapping = self._get_mapping()

        properties = [
            {"did": k, **_filter_request_fields(v)}
            for k, v in mapping.items()
            if "aiid" not in v and ("access" not in v or "read" in v["access"])
        ]

        return self.get_properties(
            properties, property_getter="get_properties", max_properties=max_properties
        )

    def status(self):
        """Retrieve properties."""
        return FanStatus2Lite(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def on(self):
        """Power on."""
        return self.set_property("power", True)

    def off(self):
        """Power off."""
        return self.set_property("power", False)

    def set_fan_level(self, level: int):
        """Set fan level (0-2)."""
        if level not in range(FAN_2LITE_SPEED_COUNT):
            raise FanException(f"Invalid fan level: {level}")
        return self.set_property("fan_level", level)

    def set_oscillate(self, oscillate: bool):
        """Set horizontal oscillation on/off."""
        return self.set_property("horizontal_swing", oscillate)

    def set_buzzer(self, buzzer: bool):
        """Set buzzer on/off."""
        return self.set_property("buzzer", buzzer)

    def set_child_lock(self, lock: bool):
        """Set child lock on/off."""
        return self.set_property("child_lock", lock)

    def set_light(self, light: bool):
        """Set indicator state."""
        return self.set_property("led", light)

    def set_led(self, led: bool):
        """Set indicator state through the common fan LED interface."""
        return self.set_light(led)

    def set_mode(self, mode: OperationModeFan2Lite):
        """Set mode."""
        return self.set_property("mode", mode.value)

    def delay_off(self, minutes: int):
        """Set delay off in minutes (0-480). 0 deactivates the timer."""
        if minutes < 0 or minutes > 480:
            raise FanException(f"Invalid value for a delayed turn off: {minutes}")
        if minutes == 0:
            return self.set_property("delay", False)
        self.set_property("delay_time", minutes)
        return self.set_property("delay", True)


class XiaomiFan2Lite(XiaomiFanP33):
    """Representation of a Mi Smart Standing Fan 2 Lite (xiaomi.fan.2lite)."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_2LITE
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_2LITE
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_2LITE)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False

        self._state_attrs = {
            ATTR_MODEL: self._model,
            **{attribute: None for attribute in self._available_attributes},
        }

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    @property
    def speed_count(self) -> int:
        """Return the number of speeds the fan supports."""
        return FAN_2LITE_SPEED_COUNT

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._oscillate = state.horizontal_swing
            self._natural_mode = state.mode == OperationModeFan2Lite.Natural.name
            self._state = state.power
            self._preset_mode = FAN_PRESET_MODE_SLEEP if self._natural_mode else None

            if state.fan_level is None:
                self._percentage = None
            else:
                self._percentage = ranged_value_to_percentage(
                    (1, FAN_2LITE_SPEED_COUNT), state.fan_level + 1
                )

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        level = (
            math.ceil(
                percentage_to_ranged_value((1, FAN_2LITE_SPEED_COUNT), percentage)
            )
            - 1
        )

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )
        if self._natural_mode:
            await self._try_command(
                "Setting fan mode of the miio device failed.",
                self._device.set_mode,
                OperationModeFan2Lite.Straight,
            )
        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            level,
        )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        mode = (
            OperationModeFan2Lite.Natural
            if preset_mode == FAN_PRESET_MODE_SLEEP
            else OperationModeFan2Lite.Straight
        )
        await self._try_command(
            "Setting fan mode of the miio device failed.",
            self._device.set_mode,
            mode,
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFan2Lite.Natural,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFan2Lite.Straight,
        )


OperationModeFanP85 = OperationModeFanP70


class FanStatusP85(FanStatusP70):
    """Container for status reports for FanP85."""


class FanP85(FanP70):
    """Main class representing the Xiaomi Fan P85 (xiaomi.fan.p85)."""

    mapping = {
        # urn:miot-spec-v2:device:fan:0000A005:xiaomi-p85:1:0000D062
        "power": {"siid": 2, "piid": 1},
        "fault": {"siid": 2, "piid": 2},
        "mode": {"siid": 2, "piid": 3},
        "fan_level": {"siid": 2, "piid": 4},
        "horizontal_swing": {"siid": 2, "piid": 6},
        "horizontal_swing_angle": {"siid": 2, "piid": 7},
        "led": {"siid": 5, "piid": 1},
        "buzzer": {"siid": 7, "piid": 1},
        "child_lock": {"siid": 8, "piid": 1},
        "delay": {"siid": 9, "piid": 1},
        "delay_time": {"siid": 9, "piid": 2},
        "delay_remain_time": {"siid": 9, "piid": 4},
        "fan_speed": {"siid": 11, "piid": 6},
        "toggle": {"siid": 2, "aiid": 3},
        "turn_left": {"siid": 2, "aiid": 6},
        "turn_right": {"siid": 2, "aiid": 7},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        timeout: int = 5,
        model: str = MODEL_FAN_P85,
    ):
        """Initialize."""
        super().__init__(
            ip, token, start_id, debug, lazy_discover, timeout, model=model
        )

    def status(self):
        """Retrieve properties."""
        return FanStatusP85(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def set_fan_level(self, fan_level: int):
        """Set fan level (1-4)."""
        if fan_level not in [1, 2, 3, 4]:
            raise FanException(f"Invalid fan level: {fan_level}")
        return self.set_property("fan_level", fan_level)

    def set_angle(self, angle: int):
        """Set the horizontal oscillation angle."""
        if angle not in [30, 60, 90]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(str(i) for i in [30, 60, 90])
            )
        return self.set_property("horizontal_swing_angle", angle)

    def turn(self, direction: str):
        """Turn to the given direction."""
        if direction == "left":
            return self.call_action("turn_left")
        elif direction == "right":
            return self.call_action("turn_right")
        else:
            raise FanException("Unsupported direction. Supported values: left, right")


class XiaomiFanP85(XiaomiFanP33):
    """Representation of a Xiaomi Fan P85 (Xiaomi Smart Standing Fan Pro Slim)."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_P85
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_P85
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_P85)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False

        self._state_attrs = {
            ATTR_MODEL: self._model,
            **{attribute: None for attribute in self._available_attributes},
        }

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.fan_speed
            self._oscillate = state.horizontal_swing
            self._natural_mode = state.mode == OperationModeFanP85.Natural.name
            self._state = state.power

            for preset_mode, value in FAN_PRESET_MODES_P85.items():
                if preset_mode == SPEED_OFF:
                    continue
                is_natural = preset_mode.startswith("Natural")
                if state.fan_level == value and is_natural == self._natural_mode:
                    self._preset_mode = preset_mode
                    break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if preset_mode == SPEED_OFF:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        natural = preset_mode.startswith("Natural")
        await self._try_command(
            "Setting fan mode failed.",
            self._device.set_mode,
            OperationModeFanP85.Natural if natural else OperationModeFanP85.Straight,
        )
        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            FAN_PRESET_MODES_P85[preset_mode],
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP85.Natural,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP85.Straight,
        )

    async def async_set_delay_off(self, delay_off_countdown: int) -> None:
        """Set delay off countdown."""
        await self._try_command(
            "Setting delay off miio device failed.",
            self._device.delay_off,
            delay_off_countdown,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set LED on (brightness != 2) or off (brightness == 2)."""
        if self._device_features & FEATURE_SET_LED == 0:
            return
        await self._try_command(
            "Setting LED of the miio device failed.",
            self._device.set_light,
            brightness != 2,
        )

    async def async_turn(self, direction: str):
        """Turn fan in the given direction."""
        if self._device_features & FEATURE_TURN == 0:
            return
        await self._try_command(
            "Turning the miio device failed.",
            self._device.turn,
            direction,
        )


OperationModeFanP43 = OperationModeFanP70


class FanStatusP43(FanStatusP70):
    """Container for status reports for FanP43."""


class FanP43(FanP70):
    """Main class representing the Xiaomi Fan P43 (xiaomi.fan.p43)."""

    mapping = {
        # urn:miot-spec-v2:device:fan:0000A005:xiaomi-p43:1
        "power": {"siid": 2, "piid": 1},
        "mode": {"siid": 2, "piid": 3},
        "fan_level": {"siid": 2, "piid": 2},
        "horizontal_swing": {"siid": 2, "piid": 4},
        "horizontal_swing_angle": {"siid": 2, "piid": 5},
        "led": {"siid": 4, "piid": 1},
        "buzzer": {"siid": 5, "piid": 1},
        "child_lock": {"siid": 6, "piid": 1},
        "delay": {"siid": 3, "piid": 1},
        "delay_time": {"siid": 3, "piid": 2},
        "delay_remain_time": {"siid": 3, "piid": 3},
        "fan_speed": {"siid": 2, "piid": 6},
        "toggle": {"siid": 2, "aiid": 1},
        "turn_left": {"siid": 2, "aiid": 2},
        "turn_right": {"siid": 2, "aiid": 3},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        timeout: int = 5,
        model: str = MODEL_FAN_P43,
    ) -> None:
        """Initialize."""
        super().__init__(
            ip, token, start_id, debug, lazy_discover, timeout, model=model
        )

    def status(self):
        """Retrieve properties."""
        return FanStatusP43(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def set_fan_level(self, fan_level: int):
        """Set fan level (1-4)."""
        if fan_level not in [1, 2, 3, 4]:
            raise FanException(f"Invalid fan level: {fan_level}")
        return self.set_property("fan_level", fan_level)

    def set_angle(self, angle: int):
        """Set the horizontal oscillation angle."""
        if angle not in [30, 60, 90]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(str(i) for i in [30, 60, 90])
            )
        return self.set_property("horizontal_swing_angle", angle)

    def turn(self, direction: str):
        """Turn to the given direction."""
        if direction == "left":
            return self.call_action("turn_left")
        elif direction == "right":
            return self.call_action("turn_right")
        else:
            raise FanException("Unsupported direction. Supported values: left, right")


class XiaomiFanP43(XiaomiFanP33):
    """Representation of a Xiaomi Fan P43 (Xiaomi Smart Standing Fan Pro Slim)."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_P43
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_P43
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_P43)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False

        self._state_attrs = {
            ATTR_MODEL: self._model,
            **{attribute: None for attribute in self._available_attributes},
        }

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.fan_speed
            self._oscillate = state.horizontal_swing
            self._natural_mode = state.mode == OperationModeFanP43.Natural.name
            self._state = state.power

            for preset_mode, value in FAN_PRESET_MODES_P43.items():
                if preset_mode == SPEED_OFF:
                    continue
                is_natural = preset_mode.startswith("Natural")
                if state.fan_level == value and is_natural == self._natural_mode:
                    self._preset_mode = preset_mode
                    break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if preset_mode == SPEED_OFF:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        natural = preset_mode.startswith("Natural")
        await self._try_command(
            "Setting fan mode failed.",
            self._device.set_mode,
            OperationModeFanP43.Natural if natural else OperationModeFanP43.Straight,
        )
        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            FAN_PRESET_MODES_P43[preset_mode],
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP43.Natural,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP43.Straight,
        )

    async def async_set_delay_off(self, delay_off_countdown: int) -> None:
        """Set delay off countdown."""
        await self._try_command(
            "Setting delay off miio device failed.",
            self._device.delay_off,
            delay_off_countdown,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set LED on (brightness != 2) or off (brightness == 2)."""
        if self._device_features & FEATURE_SET_LED == 0:
            return
        await self._try_command(
            "Setting LED of the miio device failed.",
            self._device.set_light,
            brightness != 2,
        )

    async def async_turn(self, direction: str):
        """Turn fan in the given direction."""
        if self._device_features & FEATURE_TURN == 0:
            return
        await self._try_command(
            "Turning the miio device failed.",
            self._device.turn,
            direction,
        )


class OperationModeFanP44(Enum):
    """Operation mode enum for FanP44 (Mijia Smart Evaporative Cooling Fan)."""

    Straight = 0
    Natural = 1
    Sleep = 2
    Cold = 3


class FaultFanP44(Enum):
    """Fault codes reported by FanP44 (Mijia Smart Evaporative Cooling Fan)."""

    NoFault = 0
    LackWater = 1
    NoConnect = 2


class FanStatusP44(DeviceStatus):
    """Container for status reports for FanP44."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Initialize."""
        self.data = data

    @property
    def power(self) -> bool:
        """Return the power state."""
        return self.data["power"]

    @property
    def fault(self) -> int:
        """Return the fault code (0=No Fault, 1=Lack Water, 2=No Connect)."""
        return self.data["fault"]

    @property
    def error_detected(self) -> bool:
        """Return True if the device reports a fault."""
        return self.data["fault"] != FaultFanP44.NoFault.value

    @property
    def water_tank_empty(self) -> bool:
        """Return True if the device reports a lack of water."""
        return self.data["fault"] == FaultFanP44.LackWater.value

    @property
    def mode(self) -> str:
        """Return the operation mode."""
        return OperationModeFanP44(self.data["mode"]).name

    @property
    def fan_level(self) -> int:
        """Return the fan level (1-4)."""
        return self.data["fan_level"]

    @property
    def horizontal_swing(self) -> bool:
        """Return the horizontal swing state."""
        return self.data["horizontal_swing"]

    @property
    def led(self) -> bool:
        """Return the LED state."""
        return self.data["led"]

    @property
    def buzzer(self) -> bool:
        """Return the buzzer state."""
        return self.data["buzzer"]

    @property
    def child_lock(self) -> bool:
        """Return the child lock state."""
        return self.data["child_lock"]

    @property
    def delay_time(self) -> int:
        """Return the delay time in minutes."""
        return self.data["delay_time"]

    @property
    def air_cooler(self) -> bool:
        """Return the evaporative water cooling state."""
        return self.data["air_cooler"]


class FanP44(MiotDevice):
    """Representing of a Mijia Smart Evaporative Cooling Fan (dmaker.fan.p44)."""

    mapping = {
        # urn:miot-spec-v2:device:fan:0000A005:dmaker-p44:1
        "power": {"siid": 2, "piid": 1},
        "fan_level": {"siid": 2, "piid": 2},
        "mode": {"siid": 2, "piid": 3},
        "horizontal_swing": {"siid": 2, "piid": 4},
        "air_cooler": {"siid": 2, "piid": 6},
        "fault": {"siid": 2, "piid": 7, "access": ["read"]},
        "led": {"siid": 4, "piid": 1},
        "buzzer": {"siid": 5, "piid": 1},
        "child_lock": {"siid": 7, "piid": 1},
        "delay_time": {"siid": 3, "piid": 1},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        timeout: int = 5,
        model: str = MODEL_FAN_P44,
    ) -> None:
        """Initialize."""
        super().__init__(
            ip, token, start_id, debug, lazy_discover, timeout, model=model
        )

    def get_properties_for_mapping(self, *, max_properties=15) -> list:
        """Retrieve raw properties."""
        mapping = self._get_mapping()

        properties = [
            {"did": k, **_filter_request_fields(v)}
            for k, v in mapping.items()
            if "aiid" not in v and ("access" not in v or "read" in v["access"])
        ]

        return self.get_properties(
            properties, property_getter="get_properties", max_properties=max_properties
        )

    def status(self):
        """Retrieve properties."""
        return FanStatusP44(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def on(self):
        """Power on."""
        return self.set_property("power", True)

    def off(self):
        """Power off."""
        return self.set_property("power", False)

    def set_fan_level(self, fan_level: int):
        """Set fan level (1-4)."""
        if fan_level not in [1, 2, 3, 4]:
            raise FanException(f"Invalid fan level: {fan_level}")
        return self.set_property("fan_level", fan_level)

    def set_oscillate(self, oscillate: bool):
        """Set horizontal oscillation on/off."""
        return self.set_property("horizontal_swing", bool(oscillate))

    def set_mode(self, mode: OperationModeFanP44):
        """Set mode."""
        return self.set_property("mode", mode.value)

    def set_child_lock(self, lock: bool):
        """Set child lock on/off."""
        return self.set_property("child_lock", bool(lock))

    def set_buzzer(self, buzzer: bool):
        """Set buzzer on/off."""
        return self.set_property("buzzer", bool(buzzer))

    def set_light(self, light: bool):
        """Set indicator state."""
        return self.set_property("led", bool(light))

    def set_air_cooler(self, air_cooler: bool):
        """Set the evaporative water cooling on/off."""
        return self.set_property("air_cooler", bool(air_cooler))

    def delay_off(self, minutes: int):
        """Set delay off in minutes (0-480). 0 deactivates the timer."""
        if minutes < 0 or minutes > 480:
            raise FanException(f"Invalid value for a delayed turn off: {minutes}")
        return self.set_property("delay_time", minutes)


class XiaomiFanP44(XiaomiFanP33):
    """Representation of the Mijia Smart Evaporative Cooling Fan (dmaker.fan.p44)."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_P44
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_P44
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_P44)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False
        self._water_tank_empty = None

        self._state_attrs = {
            ATTR_MODEL: self._model,
            **{attribute: None for attribute in self._available_attributes},
        }

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    @property
    def speed_count(self) -> int:
        """Return the number of speeds the fan supports."""
        return FAN_P44_SPEED_COUNT

    def _warn_if_water_tank_empty(self) -> None:
        """Warn about running the evaporative cooling without water."""
        if self._water_tank_empty:
            _LOGGER.warning(
                "%s reports an empty water tank. Running the "
                "evaporative cooling without water is not recommended",
                self._name,
            )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        level = math.ceil(
            percentage_to_ranged_value((1, FAN_P44_SPEED_COUNT), percentage)
        )

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        if self._preset_mode == FAN_PRESET_MODE_SLEEP:
            await self._try_command(
                "Setting fan mode of the miio device failed.",
                self._device.set_mode,
                OperationModeFanP44.Straight,
            )

        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            level,
        )

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._oscillate = state.horizontal_swing
            self._natural_mode = state.mode == OperationModeFanP44.Natural.name
            was_water_tank_empty = self._water_tank_empty
            self._water_tank_empty = state.water_tank_empty
            self._state = state.power

            if (
                state.water_tank_empty
                and not was_water_tank_empty
                and state.power
                and (state.air_cooler or state.mode == OperationModeFanP44.Cold.name)
            ):
                _LOGGER.warning(
                    "%s ran out of water while the evaporative cooling is "
                    "running. Refill the water tank or switch the mode",
                    self._name,
                )

            if state.fan_level is None:
                self._percentage = None
            else:
                self._percentage = ranged_value_to_percentage(
                    (1, FAN_P44_SPEED_COUNT), state.fan_level
                )

            if state.mode == OperationModeFanP44.Sleep.name:
                self._preset_mode = FAN_PRESET_MODE_SLEEP
            elif state.mode == OperationModeFanP44.Cold.name:
                self._preset_mode = FAN_PRESET_MODE_COLD_AIR
            else:
                self._preset_mode = None
                for preset_mode, value in FAN_PRESET_MODES_P44.items():
                    if preset_mode in (
                        SPEED_OFF,
                        FAN_PRESET_MODE_SLEEP,
                        FAN_PRESET_MODE_COLD_AIR,
                    ):
                        continue
                    is_natural = preset_mode.startswith("Natural")
                    if state.fan_level == value and is_natural == self._natural_mode:
                        self._preset_mode = preset_mode
                        break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan.

        Combines level (1..4) with Straight/Natural mode, or selects a
        standalone Sleep or Cold Air mode.
        """
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if preset_mode == SPEED_OFF:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        if preset_mode == FAN_PRESET_MODE_SLEEP:
            await self._try_command(
                "Setting fan mode failed.",
                self._device.set_mode,
                OperationModeFanP44.Sleep,
            )
            return

        if preset_mode == FAN_PRESET_MODE_COLD_AIR:
            self._warn_if_water_tank_empty()
            await self._try_command(
                "Setting fan mode failed.",
                self._device.set_mode,
                OperationModeFanP44.Cold,
            )
            return

        natural = preset_mode.startswith("Natural")
        await self._try_command(
            "Setting fan mode failed.",
            self._device.set_mode,
            OperationModeFanP44.Natural if natural else OperationModeFanP44.Straight,
        )
        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            FAN_PRESET_MODES_P44[preset_mode],
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP44.Natural,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP44.Straight,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set LED on (brightness != 2) or off (brightness == 2)."""
        if self._device_features & FEATURE_SET_LED == 0:
            return
        await self._try_command(
            "Setting LED of the miio device failed.",
            self._device.set_light,
            brightness != 2,
        )

    async def async_set_air_cooler_on(self):
        """Turn the evaporative water cooling on."""
        if self._device_features & FEATURE_SET_AIR_COOLER == 0:
            return
        self._warn_if_water_tank_empty()
        await self._try_command(
            "Setting air cooler of the miio device failed.",
            self._device.set_air_cooler,
            True,
        )

    async def async_set_air_cooler_off(self):
        """Turn the evaporative water cooling off."""
        if self._device_features & FEATURE_SET_AIR_COOLER == 0:
            return
        await self._try_command(
            "Setting air cooler of the miio device failed.",
            self._device.set_air_cooler,
            False,
        )


# Straight/Natural mode values (0/1) are identical to OperationModeFanP70.
OperationModeFanP51 = OperationModeFanP70


class FanStatusP51(FanStatusP70):
    """Container for status reports for FanP51."""


class FanP51(FanP70):
    """Main class representing the Xiaomi Fan P51 (xiaomi.fan.p51)."""

    mapping = {
        # urn:miot-spec-v2:device:fan:0000A005:xiaomi-p51:1
        "power": {"siid": 2, "piid": 1},
        "fan_level": {"siid": 2, "piid": 2},
        "mode": {"siid": 2, "piid": 3},
        "horizontal_swing": {"siid": 2, "piid": 4},
        "horizontal_swing_angle": {"siid": 2, "piid": 5},
        "fan_speed": {"siid": 2, "piid": 6},
        "led": {"siid": 5, "piid": 1},
        "buzzer": {"siid": 6, "piid": 1},
        "child_lock": {"siid": 7, "piid": 1},
        "delay": {"siid": 9, "piid": 1},
        "delay_time": {"siid": 9, "piid": 2},
        "delay_remain_time": {"siid": 9, "piid": 3},
        "turn_left": {"siid": 2, "aiid": 4},
        "turn_right": {"siid": 2, "aiid": 5},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        timeout: int = 5,
        model: str = MODEL_FAN_P51,
    ) -> None:
        """Initialize."""
        super().__init__(
            ip, token, start_id, debug, lazy_discover, timeout, model=model
        )

    def status(self):
        """Retrieve properties."""
        return FanStatusP51(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def set_fan_level(self, fan_level: int):
        """Set fan level (1-4)."""
        if fan_level not in [1, 2, 3, 4]:
            raise FanException(f"Invalid fan level: {fan_level}")
        return self.set_property("fan_level", fan_level)

    def turn(self, direction: str):
        """Turn to the given direction."""
        if direction == "left":
            return self.call_action("turn_left")
        elif direction == "right":
            return self.call_action("turn_right")
        else:
            raise FanException("Unsupported direction. Supported values: left, right")


class XiaomiFanP51(XiaomiFanP33):
    """Representation of a Xiaomi Fan P51 (Xiaomi Smart Standing Air Circulation Fan)."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_P51
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_P51
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_P51)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False

        self._state_attrs = {
            ATTR_MODEL: self._model,
            **{attribute: None for attribute in self._available_attributes},
        }

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.fan_speed
            self._oscillate = state.horizontal_swing
            self._natural_mode = state.mode == OperationModeFanP51.Natural.name
            self._state = state.power

            for preset_mode, value in FAN_PRESET_MODES_P51.items():
                if preset_mode == SPEED_OFF:
                    continue
                is_natural = preset_mode.startswith("Natural")
                if state.fan_level == value and is_natural == self._natural_mode:
                    self._preset_mode = preset_mode
                    break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if preset_mode == SPEED_OFF:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        natural = preset_mode.startswith("Natural")
        await self._try_command(
            "Setting fan mode failed.",
            self._device.set_mode,
            OperationModeFanP51.Natural if natural else OperationModeFanP51.Straight,
        )
        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            FAN_PRESET_MODES_P51[preset_mode],
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP51.Natural,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP51.Straight,
        )

    async def async_set_delay_off(self, delay_off_countdown: int) -> None:
        """Set delay off countdown."""
        await self._try_command(
            "Setting delay off miio device failed.",
            self._device.delay_off,
            delay_off_countdown,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set LED on (brightness != 2) or off (brightness == 2)."""
        if self._device_features & FEATURE_SET_LED == 0:
            return
        await self._try_command(
            "Setting LED of the miio device failed.",
            self._device.set_light,
            brightness != 2,
        )

    async def async_turn(self, direction: str):
        """Turn fan in the given direction."""
        if self._device_features & FEATURE_TURN == 0:
            return
        await self._try_command(
            "Turning the miio device failed.",
            self._device.turn,
            direction,
        )


class OperationModeFanSS310(Enum):
    """Operation mode enum for FanSS310."""

    Normal = 0
    Sleep = 1


class FanStatusSS310(DeviceStatus):
    """Container for status reports for FanSS310."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Initialize."""
        self.data = data

    @property
    def power(self) -> bool:
        """Return the power state."""
        return self.data["power"]

    @property
    def mode(self) -> str:
        """Return the operation mode."""
        return OperationModeFanSS310(self.data["mode"]).name

    @property
    def fan_level(self) -> int:
        """Return the fan level (one of 1, 25, 50, 75, 100)."""
        return self.data["fan_level"]

    @property
    def horizontal_swing(self) -> bool:
        """Return the horizontal swing state."""
        return self.data["horizontal_swing"]

    @property
    def vertical_swing(self) -> bool:
        """Return the vertical swing state."""
        return self.data["vertical_swing"]


class FanSS310(MiotDevice):
    """Main class representing the Rosou SS310 Ventilator (leshow.fan.ss310)."""

    mapping = {
        # urn:miot-spec-v2:device:fan:0000A005:leshow-ss310:1
        "power": {"siid": 2, "piid": 1},
        "fan_level": {"siid": 2, "piid": 2},
        "mode": {"siid": 2, "piid": 3},
        "horizontal_swing": {"siid": 2, "piid": 4},
        "vertical_swing": {"siid": 2, "piid": 5},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        timeout: int = 5,
        model: str = MODEL_FAN_LESHOW_SS310,
    ) -> None:
        """Initialize."""
        super().__init__(
            ip, token, start_id, debug, lazy_discover, timeout, model=model
        )

    # backported and adapted from current master
    def get_properties_for_mapping(self, *, max_properties=15) -> list:
        """Retrieve raw properties based on mapping."""
        mapping = self._get_mapping()

        # We send property key in "did" because it's sent back via response and we can identify the property.
        properties = [
            {"did": k, **_filter_request_fields(v)}
            for k, v in mapping.items()
            if "aiid" not in v and ("access" not in v or "read" in v["access"])
        ]

        return self.get_properties(
            properties, property_getter="get_properties", max_properties=max_properties
        )

    def status(self):
        """Retrieve properties."""
        return FanStatusSS310(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def on(self):
        """Power on."""
        return self.set_property("power", True)

    def off(self):
        """Power off."""
        return self.set_property("power", False)

    def set_fan_level(self, level: int):
        """Set fan level. Only 1, 25, 50, 75 or 100 are valid."""
        if level not in (1, 25, 50, 75, 100):
            raise FanException(f"Invalid fan level: {level}")
        return self.set_property("fan_level", level)

    def set_mode(self, mode: OperationModeFanSS310):
        """Set mode."""
        return self.set_property("mode", mode.value)

    def set_horizontal_oscillation(self, oscillate: bool):
        """Set horizontal oscillation on/off."""
        return self.set_property("horizontal_swing", oscillate)

    def set_vertical_oscillation(self, oscillate: bool):
        """Set vertical oscillation on/off."""
        return self.set_property("vertical_swing", oscillate)


class XiaomiFanLeshowSS310(XiaomiGenericDevice):
    """Representation of a Rosou SS310 Ventilator (leshow.fan.ss310)."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_LESHOW_SS310
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_LESHOW_SS310
        self._preset_modes = [FAN_PRESET_MODE_SLEEP]
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._current_level = None
        self._sleep_mode = False
        self._oscillate = None
        self._vertical_oscillate = None

        self._state_attrs.update(
            {attribute: None for attribute in self._available_attributes}
        )

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._oscillate = state.horizontal_swing
            self._vertical_oscillate = state.vertical_swing
            self._sleep_mode = state.mode == OperationModeFanSS310.Sleep.name
            self._state = state.power

            self._current_level = None
            for level_name, value in FAN_LEVELS_SS310.items():
                if state.fan_level == value:
                    self._current_level = level_name
                    break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    @property
    def percentage(self) -> int | None:
        """Return the current speed percentage."""
        if self._current_level not in FAN_SPEEDS_SS310:
            return None
        return ordered_list_item_to_percentage(FAN_SPEEDS_SS310, self._current_level)

    @property
    def speed_count(self) -> int:
        """Return the number of speeds the fan supports."""
        return len(FAN_SPEEDS_SS310)

    @property
    def preset_modes(self):
        """Return the list of available preset modes."""
        return self._preset_modes

    @property
    def preset_mode(self):
        """Return the current preset mode."""
        if self._state and self._sleep_mode:
            return FAN_PRESET_MODE_SLEEP
        return None

    @property
    def oscillating(self):
        """Return the oscillation state."""
        return self._oscillate

    async def async_oscillate(self, oscillating: bool) -> None:
        """Set (horizontal) oscillation."""
        await self._try_command(
            "Setting oscillate of the miio device failed.",
            self._device.set_horizontal_oscillation,
            oscillating,
        )

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        _LOGGER.debug("Setting the fan speed percentage to: %s", percentage)

        if percentage == 0:
            await self.async_turn_off()
            return

        level_name = percentage_to_ordered_list_item(FAN_SPEEDS_SS310, percentage)

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        if self._sleep_mode:
            await self._try_command(
                "Setting fan mode of the miio device failed.",
                self._device.set_mode,
                OperationModeFanSS310.Normal,
            )

        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            FAN_LEVELS_SS310[level_name],
        )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        mode = (
            OperationModeFanSS310.Sleep
            if preset_mode == FAN_PRESET_MODE_SLEEP
            else OperationModeFanSS310.Normal
        )
        await self._try_command(
            "Setting fan mode of the miio device failed.",
            self._device.set_mode,
            mode,
        )

    async def async_set_vertical_oscillation_on(self):
        """Turn vertical oscillation on."""
        if self._device_features & FEATURE_SET_VERTICAL_OSCILLATION == 0:
            return
        await self._try_command(
            "Setting vertical oscillation on of the miio device failed.",
            self._device.set_vertical_oscillation,
            True,
        )

    async def async_set_vertical_oscillation_off(self):
        """Turn vertical oscillation off."""
        if self._device_features & FEATURE_SET_VERTICAL_OSCILLATION == 0:
            return
        await self._try_command(
            "Setting vertical oscillation off of the miio device failed.",
            self._device.set_vertical_oscillation,
            False,
        )


class OperationModeFanP28(Enum):
    """Operation mode enum for FanP28."""

    Straight = 0
    Natural = 1
    Smart = 2
    Sleep = 3


class FanStatusP28(DeviceStatus):
    """Container for status reports for FanP28."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Initialize."""
        self.data = data

    @property
    def power(self) -> bool:
        """Return the power state."""
        return self.data["power"]

    @property
    def mode(self) -> str:
        """Return the operation mode."""
        return OperationModeFanP28(self.data["mode"]).name

    @property
    def fan_level(self) -> int:
        """Return the discrete fan level (1-4)."""
        return self.data["fan_level"]

    @property
    def speed(self) -> int:
        """Return the continuous fan speed (1-100, dm-service speed-level)."""
        return self.data["speed"]

    @property
    def horizontal_swing(self) -> bool:
        """Return the horizontal swing state."""
        return self.data["horizontal_swing"]

    @property
    def horizontal_swing_angle(self) -> int:
        """Return the horizontal swing angle."""
        return self.data["horizontal_swing_angle"]

    @property
    def vertical_swing(self) -> bool:
        """Return the vertical swing state."""
        return self.data["vertical_swing"]

    @property
    def vertical_swing_angle(self) -> int:
        """Return the vertical swing angle."""
        return self.data["vertical_swing_angle"]

    @property
    def led(self) -> bool:
        """Return the LED state."""
        return self.data["led"]

    @property
    def buzzer(self) -> bool:
        """Return the buzzer state."""
        return self.data["buzzer"]

    @property
    def child_lock(self) -> bool:
        """Return the child lock state."""
        return self.data["child_lock"]

    @property
    def delay_time(self) -> int:
        """Return the delay time in minutes."""
        return self.data["delay_time"]

    @property
    def temperature(self) -> Any:
        """Return the temperature in degrees Celsius."""
        return self.data["temperature"]

    @property
    def humidity(self) -> Any:
        """Return the relative humidity in percent."""
        return self.data["humidity"]


class FanP28(MiotDevice):
    """Main class representing the Xiaomi/Mijia Fan P28 (dmaker.fan.p28)."""

    mapping = {
        # urn:miot-spec-v2:device:fan:0000A005:dmaker-p28:1
        "power": {"siid": 2, "piid": 1},
        "fan_level": {"siid": 2, "piid": 2},
        "mode": {"siid": 2, "piid": 3},
        "horizontal_swing": {"siid": 2, "piid": 4},
        "horizontal_swing_angle": {"siid": 2, "piid": 5},
        "vertical_swing": {"siid": 2, "piid": 7},
        "vertical_swing_angle": {"siid": 2, "piid": 8},
        "led": {"siid": 4, "piid": 1},
        "buzzer": {"siid": 5, "piid": 1},
        "child_lock": {"siid": 7, "piid": 1},
        "delay_time": {"siid": 3, "piid": 1},
        # Vendor dm-service: continuous 1-100 speed. This, not fan_level,
        # backs Home Assistant's percentage control.
        "speed": {"siid": 8, "piid": 1},
        "temperature": {"siid": 9, "piid": 1},
        "humidity": {"siid": 9, "piid": 2},
    }

    def __init__(
        self,
        ip: str | None = None,
        token: str | None = None,
        start_id: int = 0,
        debug: int = 0,
        lazy_discover: bool = True,
        timeout: int = 5,
        model: str = MODEL_FAN_P28,
    ) -> None:
        """Initialize."""
        super().__init__(
            ip, token, start_id, debug, lazy_discover, timeout, model=model
        )

    # backported and adapted from current master
    def get_properties_for_mapping(self, *, max_properties=15) -> list:
        """Retrieve raw properties based on mapping."""
        mapping = self._get_mapping()

        # We send property key in "did" because it's sent back via response and we can identify the property.
        properties = [
            {"did": k, **_filter_request_fields(v)}
            for k, v in mapping.items()
            if "aiid" not in v and ("access" not in v or "read" in v["access"])
        ]

        return self.get_properties(
            properties, property_getter="get_properties", max_properties=max_properties
        )

    def status(self):
        """Retrieve properties."""
        return FanStatusP28(
            {
                prop["did"]: prop["value"] if prop["code"] == 0 else None
                for prop in self.get_properties_for_mapping()
            }
        )

    def on(self):
        """Power on."""
        return self.set_property("power", True)

    def off(self):
        """Power off."""
        return self.set_property("power", False)

    def set_speed(self, speed: int):
        """Set the continuous fan speed (1-100, dm-service speed-level)."""
        if speed < 1 or speed > 100:
            raise FanException(f"Invalid speed: {speed}")
        return self.set_property("speed", speed)

    def set_fan_level(self, level: int):
        """Set the discrete fan level (1-4)."""
        if level not in [1, 2, 3, 4]:
            raise FanException(f"Invalid fan level: {level}")
        return self.set_property("fan_level", level)

    def set_oscillate(self, oscillate: bool):
        """Set horizontal oscillation on/off."""
        return self.set_property("horizontal_swing", oscillate)

    def set_angle(self, angle: int):
        """Set the horizontal oscillation angle."""
        if angle not in [30, 60, 90, 120, 150]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(str(i) for i in [30, 60, 90, 120, 150])
            )
        return self.set_property("horizontal_swing_angle", angle)

    def set_vertical_oscillate(self, oscillate: bool):
        """Set vertical oscillation on/off."""
        return self.set_property("vertical_swing", oscillate)

    def set_vertical_angle(self, angle: int):
        """Set the vertical oscillation angle."""
        if angle not in [30, 60, 90]:
            raise FanException(
                "Unsupported angle. Supported values: "
                + ", ".join(str(i) for i in [30, 60, 90])
            )
        return self.set_property("vertical_swing_angle", angle)

    def set_buzzer(self, buzzer: bool):
        """Set buzzer on/off."""
        if buzzer:
            return self.set_property("buzzer", True)
        else:
            return self.set_property("buzzer", False)

    def set_child_lock(self, lock: bool):
        """Set child lock on/off."""
        return self.set_property("child_lock", lock)

    def set_light(self, light: bool):
        """Set indicator state."""
        return self.set_property("led", light)

    def set_mode(self, mode: OperationModeFanP28):
        """Set mode."""
        return self.set_property("mode", mode.value)

    def delay_off(self, minutes: int):
        """Set delay off in minutes (0-720)."""
        if minutes < 0 or minutes > 720:
            raise FanException(f"Invalid value for a delayed turn off: {minutes}")
        return self.set_property("delay_time", minutes)


class XiaomiFanP28(XiaomiFanP33):
    """Representation of a Xiaomi/Mijia Fan P28 (dmaker.fan.p28)."""

    def __init__(self, name, device, model, unique_id, retries, preset_modes_override):
        """Initialize the fan entity."""
        super().__init__(name, device, model, unique_id, retries, preset_modes_override)

        self._device_features = FEATURE_FLAGS_FAN_P28
        self._available_attributes = AVAILABLE_ATTRIBUTES_FAN_P28
        self._percentage = None
        self._preset_modes = list(FAN_PRESET_MODES_P28)
        if preset_modes_override is not None:
            self._preset_modes = preset_modes_override

        self._preset_mode = None
        self._oscillate = None
        self._natural_mode = False

        self._state_attrs = {
            ATTR_MODEL: self._model,
            **{attribute: None for attribute in self._available_attributes},
        }

    @property
    def supported_features(self) -> int:
        """Return supported features."""
        return (
            FanEntityFeature.OSCILLATE
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.TURN_ON
        )

    async def async_update(self):
        """Fetch state from the device."""
        if self._skip_update:
            self._skip_update = False
            return

        try:
            state = await self.hass.async_add_executor_job(self._device.status)
            _LOGGER.debug("Got new state: %s", state)

            self._available = True
            self._percentage = state.speed
            self._oscillate = state.horizontal_swing
            self._natural_mode = state.mode == OperationModeFanP28.Natural.name
            self._state = state.power

            if state.mode == OperationModeFanP28.Sleep.name:
                self._preset_mode = FAN_PRESET_MODE_SLEEP
            else:
                self._preset_mode = None
                for preset_mode, value in FAN_PRESET_MODES_P28.items():
                    if preset_mode in (SPEED_OFF, FAN_PRESET_MODE_SLEEP):
                        continue
                    is_natural = preset_mode.startswith("Natural")
                    if state.fan_level == value and is_natural == self._natural_mode:
                        self._preset_mode = preset_mode
                        break

            self._state_attrs.update(
                {
                    key: self._extract_value_from_attribute(state, value)
                    for key, value in self._available_attributes.items()
                    if hasattr(state, value)
                }
            )
            self._retry = 0

        except DeviceException as ex:
            self._retry = self._retry + 1
            if self._retry < self._retries:
                _LOGGER.info(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )
            else:
                self._available = False
                _LOGGER.error(
                    "%s Got exception while fetching the state: %s , _retry=%s",
                    self.__class__.__name__,
                    ex,
                    self._retry,
                )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode of the fan."""
        _LOGGER.debug("Setting the preset mode to: %s", preset_mode)

        if preset_mode == SPEED_OFF:
            await self.async_turn_off()
            return

        if not self._state:
            await self._try_command(
                "Turning the miio device on failed.", self._device.on
            )

        if preset_mode == FAN_PRESET_MODE_SLEEP:
            await self._try_command(
                "Setting fan mode failed.",
                self._device.set_mode,
                OperationModeFanP28.Sleep,
            )
            return

        natural = preset_mode.startswith("Natural")
        await self._try_command(
            "Setting fan mode failed.",
            self._device.set_mode,
            OperationModeFanP28.Natural if natural else OperationModeFanP28.Straight,
        )
        await self._try_command(
            "Setting fan level of the miio device failed.",
            self._device.set_fan_level,
            FAN_PRESET_MODES_P28[preset_mode],
        )

    async def async_set_natural_mode_on(self):
        """Turn the natural mode on."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP28.Natural,
        )

    async def async_set_natural_mode_off(self):
        """Turn the natural mode off."""
        if self._device_features & FEATURE_SET_NATURAL_MODE == 0:
            return
        await self._try_command(
            "Setting fan natural mode of the miio device failed.",
            self._device.set_mode,
            OperationModeFanP28.Straight,
        )

    async def async_set_delay_off(self, delay_off_countdown: int) -> None:
        """Set delay off countdown."""
        await self._try_command(
            "Setting delay off miio device failed.",
            self._device.delay_off,
            delay_off_countdown,
        )

    async def async_set_led_brightness(self, brightness: int = 2):
        """Set LED on (brightness != 2) or off (brightness == 2)."""
        if self._device_features & FEATURE_SET_LED == 0:
            return
        await self._try_command(
            "Setting LED of the miio device failed.",
            self._device.set_light,
            brightness != 2,
        )

    async def async_set_vertical_oscillation_on(self):
        """Turn vertical oscillation on."""
        if self._device_features & FEATURE_SET_VERTICAL_OSCILLATION == 0:
            return
        await self._try_command(
            "Setting vertical oscillation on of the miio device failed.",
            self._device.set_vertical_oscillate,
            True,
        )

    async def async_set_vertical_oscillation_off(self):
        """Turn vertical oscillation off."""
        if self._device_features & FEATURE_SET_VERTICAL_OSCILLATION == 0:
            return
        await self._try_command(
            "Setting vertical oscillation off of the miio device failed.",
            self._device.set_vertical_oscillate,
            False,
        )
