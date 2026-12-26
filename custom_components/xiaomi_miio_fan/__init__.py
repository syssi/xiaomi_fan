"""Xiaomi Mi Smart Fan integration."""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.const import CONF_HOST, CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_MAC,
    CONF_MODEL,
    CONF_PRESET_MODES_OVERRIDE,
    CONF_RETRIES,
    CONF_SCAN_INTERVAL,
    DEFAULT_RETRIES,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MODEL_NAMES,
)
from .device import CannotConnectError, InvalidTokenError, fetch_device_info
from .fan import create_fan_entity
from .runtime import XiaomiFanConfigEntry, XiaomiFanRuntime
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.FAN,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]

CONFIG_SCHEMA = cv.platform_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services of the integration."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: XiaomiFanConfigEntry) -> bool:
    """Set up a fan from a config entry."""
    host: str = entry.data[CONF_HOST]
    token: str = entry.data[CONF_TOKEN]

    try:
        info = await hass.async_add_executor_job(fetch_device_info, host, token)
    except CannotConnectError as err:
        raise ConfigEntryNotReady(f"The fan at {host} does not respond") from err
    except InvalidTokenError as err:
        raise ConfigEntryNotReady(
            f"The fan at {host} does not accept the token (or is busy)"
        ) from err

    model: str | None = entry.data.get(CONF_MODEL) or info.model
    mac: str | None = entry.data.get(CONF_MAC) or info.mac_address
    if not model or not mac:
        raise ConfigEntryNotReady(f"The fan at {host} did not report model and MAC")

    if entry.data.get(CONF_MODEL) != model or entry.data.get(CONF_MAC) != mac:
        # Entries imported from YAML while the fan was offline.
        updates: dict = {"data": {**entry.data, CONF_MODEL: model, CONF_MAC: mac}}
        unique_id = format_mac(mac)
        if entry.unique_id is None and not any(
            other.unique_id == unique_id
            for other in hass.config_entries.async_entries(DOMAIN)
        ):
            updates["unique_id"] = unique_id
        hass.config_entries.async_update_entry(entry, **updates)

    # The unique ID of the fan entity is the one of the YAML platform, so an
    # existing entity (and its entity ID) is taken over.
    fan = create_fan_entity(
        entry.title,
        host,
        token,
        model,
        f"{model}-{mac}",
        retries=entry.options.get(CONF_RETRIES, DEFAULT_RETRIES),
        preset_modes_override=entry.options.get(CONF_PRESET_MODES_OVERRIDE),
    )
    if fan is None:
        raise ConfigEntryError(f"Unsupported model {model}")

    device_info = DeviceInfo(
        identifiers={(DOMAIN, format_mac(mac))},
        connections={(CONNECTION_NETWORK_MAC, format_mac(mac))},
        manufacturer="Xiaomi",
        model=MODEL_NAMES.get(model, model),
        model_id=model,
        name=entry.title,
        sw_version=info.firmware_version,
        hw_version=info.hardware_version,
    )
    runtime = XiaomiFanRuntime(hass, entry, fan, device_info)
    fan.hass = hass
    fan.attach_to_entry(runtime, device_info)

    await fan.async_update()
    if not fan.available:
        raise ConfigEntryNotReady(f"Unable to read the state of the fan at {host}")

    entry.runtime_data = runtime
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    runtime.async_start_polling(
        timedelta(seconds=entry.options[CONF_SCAN_INTERVAL])
        if CONF_SCAN_INTERVAL in entry.options
        else DEFAULT_SCAN_INTERVAL
    )
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: XiaomiFanConfigEntry
) -> None:
    """Reload the entry when the options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: XiaomiFanConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
