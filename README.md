# Xiaomi Mi Smart Pedestal Fan

[![Hassfest](https://github.com/syssi/xiaomi_fan/actions/workflows/hassfest.yaml/badge.svg?branch=develop)](https://github.com/syssi/xiaomi_fan/actions/workflows/hassfest.yaml)
[![HACS](https://github.com/syssi/xiaomi_fan/actions/workflows/hacs.yaml/badge.svg?branch=develop)](https://github.com/syssi/xiaomi_fan/actions/workflows/hacs.yaml)
![GitHub stars](https://img.shields.io/github/stars/syssi/xiaomi_fan)
![GitHub forks](https://img.shields.io/github/forks/syssi/xiaomi_fan)
![GitHub watchers](https://img.shields.io/github/watchers/syssi/xiaomi_fan)
[!["Buy Me A Coffee"](https://img.shields.io/badge/buy%20me%20a%20coffee-donate-yellow.svg)](https://www.buymeacoffee.com/syssi)

This is a custom component for home assistant to integrate the Xiaomi Mi Smart Fan.

To retrieve the API token for your device, use the [Xiaomi Cloud Tokens Extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor).

Credits: Thanks to [Rytilahti](https://github.com/rytilahti/python-miio) for all the work.

## Supported devices

| Name                        | Model                  | Model no. | Specs |
| ----------------------------| ---------------------- | --------- | ----- |
| Pedestal Fan Fan V2         | zhimi.fan.v2           | | |
| Pedestal Fan Fan V3         | zhimi.fan.v3           | | |
| Pedestal Fan Fan SA1        | zhimi.fan.sa1          | | |
| Pedestal Fan Fan ZA1        | zhimi.fan.za1          | | |
| Pedestal Fan Fan ZA3        | zhimi.fan.za3          | | |
| Pedestal Fan Fan ZA4        | zhimi.fan.za4          | ZLBPLDS04ZM | |
| Smartmi Standing Fan 3      | zhimi.fan.za5          | | |
| Pedestal Fan Fan 1C         | dmaker.fan.1c          | | |
| Pedestal Fan Fan P5         | dmaker.fan.p5          | | |
| Pedestal Fan Fan P8         | dmaker.fan.p8          | | |
| Pedestal Fan Fan P9         | dmaker.fan.p9          | | |
| Pedestal Fan Fan P10        | dmaker.fan.p10         | | |
| Mijia Pedestal Fan          | dmaker.fan.p11         | BPLDS03DM  | 2800mAh, 24W, <=58dB  |
| Smart Standing Fan 2 Pro    | dmaker.fan.p33         | BPLDS03DM  | 2800mAh, 24W, <=58dB  |
| Pedestal Fan Fan P15        | dmaker.fan.p15         | | |
| Mi Smart Standing Fan 2 P18 | dmaker.fan.p18         | BPLDS02DM  | AC, 15W, 30.2-55.8dB  |
| Mi Smart Standing Fan 2 P30 | dmaker.fan.p30         | BPLDS02DM  | AC, 15W, 30.2-55.8dB  |
| Rosou SS4 Ventilator        | leshow.fan.ss4         | | |
| Xiaomi Smart Tower Fan      | dmaker.fan.p39         | BPTS01DM | 22W, <=63dB |
| Xiaomi Smart Standing Air Circulation Fan | xiaomi.fan.p76 | JLLDS01XY | - |
| Xiaomi Smart Desktop Air Circulation Fan  | xiaomi.fan.p70 | - | - |
| Mi Smart Standing Fan 2 Lite              | xiaomi.fan.2lite | - | - |
| Xiaomi Smart Standing Fan Pro Slim        | xiaomi.fan.p85 | - | - |
| Xiaomi Smart Standing Fan Pro Slim 2       | xiaomi.fan.p43 | - | - |
| Mijia Smart Evaporative Cooling Fan | dmaker.fan.p44 | - | - |
| Xiaomi Smart Standing Air Circulation Fan / Mijia Circulation Fan | xiaomi.fan.p51 | - | - |
| Rosou SS310 Ventilator | leshow.fan.ss310 | - | - |
| Mijia Fan | dmaker.fan.p28 | - | - |


## Features

### Pedestal Fan

* Power (on, off)
* Preset modes (Level 1, Level 2, Level 3, Level 4)
* Speed percentage (0...100)
* Oscillate (on, off)
* Oscillation angle (30, 60, 90, 120, 140, 150)
* Natural mode (on, off)
* Rotate by 5 degrees (left, right)
* Child lock (on, off)
* LED brightness (bright, dim, off)
* Attributes
  - model
  - temperature (zhimi.fan.v2 and v3 only)
  - humidity (zhimi.fan.v2 and v3 only)
  - led_brightness
  - buzzer
  - child_lock
  - natural_level
  - oscillate
  - delay_off_countdown
  - speed
  - direct_speed
  - natural_speed
  - angle
  - use_time
  - ac_power
  - battery (zhimi.fan.v2 and v3 only)
  - battery_charge (zhimi.fan.v2 & v3 only)
  - button_pressed (zhimi.fan.v2 & v3 only)
  - led (zhimi.fan.v2 only)
  - battery_state (zhimi.fan.v2 only)
  - anion (zhimi.fan.za5 only)


### Rosou SS4 Ventilator (leshow.fan.ss4)

* Power (on, off)
* Operation modes (manual, sleep, strong, natural)
* Preset modes (Level 1, Level 2, Level 3, Level 4)
* Speed percentage (0...100)
* Oscillate (on, off)
* Buzzer (on, off)
* Delayed turn off (minutes)

* Attributes
  - `model`
  - `mode`
  - `speed`
  - `buzzer`
  - `oscillate`
  - `delay_off_countdown`
  - `error_detected`


## Install

You can install this custom component via [HACS](https://hacs.xyz/). Search for 'Xiaomi Mi Smart Pedestal Fan Integration' at the integration page of HACS. Alternatively, you can install it manually by copying the `custom_components` folder to your Home Assistant configuration folder.

After installation, restart Home Assistant. The integration can then be configured via the UI (Settings → Integrations → Add Integration → search for "Xiaomi Mi Smart Pedestal Fan").

## Setup

### UI (recommended)

1. Go to **Settings → Integrations → Add Integration** and search for **Xiaomi Mi Smart Pedestal Fan**.
2. Enter your fan's **IP address** and **token**.
   - To retrieve the token, use the [Xiaomi Cloud Tokens Extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor).
3. Optionally provide a **name** and select the **model** (leave empty for auto-detection).
4. After setup, open the integration options to adjust **retries** and **preset mode overrides**.

Each fan is registered as a device in Home Assistant. If the IP address or token changes (e.g. after the fan was reset or re-paired in the Mi Home app), use **Reconfigure** in the menu of the integration entry. Home Assistant 2024.12 or newer is required.

### YAML (legacy)

YAML configuration is deprecated. On startup each YAML fan is imported into a UI config entry, preserving the existing entity ID where possible. A repair issue asks you to remove the YAML entry afterwards. If the fan is not reachable during the import, it keeps running from YAML and the import is retried on the next restart.

```yaml
# configuration.yaml

fan:
  - platform: xiaomi_miio_fan
    name: Xiaomi Smart Fan
    host: 192.168.130.71
    token: b7c4a758c251955d2c24b1d9e41ce47d
```

Configuration variables:
- **host** (*Required*): The IP of your fan.
- **token** (*Required*): The API token of your fan. Use the [Xiaomi Cloud Tokens Extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor) to retrieve it.
- **name** (*Optional*): The name of your fan.
- **model** (*Optional*): The model of your device. This setting can be used to bypass the device model detection and is recommended if your device isn't always available.
- **preset_modes_override** (*Optional*): Overrides the list of preset modes. Can be used to suppress the preset mode switches at homekit by passing an empty list (`preset_modes_override: []`).

## Platform services

#### Service `fan.set_percentage`

Set the fan speed percentage.

| Service data attribute    | Optional | Description                                                                |
|---------------------------|----------|----------------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific fan entity. Else targets all.                       |
| `percentage`              |       no | Percentage speed setting. Valid values are between 0 and 100.              |

#### Service `fan.set_preset_mode`

Set a preset mode.

| Service data attribute    | Optional | Description                                                                  |
|---------------------------|----------|------------------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific fan entity. Else targets all.                         |
| `preset_mode`             |       no | Preset mode. Valid values are `Level 1`, `Level 2`, `Level 3` and `Level 4`. |

#### Service `fan.oscillate`

Oscillates the fan.

| Service data attribute    | Optional | Description                                                           |
|---------------------------|----------|-----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific fan entity. Else targets all.                  |
| `oscillating`             |       no | Flag to turn on/off oscillation. Valid values are `True` and `False`. |

#### Service `fan.set_direction`

Rotates the fan 5 degrees to the left/right.

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific fan entity. Else targets all.                 |
| `direction`               |       no | Rotate the fan 5 degrees. Valid values are `left`/`reverse` and `right`/`forward`.       |

#### Service `xiaomi_miio_fan.fan_set_oscillation_angle`

Set the oscillation angle. Supported values are 30, 60, 90 and 120 degrees.

| Service data attribute    | Optional | Description                                                            |
|---------------------------|----------|------------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.           |
| `angle`                   |       no | Angle in degrees. Valid values are `30`, `60`, `90`, `120`, and `140`. |

#### Service `xiaomi_miio_fan.fan_set_delay_off`

Set the scheduled turn off time. Supported values are 0, 60, 120, 180, 240, 300, 360, 420, 480 minutes. When 0 is passed, delay_off is disabled.


| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |
| `delay_off_countdown`     |       no | Time in minutes. Valid values are `0`, `60`, `120`, `180`, `240`, `300`, `360`, `420`, `480` minutes. |

#### Service `xiaomi_miio_fan.fan_set_natural_mode_on`

Turn the natural mode on.

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_set_natural_mode_off`

Turn the natural mode off.

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_set_buzzer_on`

Turn the buzzer on.

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_set_buzzer_off`

Turn the buzzer off.

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_set_child_lock_on`

Turn the child lock on.

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_set_child_lock_off`

Turn the child lock off.

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_set_led_brightness`

Set the led brightness. Supported values are 0 (Bright), 1 (Dim), 2 (Off).

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |
| `brightness`              |       no | Brightness, between 0 and 2.                                         |

#### Service `xiaomi_miio_fan.fan_set_anion_on`

Turn the ionizer on.

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_set_anion_off`

Turn the ionizer off.

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_set_air_cooler_on`

Turn the evaporative water cooling on. (P44 only)

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_set_air_cooler_off`

Turn the evaporative water cooling off. (P44 only)

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_turn`

Turn to the given direction. Supported values are `left` and `right`, plus `up` and `down` on P70 and P76. (P30, P45, P70, P76, P85, P43, and P51)

| Service data attribute | Optional | Description                                                                          |
|------------------------|----------|--------------------------------------------------------------------------------------|
| `entity_id`            | yes      | Only act on a specific xiaomi miio entity. Else targets all.                         |
| `direction`            | no       | Direction. Valid values are `left` and `right`; `up` and `down` only on P70 and P76. |

#### Service `xiaomi_miio_fan.fan_set_vertical_oscillation_on`

Turn the vertical oscillation on. (P70, P76, SS310 and P28 only)

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_set_vertical_oscillation_off`

Turn the vertical oscillation off. (P70, P76, SS310 and P28 only)

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |

#### Service `xiaomi_miio_fan.fan_set_vertical_oscillation_angle`

Set the vertical oscillation angle. (P70, P76 and P28 only)

| Service data attribute    | Optional | Description                                                          |
|---------------------------|----------|----------------------------------------------------------------------|
| `entity_id`               |      yes | Only act on a specific xiaomi miio entity. Else targets all.         |
| `vertical_angle`          |       no | Vertical angle in degrees. Valid values are `30`, `60`, `90` and `100`. |
