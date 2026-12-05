"""Numbers of the fan (off timer, oscillation angle, LED brightness)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.fan import FanEntityFeature
from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import DEGREE, PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DEFAULT_DELAY_OFF_MAX_MINUTES,
    DELAY_OFF_MAX_MINUTES,
    MODELS_DELAY_OFF_IN_SECONDS,
    OSCILLATION_ANGLE_RANGES,
)
from .entity import XiaomiFanEntity, attribute, has_attribute, has_feature
from .fan import (
    ATTR_ANGLE,
    ATTR_DELAY_OFF_COUNTDOWN,
    ATTR_RAW_LED_BRIGHTNESS,
    FEATURE_SET_LED_BRIGHTNESS,
    FEATURE_SET_OSCILLATION_ANGLE,
)
from .runtime import XiaomiFanConfigEntry

if TYPE_CHECKING:
    from .fan import XiaomiGenericDevice

PARALLEL_UPDATES = 0


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value


def _delay_off_minutes(fan: XiaomiGenericDevice) -> float | None:
    value = _number(attribute(fan, ATTR_DELAY_OFF_COUNTDOWN))
    if value is None:
        return None
    if fan._model in MODELS_DELAY_OFF_IN_SECONDS:
        return round(value / 60)
    return value


def _delay_off_raw(fan: XiaomiGenericDevice, minutes: int) -> int:
    if fan._model in MODELS_DELAY_OFF_IN_SECONDS:
        return minutes * 60
    return minutes


def _speed(fan: XiaomiGenericDevice) -> float | None:
    """Speed in percent, 0 while the fan is off."""
    if fan.is_on is None:
        return None
    if not fan.is_on:
        return 0
    return _number(fan.percentage)


async def _async_set_speed(fan: XiaomiGenericDevice, percentage: int) -> None:
    if percentage <= 0:
        await fan.async_turn_off()
    elif fan.is_on:
        await fan.async_set_percentage(percentage)
    else:
        await fan.async_turn_on(percentage=percentage)


def _speed_optimistic(fan: XiaomiGenericDevice, percentage: int) -> None:
    fan._state = percentage > 0
    if percentage > 0:
        fan._percentage = percentage


def _speed_step(fan: XiaomiGenericDevice) -> float:
    """One step per speed of fans with a few speeds, else 1 %."""
    speed_count = fan.speed_count or 100
    return 1 if speed_count >= 100 else 100 / speed_count


@dataclass(frozen=True, kw_only=True)
class XiaomiFanNumberDescription(NumberEntityDescription):
    """Describes a number of the fan."""

    exists_fn: Callable[[XiaomiGenericDevice], bool]
    value_fn: Callable[[XiaomiGenericDevice], float | None]
    set_fn: Callable[[XiaomiGenericDevice, int], Awaitable[Any]]
    optimistic_fn: Callable[[XiaomiGenericDevice, int], None]
    min_fn: Callable[[XiaomiGenericDevice], float] | None = None
    max_fn: Callable[[XiaomiGenericDevice], float] | None = None
    step_fn: Callable[[XiaomiGenericDevice], float] | None = None


NUMBERS: tuple[XiaomiFanNumberDescription, ...] = (
    XiaomiFanNumberDescription(
        key="speed",
        translation_key="speed",
        native_unit_of_measurement=PERCENTAGE,
        native_min_value=0,
        native_max_value=100,
        mode=NumberMode.SLIDER,
        exists_fn=lambda fan: bool(
            (fan.supported_features or 0) & FanEntityFeature.SET_SPEED
        ),
        value_fn=_speed,
        step_fn=_speed_step,
        set_fn=_async_set_speed,
        optimistic_fn=_speed_optimistic,
    ),
    XiaomiFanNumberDescription(
        key="delay_off",
        translation_key="delay_off",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        native_min_value=0,
        native_step=1,
        mode=NumberMode.BOX,
        exists_fn=lambda fan: (
            has_attribute(fan, ATTR_DELAY_OFF_COUNTDOWN)
            and hasattr(fan, "async_set_delay_off")
        ),
        value_fn=_delay_off_minutes,
        max_fn=lambda fan: DELAY_OFF_MAX_MINUTES.get(
            fan._model,
            DEFAULT_DELAY_OFF_MAX_MINUTES,
        ),
        set_fn=lambda fan, minutes: fan.async_set_delay_off(minutes),
        optimistic_fn=lambda fan, minutes: fan._state_attrs.__setitem__(
            ATTR_DELAY_OFF_COUNTDOWN, _delay_off_raw(fan, minutes)
        ),
    ),
    XiaomiFanNumberDescription(
        key="oscillation_angle",
        translation_key="oscillation_angle",
        native_unit_of_measurement=DEGREE,
        native_step=1,
        mode=NumberMode.SLIDER,
        exists_fn=lambda fan: (
            has_feature(fan, FEATURE_SET_OSCILLATION_ANGLE)
            and has_attribute(fan, ATTR_ANGLE)
            and fan._model in OSCILLATION_ANGLE_RANGES
        ),
        value_fn=lambda fan: _number(attribute(fan, ATTR_ANGLE)),
        min_fn=lambda fan: OSCILLATION_ANGLE_RANGES[fan._model][0],
        max_fn=lambda fan: OSCILLATION_ANGLE_RANGES[fan._model][1],
        set_fn=lambda fan, angle: fan.async_set_oscillation_angle(angle),
        optimistic_fn=lambda fan, angle: fan._state_attrs.__setitem__(
            ATTR_ANGLE, angle
        ),
    ),
    XiaomiFanNumberDescription(
        key="led_brightness_level",
        translation_key="led_brightness_level",
        entity_category=EntityCategory.CONFIG,
        native_unit_of_measurement=PERCENTAGE,
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
        exists_fn=lambda fan: (
            has_feature(fan, FEATURE_SET_LED_BRIGHTNESS)
            and has_attribute(fan, ATTR_RAW_LED_BRIGHTNESS)
            and hasattr(fan, "async_set_raw_led_brightness")
        ),
        value_fn=lambda fan: _number(attribute(fan, ATTR_RAW_LED_BRIGHTNESS)),
        set_fn=lambda fan, value: fan.async_set_raw_led_brightness(value),
        optimistic_fn=lambda fan, value: fan._state_attrs.__setitem__(
            ATTR_RAW_LED_BRIGHTNESS, value
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XiaomiFanConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the numbers supported by the fan."""
    runtime = entry.runtime_data
    async_add_entities(
        XiaomiFanNumber(runtime, description)
        for description in NUMBERS
        if description.exists_fn(runtime.fan)
    )


class XiaomiFanNumber(XiaomiFanEntity, NumberEntity):
    """A number of the fan."""

    entity_description: XiaomiFanNumberDescription

    def __init__(self, runtime, description: XiaomiFanNumberDescription) -> None:
        """Initialize."""
        super().__init__(runtime, description)
        if description.min_fn is not None:
            self._attr_native_min_value = description.min_fn(self.fan)
        if description.max_fn is not None:
            self._attr_native_max_value = description.max_fn(self.fan)
        if description.step_fn is not None:
            self._attr_native_step = description.step_fn(self.fan)

    @property
    def native_value(self) -> float | None:
        """Return the value."""
        return self.entity_description.value_fn(self.fan)

    async def async_set_native_value(self, value: float) -> None:
        """Set the value."""
        number = round(value)
        await self._async_command(
            lambda: self.entity_description.set_fn(self.fan, number),
            lambda: self.entity_description.optimistic_fn(self.fan, number),
        )
