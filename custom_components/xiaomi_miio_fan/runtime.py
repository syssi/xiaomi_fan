"""Runtime data of a configured fan: the device, its polling and listeners."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_track_time_interval

if TYPE_CHECKING:
    from .fan import XiaomiGenericDevice

_LOGGER = logging.getLogger(__name__)

type XiaomiFanConfigEntry = ConfigEntry[XiaomiFanRuntime]


class XiaomiFanRuntime:
    """Polls the fan and pushes its state to all entities of the device.

    The fan entity keeps the device specific logic of the original platform
    (state parsing, retries, commands). The other entities read their state
    from it, so the device is queried once per poll for all of them.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        fan: XiaomiGenericDevice,
        device_info: DeviceInfo,
    ) -> None:
        """Initialize."""
        self.hass = hass
        self.entry = entry
        self.fan = fan
        self.device_info = device_info
        self._listeners: list[Callable[[], None]] = []
        self._lock = asyncio.Lock()

    @property
    def model(self) -> str:
        """Return the model of the fan."""
        return self.fan._model

    @property
    def unique_id_prefix(self) -> str:
        """Return the prefix of the unique IDs of the entities."""
        return self.fan.unique_id or self.entry.entry_id

    @callback
    def async_add_listener(
        self, update_callback: Callable[[], None]
    ) -> Callable[[], None]:
        """Register a callback called after every refresh."""
        self._listeners.append(update_callback)

        @callback
        def remove_listener() -> None:
            if update_callback in self._listeners:
                self._listeners.remove(update_callback)

        return remove_listener

    @callback
    def async_update_listeners(self) -> None:
        """Write the state of all entities."""
        for update_callback in list(self._listeners):
            update_callback()

    async def async_refresh(self) -> None:
        """Fetch the state from the device and update all entities."""
        async with self._lock:
            try:
                await self.fan.async_update()
            except Exception:
                _LOGGER.exception(
                    "Unexpected error while updating %s", self.entry.title
                )
        self.async_update_listeners()

    @callback
    def async_start_polling(self, interval: timedelta) -> None:
        """Poll the device periodically until the config entry is unloaded."""
        if self.entry.pref_disable_polling:
            return

        async def _async_poll(_now: datetime) -> None:
            if self._lock.locked():
                # The previous poll or a command refresh is still running.
                return
            await self.async_refresh()

        self.entry.async_on_unload(
            async_track_time_interval(
                self.hass,
                _async_poll,
                interval,
                name=f"{self.entry.title} polling",
                cancel_on_shutdown=True,
            )
        )
