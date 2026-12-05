"""Every text the integration refers to has an English and a Czech translation."""

from __future__ import annotations

import json
from pathlib import Path
import re

import pytest
import yaml

COMPONENT = Path(__file__).parent.parent / "custom_components" / "xiaomi_miio_fan"


def _load(name: str) -> dict:
    return json.loads((COMPONENT / name).read_text(encoding="utf-8"))


STRINGS = _load("strings.json")
TRANSLATIONS = {
    "en": _load("translations/en.json"),
    "cs": _load("translations/cs.json"),
}
FLOW = (COMPONENT / "config_flow.py").read_text(encoding="utf-8")


def _keys(data: dict, prefix: str = "") -> set[str]:
    keys: set[str] = set()
    for key, value in data.items():
        keys.add(f"{prefix}/{key}")
        if isinstance(value, dict):
            keys |= _keys(value, f"{prefix}/{key}")
    return keys


def _placeholders(text: str) -> set[str]:
    return set(re.findall(r"{(\w+)}", text))


def _strings(data: dict, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in data.items():
        if isinstance(value, dict):
            out |= _strings(value, f"{prefix}/{key}")
        else:
            out[f"{prefix}/{key}"] = value
    return out


def test_english_is_strings() -> None:
    """translations/en.json is the source strings.json."""
    assert TRANSLATIONS["en"] == STRINGS


@pytest.mark.parametrize("language", ["cs"])
def test_same_keys_and_placeholders(language: str) -> None:
    """The translation has the same texts with the same placeholders."""
    assert _keys(TRANSLATIONS[language]) == _keys(STRINGS)
    english = _strings(STRINGS)
    for key, text in _strings(TRANSLATIONS[language]).items():
        assert _placeholders(text) == _placeholders(english[key]), key


def test_flow_references() -> None:
    """Steps, errors, abort reasons and progress actions are translated."""
    config = STRINGS["config"]
    for step in set(re.findall(r"(?<!next_)step_id=\"(\w+)\"", FLOW)) - {"init"}:
        assert step in config["step"], step
    for reason in re.findall(r'reason="(\w+)"', FLOW):
        assert reason in config["abort"], reason
    for error in re.findall(r'errors\[[^\]]+\] = "(\w+)"', FLOW):
        assert error in config["error"], error
    for action in re.findall(r'progress_action="(\w+)"', FLOW):
        assert action in config["progress"], action
    for step in ("user", "discovery_confirm"):
        assert set(config["step"][step]["menu_options"]) == {
            "qr_login",
            "cloud_login",
            "manual",
        }
    assert set(config["step"]["qr_expired"]["menu_options"]) == {"qr_login", "manual"}
    assert "init" in STRINGS["options"]["step"]


@pytest.mark.parametrize(
    "platform", ["switch", "select", "number", "button", "sensor", "binary_sensor"]
)
def test_entity_translation_keys(platform: str) -> None:
    """Every translation key of the entities is translated."""
    source = (COMPONENT / f"{platform}.py").read_text(encoding="utf-8")
    keys = set(re.findall(r'translation_key="(\w+)"', source))
    assert keys
    assert keys == set(STRINGS["entity"][platform])


def test_fan_translation_keys() -> None:
    """Both translation keys of the fan entity are translated."""
    source = (COMPONENT / "fan.py").read_text(encoding="utf-8")
    assert '"fan_vertical"' in source
    assert set(STRINGS["entity"]["fan"]) == {"fan", "fan_vertical"}


def test_services() -> None:
    """The services of services.yaml are translated."""
    services = yaml.safe_load((COMPONENT / "services.yaml").read_text(encoding="utf-8"))
    assert set(services) == set(STRINGS["services"])
    for name, service in services.items():
        assert set(service.get("fields", {})) == set(
            STRINGS["services"][name]["fields"]
        )


def test_icons() -> None:
    """Every entity and service has an icon."""
    icons = _load("icons.json")
    for platform, keys in STRINGS["entity"].items():
        assert set(icons["entity"][platform]) == set(keys), platform
    assert set(icons["services"]) == set(STRINGS["services"])
