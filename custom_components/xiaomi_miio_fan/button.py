"""Buttons turning the fan head step by step."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import MODELS_TURN_VERTICAL
from .entity import XiaomiFanEntity, has_feature
from .fan import FEATURE_TURN
from .runtime import XiaomiFanConfigEntry

PARALLEL_UPDATES = 0

BUTTONS: tuple[ButtonEntityDescription, ...] = (
    ButtonEntityDescription(key="turn_left", translation_key="turn_left"),
    ButtonEntityDescription(key="turn_right", translation_key="turn_right"),
    ButtonEntityDescription(key="turn_up", translation_key="turn_up"),
    ButtonEntityDescription(key="turn_down", translation_key="turn_down"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XiaomiFanConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the turn buttons supported by the fan."""
    runtime = entry.runtime_data
    fan = runtime.fan
    if not has_feature(fan, FEATURE_TURN) or not hasattr(fan, "async_turn"):
        return
    vertical = runtime.model in MODELS_TURN_VERTICAL
    async_add_entities(
        XiaomiFanTurnButton(runtime, description)
        for description in BUTTONS
        if vertical or description.key in ("turn_left", "turn_right")
    )


class XiaomiFanTurnButton(XiaomiFanEntity, ButtonEntity):
    """Turn the fan head by one step."""

    async def async_press(self) -> None:
        """Turn the fan."""
        direction = self.entity_description.key.removeprefix("turn_")
        await self._async_command(lambda: self.fan.async_turn(direction))
