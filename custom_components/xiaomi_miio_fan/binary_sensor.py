"""Binary sensors of the fans which have them (water tank, power supply)."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import XiaomiFanEntity, attribute, has_attribute
from .fan import ATTR_AC_POWER, ATTR_ERROR_DETECTED, ATTR_WATER_TANK_EMPTY
from .runtime import XiaomiFanConfigEntry

PARALLEL_UPDATES = 0

# The key is the state attribute of the fan.
BINARY_SENSORS: tuple[BinarySensorEntityDescription, ...] = (
    BinarySensorEntityDescription(
        key=ATTR_WATER_TANK_EMPTY,
        translation_key="water_tank_empty",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    BinarySensorEntityDescription(
        key=ATTR_AC_POWER,
        translation_key="ac_power",
        device_class=BinarySensorDeviceClass.PLUG,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BinarySensorEntityDescription(
        key=ATTR_ERROR_DETECTED,
        translation_key="error_detected",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XiaomiFanConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the binary sensors the fan reports values for."""
    runtime = entry.runtime_data
    fan = runtime.fan
    async_add_entities(
        XiaomiFanBinarySensor(runtime, description)
        for description in BINARY_SENSORS
        if has_attribute(fan, description.key)
        and isinstance(attribute(fan, description.key), bool)
    )


class XiaomiFanBinarySensor(XiaomiFanEntity, BinarySensorEntity):
    """A binary sensor of the fan."""

    @property
    def is_on(self) -> bool | None:
        """Return the state."""
        value = attribute(self.fan, self.entity_description.key)
        return value if isinstance(value, bool) else None
