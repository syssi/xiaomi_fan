"""Tests of the config flow."""

from __future__ import annotations

import asyncio
from ipaddress import ip_address
import threading
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_IMPORT, SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.xiaomi_miio_fan.cloud import (
    QrLogin,
    XiaomiCloudCaptchaRequiredError,
    XiaomiCloudConnectionError,
    XiaomiCloudInvalidAuthError,
    XiaomiCloudInvalidCodeError,
    XiaomiCloudQrExpiredError,
    XiaomiCloudTwoFactorRequiredError,
)
from custom_components.xiaomi_miio_fan.const import (
    CONF_MAC,
    CONF_MODEL,
    CONF_PRESET_MODES_OVERRIDE,
    CONF_RETRIES,
    CONF_SCAN_INTERVAL,
    DOMAIN,
    MODEL_FAN_P5,
    MODEL_FAN_P33,
)
from custom_components.xiaomi_miio_fan.device import (
    CannotConnectError,
    InvalidTokenError,
)

from .conftest import HOST, MAC, TOKEN, make_info

CLOUD_DEVICES = [
    {
        "did": "123456",
        "name": "Ventilátor obývák",
        "model": MODEL_FAN_P33,
        "localip": HOST,
        "mac": MAC,
        "token": TOKEN,
        "isOnline": True,
    },
    {
        "did": "999",
        "name": "Vysavač",
        "model": "roborock.vacuum.s5",
        "localip": "192.168.0.20",
        "mac": "11:22:33:44:55:66",
        "token": "f" * 32,
    },
]


@pytest.fixture(autouse=True)
def mock_setup_entry():
    """Do not set up the created entries."""
    with patch(
        "custom_components.xiaomi_miio_fan.async_setup_entry", return_value=True
    ) as mock:
        yield mock


@pytest.fixture
def mock_cloud():
    """Patch the Xiaomi cloud client."""
    with patch(
        "custom_components.xiaomi_miio_fan.config_flow.XiaomiCloud", autospec=True
    ) as cloud_class:
        cloud = cloud_class.return_value
        cloud.get_devices.side_effect = lambda server: (
            [dict(device, server=server) for device in CLOUD_DEVICES]
            if server == "de"
            else []
        )
        yield cloud


async def _start(hass: HomeAssistant, step: str):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["qr_login", "cloud_login", "manual"]
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": step}
    )


# ----------------------------------------------------------------------
# Manual
# ----------------------------------------------------------------------


async def test_manual(hass: HomeAssistant, mock_device_info) -> None:
    """Add a fan with IP address and token."""
    result = await _start(hass, "manual")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Mi Smart Standing Fan Pro 2"
    assert result["data"] == {
        CONF_HOST: HOST,
        CONF_TOKEN: TOKEN,
        CONF_MODEL: MODEL_FAN_P33,
        CONF_MAC: MAC,
    }
    assert result["result"].unique_id == MAC.lower()


async def test_manual_name_and_model(hass: HomeAssistant, mock_device_info) -> None:
    """A chosen name and model win over the detected ones."""
    result = await _start(hass, "manual")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_HOST: HOST,
            CONF_TOKEN: TOKEN,
            CONF_NAME: "Ložnice",
            CONF_MODEL: MODEL_FAN_P5,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Ložnice"
    assert result["data"][CONF_MODEL] == MODEL_FAN_P5


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [
        (CannotConnectError, {"base": "cannot_connect"}),
        (InvalidTokenError, {"base": "invalid_token"}),
    ],
)
async def test_manual_errors(hass: HomeAssistant, side_effect, error) -> None:
    """Connection problems are shown and can be fixed."""
    result = await _start(hass, "manual")
    with patch(
        "custom_components.xiaomi_miio_fan.config_flow.fetch_device_info",
        side_effect=side_effect,
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == error

    with patch(
        "custom_components.xiaomi_miio_fan.config_flow.fetch_device_info",
        return_value=make_info(),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_manual_invalid_token_format(hass: HomeAssistant) -> None:
    """The token format is checked before contacting the fan."""
    result = await _start(hass, "manual")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: "abc"}
    )
    assert result["errors"] == {CONF_TOKEN: "invalid_token_format"}


async def test_manual_unsupported_model(hass: HomeAssistant) -> None:
    """A device which is not a supported fan is rejected."""
    result = await _start(hass, "manual")
    with patch(
        "custom_components.xiaomi_miio_fan.config_flow.fetch_device_info",
        return_value=make_info(model="zhimi.airpurifier.m1"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
        )
    assert result["errors"] == {"base": "unsupported_model"}
    assert result["description_placeholders"]["model"] == "zhimi.airpurifier.m1"


async def test_manual_already_configured(hass: HomeAssistant, mock_device_info) -> None:
    """Adding a configured fan again updates its IP address and token."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=MAC.lower(),
        data={CONF_HOST: "192.168.0.2", CONF_TOKEN: "1" * 32},
    )
    entry.add_to_hass(hass)
    result = await _start(hass, "manual")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST
    assert entry.data[CONF_TOKEN] == TOKEN


# ----------------------------------------------------------------------
# Xiaomi account with password
# ----------------------------------------------------------------------


async def test_cloud_login(hass: HomeAssistant, mock_cloud, mock_device_info) -> None:
    """Log in, pick the fan, and the entry is created with its Mi Home name."""
    result = await _start(hass, "cloud_login")
    assert result["step_id"] == "cloud_login"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "martin@example.com", "password": "secret"}
    )
    mock_cloud.login_password.assert_called_once_with("martin@example.com", "secret")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "select_device"
    schema = result["data_schema"].schema
    options = next(iter(schema.values())).config["options"]
    assert [option["value"] for option in options] == ["123456"]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device": "123456"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Ventilátor obývák"
    assert result["data"] == {
        CONF_HOST: HOST,
        CONF_TOKEN: TOKEN,
        CONF_MODEL: MODEL_FAN_P33,
        CONF_MAC: MAC,
    }
    _info, flow_mock, _setup = mock_device_info
    flow_mock.assert_called_with(HOST, TOKEN)


async def test_cloud_login_2fa(
    hass: HomeAssistant, mock_cloud, mock_device_info
) -> None:
    """The e-mail verification code is asked for."""
    mock_cloud.login_password.side_effect = XiaomiCloudTwoFactorRequiredError
    result = await _start(hass, "cloud_login")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "martin@example.com", "password": "secret"}
    )
    assert result["step_id"] == "cloud_2fa"

    mock_cloud.verify_code.side_effect = XiaomiCloudInvalidCodeError
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": "000000"}
    )
    assert result["errors"] == {"base": "invalid_code"}

    mock_cloud.verify_code.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": "123456"}
    )
    mock_cloud.verify_code.assert_called_with("123456")
    assert result["step_id"] == "select_device"


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [
        (XiaomiCloudInvalidAuthError, "invalid_auth"),
        (XiaomiCloudCaptchaRequiredError, "captcha_required"),
        (XiaomiCloudConnectionError, "cloud_connection_error"),
    ],
)
async def test_cloud_login_errors(
    hass: HomeAssistant, mock_cloud, side_effect, error
) -> None:
    """Login errors are shown on the form."""
    mock_cloud.login_password.side_effect = side_effect
    result = await _start(hass, "cloud_login")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "martin@example.com", "password": "secret"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


async def test_cloud_no_fans(hass: HomeAssistant, mock_cloud) -> None:
    """The flow ends when the account has no supported fan."""
    mock_cloud.get_devices.side_effect = lambda server: (
        [{"did": "1", "model": "zhimi.fan.fa1", "token": TOKEN, "mac": MAC}]
        if server == "de"
        else []
    )
    result = await _start(hass, "cloud_login")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "a", "password": "b"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_supported_devices"
    assert result["description_placeholders"] == {"models": "zhimi.fan.fa1"}


async def test_cloud_all_servers_fail(hass: HomeAssistant, mock_cloud) -> None:
    """When no server answers, the cloud error is shown."""
    mock_cloud.get_devices.side_effect = XiaomiCloudConnectionError("offline")
    result = await _start(hass, "cloud_login")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "a", "password": "b"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cloud_connection_error"


async def test_cloud_device_unreachable(hass: HomeAssistant, mock_cloud) -> None:
    """When the IP from the cloud does not answer, the user can correct it."""
    result = await _start(hass, "cloud_login")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "a", "password": "b"}
    )
    with patch(
        "custom_components.xiaomi_miio_fan.config_flow.fetch_device_info",
        side_effect=CannotConnectError,
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device": "123456"}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "cloud_host"
    assert result["errors"] == {"base": "cannot_connect"}
    assert result["description_placeholders"]["token"] == TOKEN

    with patch(
        "custom_components.xiaomi_miio_fan.config_flow.fetch_device_info",
        return_value=make_info(),
    ) as info_mock:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: "192.168.0.77"}
        )
    info_mock.assert_called_once_with("192.168.0.77", TOKEN)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HOST] == "192.168.0.77"


async def test_cloud_all_configured(hass: HomeAssistant, mock_cloud) -> None:
    """Configured fans are not offered again."""
    MockConfigEntry(domain=DOMAIN, unique_id=MAC.lower(), data={}).add_to_hass(hass)
    result = await _start(hass, "cloud_login")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "a", "password": "b"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "all_configured"


# ----------------------------------------------------------------------
# Xiaomi account with QR code
# ----------------------------------------------------------------------


async def test_qr_login(hass: HomeAssistant, mock_cloud, mock_device_info) -> None:
    """The QR code is shown and the flow continues after the login."""
    mock_cloud.qr_start.return_value = QrLogin(
        image_url="https://account.xiaomi.com/qr.png",
        login_url="https://account.xiaomi.com/login",
        timeout=300,
    )
    confirmed = threading.Event()
    # A plain function (not a Mock) runs in a real executor thread.
    mock_cloud.qr_wait = lambda: confirmed.wait(5)

    result = await _start(hass, "qr_login")
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    assert result["progress_action"] == "qr_login"
    assert result["description_placeholders"] == {
        "qr_image": "https://account.xiaomi.com/qr.png",
        "login_url": "https://account.xiaomi.com/login",
    }

    confirmed.set()
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "select_device"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device": "123456"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Ventilátor obývák"


async def test_qr_login_expired(hass: HomeAssistant, mock_cloud) -> None:
    """An expired QR code can be renewed."""
    mock_cloud.qr_start.return_value = QrLogin(
        image_url="https://qr", login_url="https://login", timeout=1
    )
    expired = threading.Event()

    def expire() -> None:
        expired.wait(5)
        raise XiaomiCloudQrExpiredError

    # A plain function (not a Mock) runs in a real executor thread.
    mock_cloud.qr_wait = expire
    result = await _start(hass, "qr_login")
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    flow_id = result["flow_id"]

    expired.set()
    for _ in range(100):
        await asyncio.sleep(0.01)
        flow = hass.config_entries.flow._progress[flow_id]
        if flow.cur_step["type"] is not FlowResultType.SHOW_PROGRESS:
            break
    result = await hass.config_entries.flow.async_configure(flow_id)
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "qr_expired"

    expired.clear()
    result = await hass.config_entries.flow.async_configure(
        flow_id, {"next_step_id": "qr_login"}
    )
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    assert mock_cloud.qr_start.call_count == 2
    hass.config_entries.flow.async_abort(flow_id)
    expired.set()


async def test_qr_login_start_fails(hass: HomeAssistant, mock_cloud) -> None:
    """The flow ends when the QR code can't be requested."""
    mock_cloud.qr_start.side_effect = XiaomiCloudConnectionError
    result = await _start(hass, "qr_login")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cloud_connection_error"


# ----------------------------------------------------------------------
# Discovery
# ----------------------------------------------------------------------


def _zeroconf(
    host: str = HOST, name: str = "dmaker-fan-p33_miio123456"
) -> ZeroconfServiceInfo:
    return ZeroconfServiceInfo(
        ip_address=ip_address(host),
        ip_addresses=[ip_address(host)],
        hostname=f"{name}.local.",
        name=f"{name}._miio._udp.local.",
        port=54321,
        type="_miio._udp.local.",
        properties={"epoch": "1", "mac": MAC.replace(":", "").lower()},
    )


async def test_zeroconf_manual(hass: HomeAssistant, mock_device_info) -> None:
    """A discovered fan only needs its token."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=_zeroconf()
    )
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "discovery_confirm"
    assert result["description_placeholders"]["host"] == HOST

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "manual"}
    )
    assert result["step_id"] == "manual"
    schema_keys = {str(key): key for key in result["data_schema"].schema}
    assert schema_keys[CONF_HOST].description == {"suggested_value": HOST}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_zeroconf_cloud_picks_discovered_fan(
    hass: HomeAssistant, mock_cloud, mock_device_info
) -> None:
    """After the login the discovered fan is used without asking."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=_zeroconf()
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "cloud_login"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "a", "password": "b"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Ventilátor obývák"


async def test_zeroconf_updates_host(hass: HomeAssistant) -> None:
    """A configured fan found at a new IP address gets the new address."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=MAC.lower(),
        data={CONF_HOST: "192.168.0.2", CONF_TOKEN: TOKEN},
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=_zeroconf()
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST


async def test_zeroconf_not_supported(hass: HomeAssistant) -> None:
    """Unsupported fans are ignored."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_ZEROCONF},
        data=_zeroconf(name="zhimi-fan-fa1_miio123"),
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_supported"


# ----------------------------------------------------------------------
# configuration.yaml import
# ----------------------------------------------------------------------


async def test_import(hass: HomeAssistant, mock_device_info) -> None:
    """The YAML options are kept."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_IMPORT},
        data={
            CONF_HOST: HOST,
            CONF_TOKEN: TOKEN,
            CONF_NAME: "Ventilátor",
            CONF_RETRIES: 5,
            CONF_PRESET_MODES_OVERRIDE: [],
            CONF_SCAN_INTERVAL: 10,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Ventilátor"
    assert result["data"] == {
        CONF_HOST: HOST,
        CONF_TOKEN: TOKEN,
        CONF_MODEL: MODEL_FAN_P33,
        CONF_MAC: MAC,
    }
    assert result["options"] == {
        CONF_RETRIES: 5,
        CONF_PRESET_MODES_OVERRIDE: [],
        CONF_SCAN_INTERVAL: 10,
    }
    assert result["result"].unique_id == MAC.lower()

    # The YAML stays until the user removes it: the next start is a no-op.
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_IMPORT},
        data={CONF_HOST: HOST, CONF_TOKEN: TOKEN, CONF_NAME: "Ventilátor"},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_import_offline(hass: HomeAssistant) -> None:
    """A fan that is offline during the import is imported anyway."""
    with patch(
        "custom_components.xiaomi_miio_fan.config_flow.fetch_device_info",
        side_effect=CannotConnectError,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_IMPORT},
            data={CONF_HOST: HOST, CONF_TOKEN: TOKEN, CONF_NAME: "Ventilátor"},
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_HOST: HOST,
        CONF_TOKEN: TOKEN,
        CONF_MODEL: None,
        CONF_MAC: None,
    }
    assert result["result"].unique_id is None


# ----------------------------------------------------------------------
# Reconfigure and options
# ----------------------------------------------------------------------


async def test_reconfigure(hass: HomeAssistant, mock_device_info) -> None:
    """IP address and token can be changed."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=MAC.lower(),
        data={
            CONF_HOST: "192.168.0.2",
            CONF_TOKEN: "1" * 32,
            CONF_MODEL: MODEL_FAN_P33,
            CONF_MAC: MAC,
        },
    )
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_HOST] == HOST
    assert entry.data[CONF_TOKEN] == TOKEN


async def test_reconfigure_wrong_device(hass: HomeAssistant) -> None:
    """Another fan at the new address is refused."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=MAC.lower(),
        data={
            CONF_HOST: "192.168.0.2",
            CONF_TOKEN: TOKEN,
            CONF_MODEL: MODEL_FAN_P33,
            CONF_MAC: MAC,
        },
    )
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    with patch(
        "custom_components.xiaomi_miio_fan.config_flow.fetch_device_info",
        return_value=make_info(mac="00:11:22:33:44:55"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: TOKEN}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
    assert entry.data[CONF_HOST] == "192.168.0.2"


async def test_options(hass: HomeAssistant) -> None:
    """The options are stored."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=MAC.lower(),
        data={
            CONF_HOST: HOST,
            CONF_TOKEN: TOKEN,
            CONF_MODEL: MODEL_FAN_P33,
            CONF_MAC: MAC,
        },
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    schema = {str(key): key for key in result["data_schema"].schema}
    assert schema[CONF_PRESET_MODES_OVERRIDE].default() == [
        "off",
        "Level 1",
        "Level 2",
        "Level 3",
        "Level 4",
    ]

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SCAN_INTERVAL: 15,
            CONF_RETRIES: 3,
            "use_preset_modes_override": True,
            CONF_PRESET_MODES_OVERRIDE: ["Level 1", "Level 4"],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        CONF_SCAN_INTERVAL: 15,
        CONF_RETRIES: 3,
        CONF_PRESET_MODES_OVERRIDE: ["Level 1", "Level 4"],
    }

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_SCAN_INTERVAL: 30, CONF_RETRIES: 20, "use_preset_modes_override": False},
    )
    assert entry.options == {CONF_SCAN_INTERVAL: 30, CONF_RETRIES: 20}
