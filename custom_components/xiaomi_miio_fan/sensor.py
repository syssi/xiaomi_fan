"""Sensors of the fans which have them (temperature, humidity, battery)."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import XiaomiFanEntity, attribute, has_attribute
from .fan import ATTR_BATTERY, ATTR_HUMIDITY, ATTR_TEMPERATURE
from .runtime import XiaomiFanConfigEntry

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class XiaomiFanSensorDescription(SensorEntityDescription):
    """Describes a sensor of the fan; the key is the state attribute."""


SENSORS: tuple[XiaomiFanSensorDescription, ...] = (
    XiaomiFanSensorDescription(
        key=ATTR_TEMPERATURE,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    XiaomiFanSensorDescription(
        key=ATTR_HUMIDITY,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
    ),
    XiaomiFanSensorDescription(
        key=ATTR_BATTERY,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
    ),
)


def _numeric(value) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XiaomiFanConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the sensors the fan reports values for.

    Some device classes list e.g. a temperature for all their models, but
    only some models measure it, so the reported value decides.
    """
    runtime = entry.runtime_data
    fan = runtime.fan
    async_add_entities(
        XiaomiFanSensor(runtime, description)
        for description in SENSORS
        if has_attribute(fan, description.key)
        and _numeric(attribute(fan, description.key))
    )


class XiaomiFanSensor(XiaomiFanEntity, SensorEntity):
    """A sensor of the fan."""

    @property
    def native_value(self) -> float | None:
        """Return the value."""
        value = attribute(self.fan, self.entity_description.key)
        return value if _numeric(value) else None
