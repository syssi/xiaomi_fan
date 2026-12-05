"""Base class of the entities which accompany the fan entity."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity, EntityDescription

from .const import DOMAIN
from .runtime import XiaomiFanRuntime

if TYPE_CHECKING:
    from .fan import XiaomiGenericDevice


def has_feature(fan: XiaomiGenericDevice, feature: int) -> bool:
    """Return True if the fan supports the feature flag."""
    return bool(fan._device_features & feature)


def has_attribute(fan: XiaomiGenericDevice, attribute: str) -> bool:
    """Return True if the fan reports the state attribute."""
    return attribute in getattr(fan, "_available_attributes", {})


def attribute(fan: XiaomiGenericDevice, name: str) -> Any:
    """Return a state attribute of the fan."""
    return fan._state_attrs.get(name)


class XiaomiFanEntity(Entity):
    """An entity of the fan device, fed by the polling of the fan entity."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self, runtime: XiaomiFanRuntime, description: EntityDescription
    ) -> None:
        """Initialize."""
        self.runtime = runtime
        self.fan = runtime.fan
        self.entity_description = description
        self._attr_unique_id = f"{runtime.unique_id_prefix}-{description.key}"
        self._attr_device_info = runtime.device_info

    @property
    def available(self) -> bool:
        """Return True when the fan is reachable."""
        return self.fan.available

    async def async_added_to_hass(self) -> None:
        """Subscribe to the updates of the fan."""
        await super().async_added_to_hass()
        self.async_on_remove(self.runtime.async_add_listener(self.async_write_ha_state))

    async def _async_command(
        self,
        command: Callable[[], Awaitable[Any]],
        optimistic: Callable[[], None] | None = None,
    ) -> None:
        """Send a command, show its result and refresh the state."""
        fan = self.fan
        fan._command_failed = False
        await command()
        failed = fan._command_failed
        if not failed and optimistic is not None:
            optimistic()
            self.runtime.async_update_listeners()
        await self.runtime.async_refresh()
        if failed:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="command_failed"
            )
