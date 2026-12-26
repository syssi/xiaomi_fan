"""Buttons turning the fan head step by step."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.components.fan import FanEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import MODELS_TURN_VERTICAL
from .entity import XiaomiFanEntity, has_feature
from .fan import FEATURE_TURN
from .runtime import XiaomiFanConfigEntry

if TYPE_CHECKING:
    from .fan import XiaomiGenericDevice

PARALLEL_UPDATES = 0

MIRRORED = {"left": "right", "right": "left"}

BUTTONS: tuple[ButtonEntityDescription, ...] = (
    ButtonEntityDescription(key="turn_left", translation_key="turn_left"),
    ButtonEntityDescription(key="turn_right", translation_key="turn_right"),
    ButtonEntityDescription(key="turn_up", translation_key="turn_up"),
    ButtonEntityDescription(key="turn_down", translation_key="turn_down"),
)


def turn_method(fan: XiaomiGenericDevice) -> str | None:
    """Return the fan method turning the head by a step, if the model can.

    Newer models have a turn action; the older ones rotate through the
    move direction (the "direction" of the fan entity).
    """
    if has_feature(fan, FEATURE_TURN) and hasattr(fan, "async_turn"):
        return "async_turn"
    if (fan.supported_features or 0) & FanEntityFeature.DIRECTION and hasattr(
        fan._device, "set_rotate"
    ):
        return "async_set_direction"
    return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XiaomiFanConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the turn buttons supported by the fan."""
    runtime = entry.runtime_data
    method = turn_method(runtime.fan)
    if method is None:
        return
    vertical = method == "async_turn" and runtime.model in MODELS_TURN_VERTICAL
    async_add_entities(
        XiaomiFanTurnButton(runtime, description, method)
        for description in BUTTONS
        if vertical or description.key in ("turn_left", "turn_right")
    )


class XiaomiFanTurnButton(XiaomiFanEntity, ButtonEntity):
    """Turn the fan head by one step."""

    def __init__(
        self, runtime, description: ButtonEntityDescription, method: str
    ) -> None:
        """Initialize."""
        super().__init__(runtime, description)
        self._method = method

    async def async_press(self) -> None:
        """Turn the fan."""
        direction = self.entity_description.key.removeprefix("turn_")
        if self._method == "async_set_direction":
            # The move direction of these fans is seen from the fan, the
            # buttons from the user in front of it (verified on P18).
            direction = MIRRORED[direction]
        turn = getattr(self.fan, self._method)
        await self._async_command(lambda: turn(direction))
