"""Sensors of the fans which have them (temperature, humidity, battery)."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import XiaomiFanEntity, attribute, has_attribute
from .fan import (
    ATTR_BATTERY,
    ATTR_BATTERY_CHARGE,
    ATTR_BATTERY_STATE,
    ATTR_BUTTON_PRESSED,
    ATTR_HUMIDITY,
    ATTR_TEMPERATURE,
    ATTR_USE_TIME,
)
from .runtime import XiaomiFanConfigEntry

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class XiaomiFanSensorDescription(SensorEntityDescription):
    """Describes a sensor of the fan; the key is the state attribute."""

    text: bool = False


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
    XiaomiFanSensorDescription(
        key=ATTR_USE_TIME,
        translation_key="use_time",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.HOURS,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    XiaomiFanSensorDescription(
        key=ATTR_BATTERY_CHARGE,
        translation_key="battery_charge",
        entity_category=EntityCategory.DIAGNOSTIC,
        text=True,
    ),
    XiaomiFanSensorDescription(
        key=ATTR_BATTERY_STATE,
        translation_key="battery_state",
        entity_category=EntityCategory.DIAGNOSTIC,
        text=True,
    ),
    XiaomiFanSensorDescription(
        key=ATTR_BUTTON_PRESSED,
        translation_key="button_pressed",
        entity_category=EntityCategory.DIAGNOSTIC,
        text=True,
    ),
)


def _numeric(value) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _valid(description: XiaomiFanSensorDescription, value) -> bool:
    if description.text:
        return isinstance(value, str) and bool(value)
    return _numeric(value)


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
        and _valid(description, attribute(fan, description.key))
    )


class XiaomiFanSensor(XiaomiFanEntity, SensorEntity):
    """A sensor of the fan."""

    entity_description: XiaomiFanSensorDescription

    @property
    def native_value(self) -> float | str | None:
        """Return the value."""
        value = attribute(self.fan, self.entity_description.key)
        return value if _valid(self.entity_description, value) else None
