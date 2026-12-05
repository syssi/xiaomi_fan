"""Selects of the fan (LED brightness, oscillation angles)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import OSCILLATION_ANGLES, VERTICAL_OSCILLATION_ANGLES
from .entity import XiaomiFanEntity, attribute, has_attribute, has_feature
from .fan import (
    ATTR_ANGLE,
    ATTR_LED_BRIGHTNESS,
    ATTR_VERTICAL_ANGLE,
    FEATURE_SET_LED_BRIGHTNESS,
    FEATURE_SET_OSCILLATION_ANGLE,
    FEATURE_SET_VERTICAL_OSCILLATION_ANGLE,
)
from .runtime import XiaomiFanConfigEntry

if TYPE_CHECKING:
    from .fan import XiaomiGenericDevice

PARALLEL_UPDATES = 0

# Index = value of the fan_set_led_brightness service (0 bright, 1 dim, 2 off)
LED_BRIGHTNESS_OPTIONS = ["bright", "dim", "off"]


def _angle_option(angle: int) -> str:
    return f"{angle}°"


def _angle_from_option(option: str) -> int:
    return int(option.rstrip("°"))


@dataclass(frozen=True, kw_only=True)
class XiaomiFanSelectDescription(SelectEntityDescription):
    """Describes a select of the fan."""

    exists_fn: Callable[[XiaomiGenericDevice], bool]
    options_fn: Callable[[XiaomiGenericDevice], list[str]]
    current_fn: Callable[[XiaomiGenericDevice], str | None]
    select_fn: Callable[[XiaomiGenericDevice, str], Awaitable[Any]]
    attribute: str
    optimistic_value_fn: Callable[[str], Any]


def _led_brightness_current(fan: XiaomiGenericDevice) -> str | None:
    value = attribute(fan, ATTR_LED_BRIGHTNESS)
    if isinstance(value, str):
        # Smartmi Standing Fan 3 reports the name of the brightness.
        value = value.lower()
        return value if value in LED_BRIGHTNESS_OPTIONS else None
    if isinstance(value, int) and 0 <= value < len(LED_BRIGHTNESS_OPTIONS):
        return LED_BRIGHTNESS_OPTIONS[value]
    return None


def _angle_current(fan: XiaomiGenericDevice, attr: str) -> str | None:
    value = attribute(fan, attr)
    if isinstance(value, int) and not isinstance(value, bool):
        return _angle_option(value)
    return None


SELECTS: tuple[XiaomiFanSelectDescription, ...] = (
    XiaomiFanSelectDescription(
        key="oscillation_angle",
        translation_key="oscillation_angle",
        attribute=ATTR_ANGLE,
        exists_fn=lambda fan: (
            has_feature(fan, FEATURE_SET_OSCILLATION_ANGLE)
            and has_attribute(fan, ATTR_ANGLE)
            and fan._model in OSCILLATION_ANGLES
        ),
        options_fn=lambda fan: [
            _angle_option(angle) for angle in OSCILLATION_ANGLES[fan._model]
        ],
        current_fn=lambda fan: _angle_current(fan, ATTR_ANGLE),
        select_fn=lambda fan, option: fan.async_set_oscillation_angle(
            _angle_from_option(option)
        ),
        optimistic_value_fn=_angle_from_option,
    ),
    XiaomiFanSelectDescription(
        key="vertical_oscillation_angle",
        translation_key="vertical_oscillation_angle",
        attribute=ATTR_VERTICAL_ANGLE,
        exists_fn=lambda fan: (
            has_feature(fan, FEATURE_SET_VERTICAL_OSCILLATION_ANGLE)
            and has_attribute(fan, ATTR_VERTICAL_ANGLE)
            and fan._model in VERTICAL_OSCILLATION_ANGLES
        ),
        options_fn=lambda fan: [
            _angle_option(angle) for angle in VERTICAL_OSCILLATION_ANGLES[fan._model]
        ],
        current_fn=lambda fan: _angle_current(fan, ATTR_VERTICAL_ANGLE),
        select_fn=lambda fan, option: fan.async_set_vertical_oscillation_angle(
            _angle_from_option(option)
        ),
        optimistic_value_fn=_angle_from_option,
    ),
    XiaomiFanSelectDescription(
        key="led_brightness",
        translation_key="led_brightness",
        entity_category=EntityCategory.CONFIG,
        attribute=ATTR_LED_BRIGHTNESS,
        exists_fn=lambda fan: (
            has_feature(fan, FEATURE_SET_LED_BRIGHTNESS)
            and has_attribute(fan, ATTR_LED_BRIGHTNESS)
        ),
        options_fn=lambda fan: LED_BRIGHTNESS_OPTIONS,
        current_fn=_led_brightness_current,
        select_fn=lambda fan, option: fan.async_set_led_brightness(
            LED_BRIGHTNESS_OPTIONS.index(option)
        ),
        optimistic_value_fn=LED_BRIGHTNESS_OPTIONS.index,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XiaomiFanConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the selects supported by the fan."""
    runtime = entry.runtime_data
    async_add_entities(
        XiaomiFanSelect(runtime, description)
        for description in SELECTS
        if description.exists_fn(runtime.fan)
    )


class XiaomiFanSelect(XiaomiFanEntity, SelectEntity):
    """A select of the fan."""

    entity_description: XiaomiFanSelectDescription

    def __init__(self, runtime, description: XiaomiFanSelectDescription) -> None:
        """Initialize."""
        super().__init__(runtime, description)
        self._attr_options = description.options_fn(self.fan)

    @property
    def current_option(self) -> str | None:
        """Return the selected option."""
        return self.entity_description.current_fn(self.fan)

    async def async_select_option(self, option: str) -> None:
        """Change the selected option."""
        description = self.entity_description

        def _optimistic() -> None:
            value = description.optimistic_value_fn(option)
            if description.attribute == ATTR_LED_BRIGHTNESS and isinstance(
                self.fan._state_attrs.get(ATTR_LED_BRIGHTNESS),
                str,
            ):
                value = option.capitalize()
            self.fan._state_attrs[description.attribute] = value

        await self._async_command(
            lambda: description.select_fn(self.fan, option), _optimistic
        )
