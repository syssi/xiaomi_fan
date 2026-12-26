"""Constants of the Xiaomi Mi Smart Pedestal Fan integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "xiaomi_miio_fan"

DEFAULT_NAME: Final = "Xiaomi Miio Fan"
DEFAULT_RETRIES: Final = 20
DEFAULT_SCAN_INTERVAL: Final = timedelta(seconds=30)

CONF_MODEL: Final = "model"
CONF_MAC: Final = "mac"
CONF_RETRIES: Final = "retries"
CONF_PRESET_MODES_OVERRIDE: Final = "preset_modes_override"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_CLOUD_DID: Final = "did"

MODEL_FAN_V2: Final = "zhimi.fan.v2"
MODEL_FAN_V3: Final = "zhimi.fan.v3"
MODEL_FAN_SA1: Final = "zhimi.fan.sa1"
MODEL_FAN_ZA1: Final = "zhimi.fan.za1"
MODEL_FAN_ZA3: Final = "zhimi.fan.za3"
MODEL_FAN_ZA4: Final = "zhimi.fan.za4"
MODEL_FAN_ZA5: Final = "zhimi.fan.za5"
MODEL_FAN_P5: Final = "dmaker.fan.p5"
MODEL_FAN_P8: Final = "dmaker.fan.p8"
MODEL_FAN_P9: Final = "dmaker.fan.p9"
MODEL_FAN_P10: Final = "dmaker.fan.p10"
MODEL_FAN_P11: Final = "dmaker.fan.p11"
MODEL_FAN_P15: Final = "dmaker.fan.p15"
MODEL_FAN_P18: Final = "dmaker.fan.p18"
MODEL_FAN_P30: Final = "dmaker.fan.p30"
MODEL_FAN_P33: Final = "dmaker.fan.p33"
MODEL_FAN_P39: Final = "dmaker.fan.p39"
MODEL_FAN_P45: Final = "xiaomi.fan.p45"
MODEL_FAN_XIAOMI_P30: Final = "xiaomi.fan.p30"
MODEL_FAN_P76: Final = "xiaomi.fan.p76"
MODEL_FAN_P70: Final = "xiaomi.fan.p70"
MODEL_FAN_P85: Final = "xiaomi.fan.p85"
MODEL_FAN_P43: Final = "xiaomi.fan.p43"
MODEL_FAN_P44: Final = "dmaker.fan.p44"
MODEL_FAN_P51: Final = "xiaomi.fan.p51"
MODEL_FAN_P28: Final = "dmaker.fan.p28"
MODEL_FAN_2LITE: Final = "xiaomi.fan.2lite"
MODEL_FAN_LESHOW_SS4: Final = "leshow.fan.ss4"
MODEL_FAN_LESHOW_SS310: Final = "leshow.fan.ss310"
MODEL_FAN_1C: Final = "dmaker.fan.1c"

# Human readable names, used for the device registry and the model selection.
MODEL_NAMES: Final[dict[str, str]] = {
    MODEL_FAN_V2: "Pedestal Fan V2",
    MODEL_FAN_V3: "Pedestal Fan V3",
    MODEL_FAN_SA1: "Pedestal Fan SA1",
    MODEL_FAN_ZA1: "Pedestal Fan ZA1",
    MODEL_FAN_ZA3: "Pedestal Fan ZA3",
    MODEL_FAN_ZA4: "Pedestal Fan ZA4",
    MODEL_FAN_ZA5: "Smartmi Standing Fan 3",
    MODEL_FAN_P5: "Pedestal Fan P5",
    MODEL_FAN_P8: "Pedestal Fan P8",
    MODEL_FAN_P9: "Pedestal Fan P9",
    MODEL_FAN_P10: "Pedestal Fan P10",
    MODEL_FAN_P11: "Mijia Pedestal Fan",
    MODEL_FAN_P15: "Pedestal Fan P15",
    MODEL_FAN_P18: "Mi Smart Standing Fan 2",
    MODEL_FAN_P30: "Mi Smart Standing Fan 2 (P30)",
    MODEL_FAN_P33: "Mi Smart Standing Fan Pro 2",
    MODEL_FAN_P39: "Smart Tower Fan",
    MODEL_FAN_P45: "Xiaomi Smart Tower Fan 2",
    MODEL_FAN_XIAOMI_P30: "Xiaomi Smart Standing Fan 2 (P30)",
    MODEL_FAN_P76: "Xiaomi Smart Standing Air Circulation Fan",
    MODEL_FAN_P70: "Smart Desktop Air Circulation Fan",
    MODEL_FAN_P85: "Xiaomi Smart Standing Fan Pro Slim",
    MODEL_FAN_P43: "Xiaomi Smart Standing Fan Pro Slim 2",
    MODEL_FAN_P44: "Mijia Smart Evaporative Cooling Fan",
    MODEL_FAN_P51: "Xiaomi Smart Standing Air Circulation Fan (P51)",
    MODEL_FAN_P28: "Pedestal Fan P28",
    MODEL_FAN_2LITE: "Mi Smart Standing Fan 2 Lite",
    MODEL_FAN_LESHOW_SS4: "Rosou SS4 Ventilator",
    MODEL_FAN_LESHOW_SS310: "Leshow SS310",
    MODEL_FAN_1C: "Mi Smart Standing Fan 1C",
}

SUPPORTED_MODELS: Final[list[str]] = list(MODEL_NAMES)

# Models whose delay-off countdown is reported and set in seconds by the
# device library. All other models use minutes.
MODELS_DELAY_OFF_IN_SECONDS: Final = {
    MODEL_FAN_V2,
    MODEL_FAN_V3,
    MODEL_FAN_SA1,
    MODEL_FAN_ZA1,
    MODEL_FAN_ZA3,
    MODEL_FAN_ZA4,
    MODEL_FAN_ZA5,
}

# Highest delay-off value (minutes) accepted by the device.
DELAY_OFF_MAX_MINUTES: Final[dict[str, int]] = {
    MODEL_FAN_ZA5: 600,
    MODEL_FAN_P28: 720,
}
DEFAULT_DELAY_OFF_MAX_MINUTES: Final = 480

# Discrete oscillation angles accepted by the device library of each model.
OSCILLATION_ANGLES: Final[dict[str, list[int]]] = {
    MODEL_FAN_P5: [30, 60, 90, 120, 140],
    MODEL_FAN_P9: [30, 60, 90, 120, 150],
    MODEL_FAN_P10: [30, 60, 90, 120, 140],
    MODEL_FAN_P18: [30, 60, 90, 120, 140],
    MODEL_FAN_P30: [30, 60, 90, 120, 140],
    MODEL_FAN_P11: [30, 60, 90, 120, 140],
    MODEL_FAN_P15: [30, 60, 90, 120, 140],
    MODEL_FAN_ZA5: [30, 60, 90, 120],
    MODEL_FAN_P33: [30, 60, 90, 120, 140],
    MODEL_FAN_P39: [30, 60, 90, 120, 140],
    MODEL_FAN_P45: [30, 60, 90, 120, 150],
    MODEL_FAN_XIAOMI_P30: [30, 60, 90, 120, 140],
    MODEL_FAN_P76: [30, 60, 90, 120],
    MODEL_FAN_P70: [30, 60, 90, 120],
    MODEL_FAN_P85: [30, 60, 90],
    MODEL_FAN_P43: [30, 60, 90],
    MODEL_FAN_P51: [30, 60, 90, 120],
    MODEL_FAN_P28: [30, 60, 90, 120, 150],
}

# Models accepting any oscillation angle within a range (min, max).
OSCILLATION_ANGLE_RANGES: Final[dict[str, tuple[int, int]]] = {
    MODEL_FAN_V2: (1, 120),
    MODEL_FAN_V3: (1, 120),
    MODEL_FAN_SA1: (1, 120),
    MODEL_FAN_ZA1: (1, 120),
    MODEL_FAN_ZA3: (1, 120),
    MODEL_FAN_ZA4: (1, 120),
}

VERTICAL_OSCILLATION_ANGLES: Final[dict[str, list[int]]] = {
    MODEL_FAN_P76: [30, 60, 90, 100],
    MODEL_FAN_P70: [30, 60, 90, 100],
    MODEL_FAN_P28: [30, 60, 90],
}

# Models which can additionally be turned up and down by a step.
MODELS_TURN_VERTICAL: Final = {MODEL_FAN_P76, MODEL_FAN_P70}

# Xiaomi cloud regions ("servers") searched for devices.
CLOUD_SERVERS: Final = ["de", "cn", "us", "ru", "tw", "sg", "in", "i2"]
