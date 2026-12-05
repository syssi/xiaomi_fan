"""Services of the integration (unchanged names, fields and behavior)."""

from __future__ import annotations

import asyncio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall, callback

from .const import DOMAIN
from .fan import AIRPURIFIER_SERVICE_SCHEMA, SERVICE_TO_METHOD


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the xiaomi_miio_fan.fan_* services.

    Like before, the services act on the given fan entities, or on all fans
    when no entity_id is given.
    """

    async def async_service_handler(service: ServiceCall) -> None:
        method = SERVICE_TO_METHOD[service.service]["method"]
        params = {
            key: value for key, value in service.data.items() if key != ATTR_ENTITY_ID
        }
        entity_ids = service.data.get(ATTR_ENTITY_ID)

        runtimes = [
            entry.runtime_data
            for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
        ]
        if entity_ids:
            runtimes = [
                runtime for runtime in runtimes if runtime.fan.entity_id in entity_ids
            ]

        refresh_tasks = []
        for runtime in runtimes:
            if not hasattr(runtime.fan, method):
                continue
            await getattr(runtime.fan, method)(**params)
            refresh_tasks.append(asyncio.create_task(runtime.async_refresh()))

        if refresh_tasks:
            await asyncio.wait(refresh_tasks)

    for service_name, service_spec in SERVICE_TO_METHOD.items():
        hass.services.async_register(
            DOMAIN,
            service_name,
            async_service_handler,
            schema=service_spec.get("schema", AIRPURIFIER_SERVICE_SCHEMA),
        )
