"""Diagnostics of a configured fan."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_TOKEN
from homeassistant.core import HomeAssistant

from .const import CONF_MAC
from .runtime import XiaomiFanConfigEntry

TO_REDACT = {CONF_TOKEN, CONF_MAC}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: XiaomiFanConfigEntry
) -> dict[str, Any]:
    """Return the diagnostics of a config entry."""
    fan = entry.runtime_data.fan
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "fan": {
            "class": type(fan).__name__,
            "available": fan.available,
            "is_on": fan.is_on,
            "features": fan._device_features,
            "supported_features": int(fan.supported_features or 0),
            "percentage": fan.percentage,
            "preset_mode": fan.preset_mode,
            "preset_modes": fan.preset_modes,
            "attributes": {
                key: value
                if isinstance(value, bool | int | float | str | None)
                else str(value)
                for key, value in fan.extra_state_attributes.items()
            },
        },
    }
