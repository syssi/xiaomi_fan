"""Switches of the fan (buzzer, child lock, LED, natural mode, ...)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.fan import FanEntityFeature
from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import XiaomiFanEntity, attribute, has_attribute, has_feature
from .fan import (
    ATTR_AIR_COOLER,
    ATTR_BUZZER,
    ATTR_CHILD_LOCK,
    ATTR_IONIZER,
    ATTR_LED,
    ATTR_VERTICAL_OSCILLATE,
    FEATURE_SET_AIR_COOLER,
    FEATURE_SET_ANION,
    FEATURE_SET_BUZZER,
    FEATURE_SET_CHILD_LOCK,
    FEATURE_SET_LED,
    FEATURE_SET_NATURAL_MODE,
    FEATURE_SET_VERTICAL_OSCILLATION,
)
from .runtime import XiaomiFanConfigEntry

if TYPE_CHECKING:
    from .fan import XiaomiGenericDevice

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class XiaomiFanSwitchDescription(SwitchEntityDescription):
    """Describes a switch of the fan."""

    feature: int = 0
    attribute: str | None = None
    turn_on_fn: Callable[[XiaomiGenericDevice], Awaitable[Any]]
    turn_off_fn: Callable[[XiaomiGenericDevice], Awaitable[Any]]
    is_on_fn: Callable[[XiaomiGenericDevice], bool | None] | None = None
    exists_fn: Callable[[XiaomiGenericDevice], bool] | None = None
    optimistic_fn: Callable[[XiaomiGenericDevice, bool], None] | None = None

    def exists(self, fan: XiaomiGenericDevice) -> bool:
        """Return True if the fan has this switch."""
        if self.exists_fn is not None:
            return self.exists_fn(fan)
        if not has_feature(fan, self.feature):
            return False
        return self.attribute is None or has_attribute(fan, self.attribute)

    def is_on(self, fan: XiaomiGenericDevice) -> bool | None:
        """Return the state of the switch."""
        if self.is_on_fn is not None:
            return self.is_on_fn(fan)
        value = attribute(fan, self.attribute) if self.attribute else None
        return None if value is None else bool(value)


def _set_oscillating(fan: XiaomiGenericDevice, value: bool) -> None:
    fan._oscillate = value


SWITCHES: tuple[XiaomiFanSwitchDescription, ...] = (
    XiaomiFanSwitchDescription(
        key="oscillation",
        translation_key="oscillation",
        exists_fn=lambda fan: bool(
            (fan.supported_features or 0) & FanEntityFeature.OSCILLATE
        ),
        turn_on_fn=lambda fan: fan.async_oscillate(True),
        turn_off_fn=lambda fan: fan.async_oscillate(False),
        is_on_fn=lambda fan: fan.oscillating,
        optimistic_fn=_set_oscillating,
    ),
    XiaomiFanSwitchDescription(
        key="natural_mode",
        translation_key="natural_mode",
        feature=FEATURE_SET_NATURAL_MODE,
        turn_on_fn=lambda fan: fan.async_set_natural_mode_on(),
        turn_off_fn=lambda fan: fan.async_set_natural_mode_off(),
        is_on_fn=lambda fan: fan._natural_mode,
    ),
    XiaomiFanSwitchDescription(
        key="vertical_oscillation",
        translation_key="vertical_oscillation",
        feature=FEATURE_SET_VERTICAL_OSCILLATION,
        attribute=ATTR_VERTICAL_OSCILLATE,
        turn_on_fn=lambda fan: fan.async_set_vertical_oscillation_on(),
        turn_off_fn=lambda fan: fan.async_set_vertical_oscillation_off(),
    ),
    XiaomiFanSwitchDescription(
        key="anion",
        translation_key="anion",
        feature=FEATURE_SET_ANION,
        attribute=ATTR_IONIZER,
        turn_on_fn=lambda fan: fan.async_set_anion_on(),
        turn_off_fn=lambda fan: fan.async_set_anion_off(),
    ),
    XiaomiFanSwitchDescription(
        key="air_cooler",
        translation_key="air_cooler",
        feature=FEATURE_SET_AIR_COOLER,
        attribute=ATTR_AIR_COOLER,
        turn_on_fn=lambda fan: fan.async_set_air_cooler_on(),
        turn_off_fn=lambda fan: fan.async_set_air_cooler_off(),
    ),
    XiaomiFanSwitchDescription(
        key="child_lock",
        translation_key="child_lock",
        entity_category=EntityCategory.CONFIG,
        feature=FEATURE_SET_CHILD_LOCK,
        attribute=ATTR_CHILD_LOCK,
        turn_on_fn=lambda fan: fan.async_set_child_lock_on(),
        turn_off_fn=lambda fan: fan.async_set_child_lock_off(),
    ),
    XiaomiFanSwitchDescription(
        key="buzzer",
        translation_key="buzzer",
        entity_category=EntityCategory.CONFIG,
        feature=FEATURE_SET_BUZZER,
        attribute=ATTR_BUZZER,
        turn_on_fn=lambda fan: fan.async_set_buzzer_on(),
        turn_off_fn=lambda fan: fan.async_set_buzzer_off(),
    ),
    XiaomiFanSwitchDescription(
        key="led",
        translation_key="led",
        entity_category=EntityCategory.CONFIG,
        feature=FEATURE_SET_LED,
        attribute=ATTR_LED,
        # 0 = on (bright), 2 = off, as in the fan_set_led_brightness service
        turn_on_fn=lambda fan: fan.async_set_led_brightness(0),
        turn_off_fn=lambda fan: fan.async_set_led_brightness(2),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XiaomiFanConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the switches supported by the fan."""
    runtime = entry.runtime_data
    async_add_entities(
        XiaomiFanSwitch(runtime, description)
        for description in SWITCHES
        if description.exists(runtime.fan)
    )


class XiaomiFanSwitch(XiaomiFanEntity, SwitchEntity):
    """A switch of the fan."""

    entity_description: XiaomiFanSwitchDescription

    @property
    def is_on(self) -> bool | None:
        """Return the state."""
        return self.entity_description.is_on(self.fan)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        await self._async_command(
            lambda: self.entity_description.turn_on_fn(self.fan),
            lambda: self._set_optimistic(True),
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        await self._async_command(
            lambda: self.entity_description.turn_off_fn(self.fan),
            lambda: self._set_optimistic(False),
        )

    def _set_optimistic(self, value: bool) -> None:
        if self.entity_description.optimistic_fn is not None:
            self.entity_description.optimistic_fn(self.fan, value)
        elif self.entity_description.attribute:
            self.fan._state_attrs[self.entity_description.attribute] = value
