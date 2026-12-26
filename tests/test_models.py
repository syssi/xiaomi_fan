"""Every entity of every supported model sends a valid command.

The device classes run for real down to the miIO transport, so the
validation of the library (allowed angles, timer ranges, method names) is
exercised for all values the entities offer.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from miio import Device
import pytest

from custom_components.xiaomi_miio_fan import (
    binary_sensor,
    number,
    select,
    sensor,
    switch,
)
from custom_components.xiaomi_miio_fan.button import BUTTONS, turn_method
from custom_components.xiaomi_miio_fan.const import (
    MODELS_TURN_VERTICAL,
    SUPPORTED_MODELS,
)
from custom_components.xiaomi_miio_fan.fan import create_fan_entity

TOKEN = "0123456789abcdef0123456789abcdef"

# Plausible attribute values of a running fan
ATTRIBUTE_VALUES: dict[str, Any] = {
    "angle": 60,
    "vertical_angle": 60,
    "delay_off_countdown": 0,
    "led_brightness": 0,
    "raw_led_brightness": 100,
    "temperature": 23.5,
    "humidity": 45,
    "battery": 80,
}


class FakeTransport:
    """Answers every miIO request like a device accepting it."""

    def __init__(self) -> None:
        """Initialize."""
        self.requests: list[tuple[str, Any]] = []

    def send(self, device, command, parameters=None, retry_count=None, **kwargs):
        self.requests.append((command, parameters))
        if command == "get_properties":
            return [{**prop, "code": 0, "value": None} for prop in parameters]
        if command == "get_prop":
            return [None] * len(parameters)
        if command == "set_properties":
            return [{**prop, "code": 0} for prop in parameters]
        if command == "action":
            return {"code": 0}
        return ["ok"]


@pytest.fixture
def transport():
    """Patch the miIO transport."""
    fake = FakeTransport()
    with patch.object(
        Device,
        "send",
        lambda device, *args, **kwargs: fake.send(device, *args, **kwargs),
    ):
        yield fake


def _fan(hass: HomeAssistant, model: str):
    fan = create_fan_entity("Test", "127.0.0.1", TOKEN, model, f"{model}-mac")
    assert fan is not None, model
    fan.hass = hass
    fan._available = True
    fan._state = True
    fan._percentage = 50
    for key in fan._available_attributes:
        fan._state_attrs[key] = ATTRIBUTE_VALUES.get(key, False)
    return fan


async def _run(fan, transport: FakeTransport, label: str, command) -> None:
    transport.requests.clear()
    fan._command_failed = False
    await command()
    assert not fan._command_failed, f"{fan._model}: {label} was refused"
    assert transport.requests, f"{fan._model}: {label} did not reach the device"


@pytest.mark.parametrize("model", SUPPORTED_MODELS)
async def test_entities_send_valid_commands(
    hass: HomeAssistant, transport: FakeTransport, model: str
) -> None:
    """All switches, selects, numbers and buttons work for the model."""
    fan = _fan(hass, model)

    for description in switch.SWITCHES:
        if not description.exists(fan):
            continue
        await _run(
            fan,
            transport,
            f"{description.key} on",
            lambda d=description: d.turn_on_fn(fan),
        )
        await _run(
            fan,
            transport,
            f"{description.key} off",
            lambda d=description: d.turn_off_fn(fan),
        )
        assert description.is_on(fan) is not None or description.attribute is None

    for description in select.SELECTS:
        if not description.exists_fn(fan):
            continue
        for option in description.options_fn(fan):
            await _run(
                fan,
                transport,
                f"{description.key}={option}",
                lambda d=description, o=option: d.select_fn(fan, o),
            )

    for description in number.NUMBERS:
        if not description.exists_fn(fan):
            continue
        entity = number.XiaomiFanNumber.__new__(number.XiaomiFanNumber)
        entity.entity_description = description
        minimum = (
            description.min_fn(fan)
            if description.min_fn
            else description.native_min_value
        )
        maximum = (
            description.max_fn(fan)
            if description.max_fn
            else description.native_max_value
        )
        for value in {int(minimum), int(maximum), int((minimum + maximum) // 2)}:
            await _run(
                fan,
                transport,
                f"{description.key}={value}",
                lambda d=description, v=value: d.set_fn(fan, v),
            )
        if description.key != "speed":
            assert description.value_fn(fan) is not None

    if (method := turn_method(fan)) is not None:
        turn = getattr(fan, method)
        for description in BUTTONS:
            direction = description.key.removeprefix("turn_")
            if direction in ("up", "down") and (
                method != "async_turn" or model not in MODELS_TURN_VERTICAL
            ):
                continue
            await _run(fan, transport, description.key, lambda d=direction: turn(d))


def _entity_summary(hass: HomeAssistant, model: str) -> list[str]:
    fan = _fan(hass, model)
    keys = [f"switch.{d.key}" for d in switch.SWITCHES if d.exists(fan)]
    keys += [f"select.{d.key}" for d in select.SELECTS if d.exists_fn(fan)]
    keys += [f"number.{d.key}" for d in number.NUMBERS if d.exists_fn(fan)]
    if (method := turn_method(fan)) is not None:
        keys += [f"button.turn ({method.removeprefix('async_')})"]
    keys += [
        f"sensor.{d.key}" for d in sensor.SENSORS if d.key in fan._available_attributes
    ]
    keys += [
        f"binary_sensor.{d.key}"
        for d in binary_sensor.BINARY_SENSORS
        if d.key in fan._available_attributes
    ]
    return keys


async def test_entity_overview(hass: HomeAssistant) -> None:
    """Every model gets at least its switches; print an overview."""
    for model in SUPPORTED_MODELS:
        summary = _entity_summary(hass, model)
        print(f"{model:20} {', '.join(summary)}")
        assert summary, model
