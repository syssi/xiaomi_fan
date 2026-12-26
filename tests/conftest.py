"""Fixtures of the tests."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from custom_components.xiaomi_miio_fan.const import MODEL_FAN_P33

pytest_plugins = "pytest_homeassistant_custom_component"

HOST = "192.168.0.150"
TOKEN = "0123456789abcdef0123456789abcdef"
MAC = "5C:E5:0C:AA:BB:CC"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable the custom integration in all tests."""
    return


def make_info(model: str = MODEL_FAN_P33, mac: str = MAC) -> MagicMock:
    """Return a fake miio DeviceInfo."""
    info = MagicMock()
    info.model = model
    info.mac_address = mac
    info.firmware_version = "2.1.6"
    info.hardware_version = "esp32"
    return info


@pytest.fixture
def mock_device_info():
    """Patch the device info lookup in the config flow and the setup."""
    info = make_info()
    with (
        patch(
            "custom_components.xiaomi_miio_fan.config_flow.fetch_device_info",
            return_value=info,
        ) as flow_mock,
        patch(
            "custom_components.xiaomi_miio_fan.fetch_device_info",
            return_value=info,
        ) as setup_mock,
    ):
        yield info, flow_mock, setup_mock
