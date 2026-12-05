"""Tests of the setup, the entities, the services and the YAML import."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_ENTITY_ID,
    CONF_HOST,
    CONF_TOKEN,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    device_registry as dr,
)
from homeassistant.helpers import (
    entity_registry as er,
)
from homeassistant.helpers import (
    issue_registry as ir,
)
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from miio import DeviceException
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.xiaomi_miio_fan.const import (
    CONF_MAC,
    CONF_MODEL,
    CONF_RETRIES,
    CONF_SCAN_INTERVAL,
    DOMAIN,
    MODEL_FAN_P33,
)
from custom_components.xiaomi_miio_fan.device import CannotConnectError
from custom_components.xiaomi_miio_fan.fan import FanP33

from .conftest import HOST, MAC, TOKEN, make_info

FAN = "fan.ventilator"


class FakeP33:
    """Fake dmaker.fan.p33 at the MIoT property level."""

    def __init__(self) -> None:
        """Initialize with the state of a running fan."""
        self.state = {
            "power": True,
            "fan_level": 1,
            "swing_mode": False,
            "swing_mode_angle": 120,
            "mode": 0,
            "power_off_time": 0,
            "child_lock": False,
            "light": True,
            "buzzer": True,
            "fan_speed": 35,
        }
        self.writes: list[tuple[str, object]] = []
        self.fail = False

    def get_properties_for_mapping(self, device, *, max_properties=15):
        if self.fail:
            raise DeviceException("No response from the device")
        return [
            {
                "did": name,
                **spec,
                "code": 0 if name in self.state else -4003,
                "value": self.state.get(name),
            }
            for name, spec in FanP33.mapping.items()
        ]

    def set_property(self, device, name, value):
        if self.fail:
            raise DeviceException("No response from the device")
        self.writes.append((name, value))
        self.state[name] = value
        return [{"did": name, "code": 0}]


@pytest.fixture
def fake_fan():
    """Patch the P33 device class."""
    fake = FakeP33()
    with (
        patch.object(
            FanP33,
            "get_properties_for_mapping",
            lambda device, **kwargs: fake.get_properties_for_mapping(device, **kwargs),
        ),
        patch.object(
            FanP33,
            "set_property",
            lambda device, name, value: fake.set_property(device, name, value),
        ),
        patch(
            "custom_components.xiaomi_miio_fan.fetch_device_info",
            return_value=make_info(),
        ),
        patch(
            "custom_components.xiaomi_miio_fan.config_flow.fetch_device_info",
            return_value=make_info(),
        ),
    ):
        yield fake


def _entry(**options) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Ventilátor",
        unique_id=MAC.lower(),
        data={
            CONF_HOST: HOST,
            CONF_TOKEN: TOKEN,
            CONF_MODEL: MODEL_FAN_P33,
            CONF_MAC: MAC,
        },
        options=options,
    )


async def _setup(hass: HomeAssistant, **options) -> MockConfigEntry:
    entry = _entry(**options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_entities(hass: HomeAssistant, fake_fan) -> None:
    """The fan entity and the entities of its features are created."""
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED

    entity_registry = er.async_get(hass)
    entities = {
        entity.entity_id
        for entity in er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    }
    assert entities == {
        FAN,
        "number.ventilator_speed",
        "switch.ventilator_oscillation",
        "switch.ventilator_natural_wind",
        "switch.ventilator_child_lock",
        "switch.ventilator_buzzer",
        "switch.ventilator_led",
        "select.ventilator_oscillation_angle",
        "number.ventilator_off_timer",
        "button.ventilator_turn_left",
        "button.ventilator_turn_right",
    }
    # The unique ID of the YAML platform is kept.
    assert entity_registry.async_get(FAN).unique_id == f"{MODEL_FAN_P33}-{MAC}"
    # Names the direction control of the dialog "Turn" with "Left"/"Right".
    assert entity_registry.async_get(FAN).translation_key == "fan"
    assert hass.states.get("number.ventilator_speed").state == "35"
    assert hass.states.get("switch.ventilator_oscillation").state == STATE_OFF

    state = hass.states.get(FAN)
    assert state.state == STATE_ON
    assert state.attributes["friendly_name"] == "Ventilátor"
    assert state.attributes["percentage"] == 35
    assert state.attributes["preset_mode"] == "Level 2"
    # The attributes used by templates stay.
    assert state.attributes["model"] == MODEL_FAN_P33
    assert state.attributes["buzzer"] is True
    assert state.attributes["child_lock"] is False
    assert state.attributes["angle"] == 120

    assert hass.states.get("switch.ventilator_buzzer").state == STATE_ON
    assert hass.states.get("switch.ventilator_child_lock").state == STATE_OFF
    assert hass.states.get("switch.ventilator_led").state == STATE_ON
    assert hass.states.get("switch.ventilator_natural_wind").state == STATE_OFF
    assert hass.states.get("select.ventilator_oscillation_angle").state == "120°"
    assert hass.states.get("select.ventilator_oscillation_angle").attributes[
        "options"
    ] == ["30°", "60°", "90°", "120°", "140°"]
    number = hass.states.get("number.ventilator_off_timer")
    assert number.state == "0"
    assert number.attributes["max"] == 480

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    device = devices[0]
    assert device.identifiers == {(DOMAIN, MAC.lower())}
    assert device.name == "Ventilátor"
    assert device.model == "Mi Smart Standing Fan Pro 2"
    assert device.model_id == MODEL_FAN_P33
    assert device.sw_version == "2.1.6"


async def test_fan_commands(hass: HomeAssistant, fake_fan) -> None:
    """The fan services work and the state is refreshed afterwards."""
    await _setup(hass)

    await hass.services.async_call(
        "fan", "turn_off", {ATTR_ENTITY_ID: FAN}, blocking=True
    )
    assert ("power", False) in fake_fan.writes
    assert hass.states.get(FAN).state == STATE_OFF

    await hass.services.async_call(
        "fan", "set_percentage", {ATTR_ENTITY_ID: FAN, "percentage": 70}, blocking=True
    )
    assert fake_fan.writes[-2:] == [("power", True), ("fan_speed", 70)]
    state = hass.states.get(FAN)
    assert state.state == STATE_ON
    assert state.attributes["percentage"] == 70

    await hass.services.async_call(
        "fan", "oscillate", {ATTR_ENTITY_ID: FAN, "oscillating": True}, blocking=True
    )
    assert hass.states.get(FAN).attributes["oscillating"] is True


async def test_legacy_services(hass: HomeAssistant, fake_fan) -> None:
    """The xiaomi_miio_fan services work like before."""
    await _setup(hass)

    await hass.services.async_call(
        DOMAIN, "fan_set_buzzer_off", {ATTR_ENTITY_ID: FAN}, blocking=True
    )
    assert fake_fan.writes[-1] == ("buzzer", False)
    assert hass.states.get(FAN).attributes["buzzer"] is False
    assert hass.states.get("switch.ventilator_buzzer").state == STATE_OFF

    # Without an entity ID the service acts on all fans.
    await hass.services.async_call(DOMAIN, "fan_set_child_lock_on", {}, blocking=True)
    assert fake_fan.writes[-1] == ("child_lock", True)
    assert hass.states.get("switch.ventilator_child_lock").state == STATE_ON

    await hass.services.async_call(
        DOMAIN,
        "fan_set_delay_off",
        {ATTR_ENTITY_ID: FAN, "delay_off_countdown": 60},
        blocking=True,
    )
    assert fake_fan.writes[-1] == ("power_off_time", 60)
    assert hass.states.get("number.ventilator_off_timer").state == "60"

    await hass.services.async_call(
        DOMAIN,
        "fan_set_oscillation_angle",
        {ATTR_ENTITY_ID: FAN, "angle": 60},
        blocking=True,
    )
    assert hass.states.get("select.ventilator_oscillation_angle").state == "60°"

    await hass.services.async_call(
        DOMAIN,
        "fan_set_led_brightness",
        {ATTR_ENTITY_ID: FAN, "brightness": 2},
        blocking=True,
    )
    assert fake_fan.writes[-1] == ("light", False)

    await hass.services.async_call(
        DOMAIN, "fan_set_natural_mode_on", {ATTR_ENTITY_ID: FAN}, blocking=True
    )
    assert fake_fan.writes[-1] == ("mode", 1)
    assert hass.states.get("switch.ventilator_natural_wind").state == STATE_ON

    # A service of a feature the model does not have is ignored, as before.
    await hass.services.async_call(
        DOMAIN, "fan_set_anion_on", {ATTR_ENTITY_ID: FAN}, blocking=True
    )


async def test_feature_entities(hass: HomeAssistant, fake_fan) -> None:
    """Switches, select and number control the fan."""
    await _setup(hass)

    await hass.services.async_call(
        "switch",
        "turn_on",
        {ATTR_ENTITY_ID: "switch.ventilator_child_lock"},
        blocking=True,
    )
    assert fake_fan.writes[-1] == ("child_lock", True)
    assert hass.states.get("switch.ventilator_child_lock").state == STATE_ON
    assert hass.states.get(FAN).attributes["child_lock"] is True

    await hass.services.async_call(
        "switch", "turn_off", {ATTR_ENTITY_ID: "switch.ventilator_led"}, blocking=True
    )
    assert fake_fan.writes[-1] == ("light", False)
    assert hass.states.get("switch.ventilator_led").state == STATE_OFF

    await hass.services.async_call(
        "switch",
        "turn_on",
        {ATTR_ENTITY_ID: "switch.ventilator_natural_wind"},
        blocking=True,
    )
    assert fake_fan.writes[-1] == ("mode", 1)
    assert hass.states.get("switch.ventilator_natural_wind").state == STATE_ON

    await hass.services.async_call(
        "select",
        "select_option",
        {ATTR_ENTITY_ID: "select.ventilator_oscillation_angle", "option": "90°"},
        blocking=True,
    )
    assert fake_fan.writes[-1] == ("swing_mode_angle", 90)
    assert hass.states.get("select.ventilator_oscillation_angle").state == "90°"

    await hass.services.async_call(
        "number",
        "set_value",
        {ATTR_ENTITY_ID: "number.ventilator_off_timer", "value": 45},
        blocking=True,
    )
    assert fake_fan.writes[-1] == ("power_off_time", 45)
    assert hass.states.get("number.ventilator_off_timer").state == "45"


async def test_speed_number(hass: HomeAssistant, fake_fan) -> None:
    """The speed entity shows 0 while off and turns the fan on and off."""
    await _setup(hass)
    speed = "number.ventilator_speed"

    await hass.services.async_call(
        "number", "set_value", {ATTR_ENTITY_ID: speed, "value": 0}, blocking=True
    )
    assert fake_fan.writes[-1] == ("power", False)
    assert hass.states.get(speed).state == "0"
    assert hass.states.get(FAN).state == STATE_OFF

    await hass.services.async_call(
        "number", "set_value", {ATTR_ENTITY_ID: speed, "value": 55}, blocking=True
    )
    assert fake_fan.writes[-2:] == [("power", True), ("fan_speed", 55)]
    assert hass.states.get(speed).state == "55"
    assert hass.states.get(FAN).state == STATE_ON
    assert hass.states.get(FAN).attributes["percentage"] == 55

    # Changes made elsewhere (e.g. by an automation) show up too.
    await hass.services.async_call(
        "fan", "set_percentage", {ATTR_ENTITY_ID: FAN, "percentage": 20}, blocking=True
    )
    assert hass.states.get(speed).state == "20"


async def test_oscillation_switch(hass: HomeAssistant, fake_fan) -> None:
    """Oscillation is a switch of its own."""
    await _setup(hass)
    await hass.services.async_call(
        "switch",
        "turn_on",
        {ATTR_ENTITY_ID: "switch.ventilator_oscillation"},
        blocking=True,
    )
    assert fake_fan.writes[-1] == ("swing_mode", True)
    assert hass.states.get("switch.ventilator_oscillation").state == STATE_ON
    assert hass.states.get(FAN).attributes["oscillating"] is True


async def test_turn_steps_repeat(hass: HomeAssistant, fake_fan) -> None:
    """Every press turns the fan, also several times to the same side."""
    await _setup(hass)

    for _ in range(2):
        await hass.services.async_call(
            "button",
            "press",
            {ATTR_ENTITY_ID: "button.ventilator_turn_left"},
            blocking=True,
        )
    # Left as seen from the front is the fan's own right (2).
    assert [w for w in fake_fan.writes if w[0] == "set_move"] == [
        ("set_move", 0),
        ("set_move", 2),
        ("set_move", 0),
        ("set_move", 2),
    ]

    # The direction control of the fan dialog repeats as well.
    fake_fan.writes.clear()
    for _ in range(2):
        await hass.services.async_call(
            "fan",
            "set_direction",
            {ATTR_ENTITY_ID: FAN, "direction": "forward"},
            blocking=True,
        )
    assert [w for w in fake_fan.writes if w[0] == "set_move"] == [
        ("set_move", 0),
        ("set_move", 2),
        ("set_move", 0),
        ("set_move", 2),
    ]
    assert hass.states.get(FAN).attributes.get("direction") is None

    # A step while oscillating stops the oscillation first.
    fake_fan.state["swing_mode"] = True
    await hass.config_entries.async_entries(DOMAIN)[0].runtime_data.async_refresh()
    fake_fan.writes.clear()
    await hass.services.async_call(
        "button",
        "press",
        {ATTR_ENTITY_ID: "button.ventilator_turn_right"},
        blocking=True,
    )
    assert fake_fan.writes == [("swing_mode", False), ("set_move", 0), ("set_move", 1)]


async def test_command_failure(hass: HomeAssistant, fake_fan) -> None:
    """A failed command is reported to the user."""
    await _setup(hass)
    fake_fan.fail = True
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "switch",
            "turn_off",
            {ATTR_ENTITY_ID: "switch.ventilator_buzzer"},
            blocking=True,
        )
    assert err.value.translation_key == "command_failed"


async def test_polling(hass: HomeAssistant, fake_fan) -> None:
    """All entities are updated by one poll; the interval is an option."""
    await _setup(hass, **{CONF_SCAN_INTERVAL: 10})
    fake_fan.state["buzzer"] = False
    fake_fan.state["fan_speed"] = 80

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("switch.ventilator_buzzer").state == STATE_OFF
    assert hass.states.get(FAN).attributes["percentage"] == 80


async def test_unavailable_after_retries(hass: HomeAssistant, fake_fan) -> None:
    """The fan turns unavailable after the configured number of failed polls."""
    await _setup(hass, **{CONF_RETRIES: 2})
    fake_fan.fail = True

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(FAN).state == STATE_ON

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=62))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(FAN).state == STATE_UNAVAILABLE
    assert hass.states.get("switch.ventilator_buzzer").state == STATE_UNAVAILABLE

    fake_fan.fail = False
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=93))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(FAN).state == STATE_ON
    assert hass.states.get("switch.ventilator_buzzer").state == STATE_ON


async def test_setup_retry(hass: HomeAssistant) -> None:
    """An unreachable fan is set up later."""
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(
        "custom_components.xiaomi_miio_fan.fetch_device_info",
        side_effect=CannotConnectError,
    ):
        await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload(hass: HomeAssistant, fake_fan) -> None:
    """The entry unloads, the services stay registered."""
    entry = await _setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert hass.states.get(FAN).state == STATE_UNAVAILABLE
    assert hass.services.has_service(DOMAIN, "fan_set_buzzer_on")


async def test_yaml_import_keeps_registry_entity(hass: HomeAssistant, fake_fan) -> None:
    """A YAML fan with an auto-detected model keeps its (renamed) entity ID."""
    entity_registry = er.async_get(hass)
    entity_registry.async_get_or_create(
        "fan",
        DOMAIN,
        f"{MODEL_FAN_P33}-{MAC}",
        suggested_object_id="obyvak",
    )

    assert await async_setup_component(
        hass,
        "fan",
        {
            "fan": [
                {
                    "platform": DOMAIN,
                    "name": "Ventilátor",
                    "host": HOST,
                    "token": TOKEN,
                }
            ]
        },
    )
    await hass.async_block_till_done()

    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    entry = entries[0]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.title == "Ventilátor"

    registry_entry = entity_registry.async_get("fan.obyvak")
    assert registry_entry.config_entry_id == entry.entry_id
    assert hass.states.get("fan.obyvak").state == STATE_ON
    assert hass.states.get(FAN) is None

    await hass.services.async_call(
        DOMAIN, "fan_set_buzzer_off", {ATTR_ENTITY_ID: "fan.obyvak"}, blocking=True
    )
    assert fake_fan.writes[-1] == ("buzzer", False)

    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"deprecated_yaml_{HOST}")
    assert issue.translation_key == "deprecated_yaml"


async def test_yaml_import_with_model(hass: HomeAssistant, fake_fan) -> None:
    """A YAML fan with a configured model gets the entity ID of its name."""
    assert await async_setup_component(
        hass,
        "fan",
        {
            "fan": [
                {
                    "platform": DOMAIN,
                    "name": "Ventilátor",
                    "host": HOST,
                    "token": TOKEN,
                    "model": MODEL_FAN_P33,
                    "retries": 3,
                    "scan_interval": 15,
                }
            ]
        },
    )
    await hass.async_block_till_done()

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.options == {CONF_RETRIES: 3, CONF_SCAN_INTERVAL: 15}
    assert hass.states.get(FAN).state == STATE_ON
    assert hass.states.get("switch.ventilator_buzzer").state == STATE_ON


async def test_yaml_import_offline_fan(hass: HomeAssistant, fake_fan) -> None:
    """A fan offline during the import is set up once it responds."""
    with (
        patch(
            "custom_components.xiaomi_miio_fan.config_flow.fetch_device_info",
            side_effect=CannotConnectError,
        ),
        patch(
            "custom_components.xiaomi_miio_fan.fetch_device_info",
            side_effect=CannotConnectError,
        ),
    ):
        assert await async_setup_component(
            hass,
            "fan",
            {
                "fan": [
                    {
                        "platform": DOMAIN,
                        "name": "Ventilátor",
                        "host": HOST,
                        "token": TOKEN,
                    }
                ]
            },
        )
        await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.unique_id is None

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.unique_id == MAC.lower()
    assert entry.data[CONF_MODEL] == MODEL_FAN_P33
    assert entry.data[CONF_MAC] == MAC
    assert hass.states.get(FAN).state == STATE_ON
