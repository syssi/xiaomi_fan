"""Config flow of the Xiaomi Mi Smart Fan integration."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_TOKEN,
    CONF_USERNAME,
)
from homeassistant.core import callback
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from miio.deviceinfo import DeviceInfo
import voluptuous as vol

from .cloud import (
    QrLogin,
    XiaomiCloud,
    XiaomiCloudCaptchaRequiredError,
    XiaomiCloudConnectionError,
    XiaomiCloudError,
    XiaomiCloudInvalidAuthError,
    XiaomiCloudInvalidCodeError,
    XiaomiCloudQrExpiredError,
    XiaomiCloudTwoFactorRequiredError,
)
from .const import (
    CLOUD_SERVERS,
    CONF_MAC,
    CONF_MODEL,
    CONF_PRESET_MODES_OVERRIDE,
    CONF_RETRIES,
    CONF_SCAN_INTERVAL,
    DEFAULT_NAME,
    DEFAULT_RETRIES,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MODEL_NAMES,
    SUPPORTED_MODELS,
)
from .device import (
    CannotConnectError,
    InvalidTokenError,
    fetch_device_info,
    is_valid_token,
)

_LOGGER = logging.getLogger(__name__)

CONF_CODE = "code"
CONF_DEVICE = "device"
CONF_USE_PRESET_MODES_OVERRIDE = "use_preset_modes_override"

LOGIN_METHODS = ["qr_login", "cloud_login", "manual"]


def _model_selector() -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=[
                SelectOptionDict(value=model, label=f"{name} ({model})")
                for model, name in MODEL_NAMES.items()
            ],
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


def _password_selector() -> TextSelector:
    return TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class XiaomiFanConfigFlow(ConfigFlow, domain=DOMAIN):  # type: ignore[call-arg]
    """Add a Xiaomi fan from the UI."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._cloud: XiaomiCloud | None = None
        self._cloud_devices: list[dict[str, Any]] = []
        self._cloud_device: dict[str, Any] | None = None
        self._qr: QrLogin | None = None
        self._qr_task: asyncio.Task[None] | None = None
        self._discovered_host: str | None = None
        self._discovered_mac: str | None = None
        self._discovered_model: str | None = None

    @callback
    def async_remove(self) -> None:
        """Stop a running QR code login when the flow is closed."""
        if self._cloud is not None:
            self._cloud.cancel()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> XiaomiFanOptionsFlow:
        """Return the options flow."""
        return XiaomiFanOptionsFlow()

    # ------------------------------------------------------------------
    # Entry points
    # ------------------------------------------------------------------

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose how to add the fan."""
        return self.async_show_menu(step_id="user", menu_options=LOGIN_METHODS)

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle a fan found in the network."""
        name = discovery_info.name or ""
        host = discovery_info.host
        mac = discovery_info.properties.get("mac")
        if mac is None and (
            match := re.search(r"mac=(\w+)", discovery_info.properties.get("poch", ""))
        ):
            mac = match.group(1)
        if not name or not host or not mac:
            return self.async_abort(reason="not_xiaomi_miio")

        model = name.split("_miio")[0].replace("-", ".")
        if model not in SUPPORTED_MODELS:
            return self.async_abort(reason="not_supported")

        await self.async_set_unique_id(format_mac(mac))
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        # Entries imported from YAML while the fan was offline have no
        # unique ID yet.
        self._async_abort_entries_match({CONF_HOST: host})

        self._discovered_host = host
        self._discovered_mac = mac
        self._discovered_model = model
        self.context["title_placeholders"] = {"name": f"{MODEL_NAMES[model]} ({host})"}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose how to get the token of a discovered fan."""
        return self.async_show_menu(
            step_id="discovery_confirm",
            menu_options=LOGIN_METHODS,
            description_placeholders={
                "model": f"{MODEL_NAMES.get(self._discovered_model or '', '')} "
                f"({self._discovered_model})",
                "host": self._discovered_host or "",
            },
        )

    # ------------------------------------------------------------------
    # Xiaomi account: QR code
    # ------------------------------------------------------------------

    async def async_step_qr_login(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Log in by scanning a QR code with the Xiaomi Home app."""
        if self._qr_task is None:
            self._cloud = XiaomiCloud()
            try:
                self._qr = await self.hass.async_add_executor_job(self._cloud.qr_start)
            except XiaomiCloudError as err:
                _LOGGER.warning("Unable to start the QR code login: %s", err)
                return self.async_abort(reason="cloud_connection_error")
            self._qr_task = self.hass.async_create_task(
                self._async_qr_login_and_fetch_devices()
            )

        if not self._qr_task.done():
            assert self._qr is not None
            return self.async_show_progress(
                step_id="qr_login",
                progress_action="qr_login",
                progress_task=self._qr_task,
                description_placeholders={
                    "qr_image": self._qr.image_url,
                    "login_url": self._qr.login_url,
                },
            )

        task, self._qr_task = self._qr_task, None
        try:
            task.result()
        except XiaomiCloudQrExpiredError:
            return self.async_show_progress_done(next_step_id="qr_expired")
        except XiaomiCloudError as err:
            _LOGGER.warning("QR code login failed: %s", err)
            return self.async_show_progress_done(next_step_id="cloud_error")
        return self.async_show_progress_done(next_step_id="select_device")

    async def _async_qr_login_and_fetch_devices(self) -> None:
        assert self._cloud is not None
        await self.hass.async_add_executor_job(self._cloud.qr_wait)
        await self._async_fetch_cloud_devices()

    async def async_step_qr_expired(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Offer a new QR code."""
        return self.async_show_menu(
            step_id="qr_expired", menu_options=["qr_login", "manual"]
        )

    async def async_step_cloud_error(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Abort after a failed cloud request."""
        return self.async_abort(reason="cloud_connection_error")

    # ------------------------------------------------------------------
    # Xiaomi account: username and password
    # ------------------------------------------------------------------

    async def async_step_cloud_login(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Log in with the Xiaomi account credentials."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._cloud = XiaomiCloud()
            try:
                await self.hass.async_add_executor_job(
                    self._cloud.login_password,
                    user_input[CONF_USERNAME].strip(),
                    user_input[CONF_PASSWORD],
                )
            except XiaomiCloudTwoFactorRequiredError:
                return await self.async_step_cloud_2fa()
            except XiaomiCloudCaptchaRequiredError:
                errors["base"] = "captcha_required"
            except XiaomiCloudInvalidAuthError:
                errors["base"] = "invalid_auth"
            except XiaomiCloudError as err:
                _LOGGER.warning("Xiaomi account login failed: %s", err)
                errors["base"] = "cloud_connection_error"
            else:
                return await self._async_cloud_logged_in()

        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): _password_selector(),
            }
        )
        return self.async_show_form(
            step_id="cloud_login",
            data_schema=self.add_suggested_values_to_schema(
                schema,
                {CONF_USERNAME: user_input[CONF_USERNAME]} if user_input else {},
            ),
            errors=errors,
        )

    async def async_step_cloud_2fa(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the code Xiaomi sent by e-mail."""
        errors: dict[str, str] = {}
        if user_input is not None:
            assert self._cloud is not None
            try:
                await self.hass.async_add_executor_job(
                    self._cloud.verify_code, user_input[CONF_CODE]
                )
            except XiaomiCloudInvalidCodeError:
                errors["base"] = "invalid_code"
            except XiaomiCloudError as err:
                _LOGGER.warning("Xiaomi account verification failed: %s", err)
                errors["base"] = "cloud_connection_error"
            else:
                return await self._async_cloud_logged_in()

        return self.async_show_form(
            step_id="cloud_2fa",
            data_schema=vol.Schema({vol.Required(CONF_CODE): str}),
            errors=errors,
        )

    async def _async_cloud_logged_in(self) -> ConfigFlowResult:
        try:
            await self._async_fetch_cloud_devices()
        except XiaomiCloudError as err:
            _LOGGER.warning("Unable to fetch the devices: %s", err)
            return self.async_abort(reason="cloud_connection_error")
        return await self.async_step_select_device()

    async def _async_fetch_cloud_devices(self) -> None:
        """Collect the devices of all homes on all Xiaomi servers."""
        assert self._cloud is not None
        results = await asyncio.gather(
            *(
                self.hass.async_add_executor_job(self._cloud.get_devices, server)
                for server in CLOUD_SERVERS
            ),
            return_exceptions=True,
        )
        devices: dict[str, dict[str, Any]] = {}
        errors: list[BaseException] = []
        for server, result in zip(CLOUD_SERVERS, results, strict=True):
            if isinstance(result, BaseException):
                _LOGGER.debug("Fetching the devices from %s failed: %s", server, result)
                errors.append(result)
                continue
            for device in result:
                devices.setdefault(str(device["did"]), device)
        if not devices and len(errors) == len(CLOUD_SERVERS):
            raise XiaomiCloudConnectionError(str(errors[0]))
        self._cloud_devices = list(devices.values())
        _LOGGER.debug(
            "Devices found in the Xiaomi account: %s",
            [
                (device.get("model"), device.get("localip"))
                for device in devices.values()
            ],
        )

    # ------------------------------------------------------------------
    # Device selection
    # ------------------------------------------------------------------

    async def async_step_select_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick one of the fans of the account."""
        supported = [
            device
            for device in self._cloud_devices
            if device.get("model") in SUPPORTED_MODELS and device.get("token")
        ]

        if self._discovered_mac:
            discovered_mac = format_mac(self._discovered_mac)
            for device in supported:
                if format_mac(device.get("mac") or "") == discovered_mac:
                    return await self._async_use_cloud_device(device)

        configured = {
            entry.unique_id
            for entry in self._async_current_entries(include_ignore=False)
        }
        available = [
            device
            for device in supported
            if format_mac(device.get("mac") or "") not in configured
        ]
        if not available:
            if supported:
                return self.async_abort(reason="all_configured")
            fans = sorted(
                {
                    device["model"]
                    for device in self._cloud_devices
                    if ".fan." in device.get("model", "")
                }
            )
            return self.async_abort(
                reason="no_supported_devices",
                description_placeholders={"models": ", ".join(fans) or "-"},
            )

        if user_input is not None and CONF_DEVICE in user_input:
            for device in available:
                if str(device["did"]) == user_input[CONF_DEVICE]:
                    return await self._async_use_cloud_device(device)

        options = [
            SelectOptionDict(
                value=str(device["did"]),
                label=(
                    f"{device.get('name') or MODEL_NAMES[device['model']]} - "
                    f"{MODEL_NAMES[device['model']]}, "
                    f"{device.get('localip') or '?'}"
                    + ("" if device.get("isOnline", True) else " (offline)")
                ),
            )
            for device in available
        ]
        return self.async_show_form(
            step_id="select_device",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_DEVICE, default=options[0]["value"]
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=options, mode=SelectSelectorMode.LIST
                        )
                    )
                }
            ),
        )

    async def _async_use_cloud_device(self, device: dict[str, Any]) -> ConfigFlowResult:
        self._cloud_device = device
        if mac := device.get("mac"):
            await self.async_set_unique_id(format_mac(mac), raise_on_progress=False)
            updates = {CONF_TOKEN: device["token"]}
            if host := (self._discovered_host or device.get("localip")):
                updates[CONF_HOST] = host
            self._abort_if_unique_id_configured(updates=updates)
        return await self.async_step_cloud_host()

    async def async_step_cloud_host(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Connect to the selected fan, ask for its IP if needed."""
        device = self._cloud_device
        assert device is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
        else:
            host = self._discovered_host or device.get("localip") or ""

        if host:
            try:
                info = await self.hass.async_add_executor_job(
                    fetch_device_info, host, device["token"]
                )
            except CannotConnectError:
                errors["base"] = "cannot_connect"
            except InvalidTokenError:
                errors["base"] = "invalid_token"
            else:
                model = (
                    info.model if info.model in SUPPORTED_MODELS else device["model"]
                )
                return await self._async_create_entry(
                    device.get("name") or MODEL_NAMES[model],
                    host,
                    device["token"],
                    model,
                    info,
                )

        return self.async_show_form(
            step_id="cloud_host",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_HOST): str}), {CONF_HOST: host}
            ),
            errors=errors,
            description_placeholders={
                "name": device.get("name") or device["model"],
                "token": device["token"],
            },
        )

    # ------------------------------------------------------------------
    # Manual setup
    # ------------------------------------------------------------------

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add the fan with its IP address and token."""
        errors: dict[str, str] = {}
        placeholders = {"model": ""}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            token = user_input[CONF_TOKEN].strip()
            if not is_valid_token(token):
                errors[CONF_TOKEN] = "invalid_token_format"
            else:
                try:
                    info = await self.hass.async_add_executor_job(
                        fetch_device_info, host, token
                    )
                except CannotConnectError:
                    errors["base"] = "cannot_connect"
                except InvalidTokenError:
                    errors["base"] = "invalid_token"
                else:
                    model = user_input.get(CONF_MODEL) or info.model
                    if model not in SUPPORTED_MODELS:
                        errors["base"] = "unsupported_model"
                        placeholders["model"] = str(model)
                    else:
                        return await self._async_create_entry(
                            user_input.get(CONF_NAME) or MODEL_NAMES[model],
                            host,
                            token,
                            model,
                            info,
                        )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_TOKEN): _password_selector(),
                vol.Optional(CONF_NAME): str,
                vol.Optional(CONF_MODEL): _model_selector(),
            }
        )
        suggested = dict(user_input) if user_input else {}
        if not suggested and self._discovered_host:
            suggested = {CONF_HOST: self._discovered_host}
        return self.async_show_form(
            step_id="manual",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def _async_create_entry(
        self, title: str, host: str, token: str, model: str, info: DeviceInfo
    ) -> ConfigFlowResult:
        mac = info.mac_address
        if mac:
            await self.async_set_unique_id(format_mac(mac), raise_on_progress=False)
            self._abort_if_unique_id_configured(
                updates={CONF_HOST: host, CONF_TOKEN: token}
            )
        return self.async_create_entry(
            title=title,
            data={CONF_HOST: host, CONF_TOKEN: token, CONF_MODEL: model, CONF_MAC: mac},
        )

    # ------------------------------------------------------------------
    # configuration.yaml
    # ------------------------------------------------------------------

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Import a fan configured in configuration.yaml."""
        host: str = import_data[CONF_HOST]
        token: str = import_data[CONF_TOKEN]
        self._async_abort_entries_match({CONF_TOKEN: token})

        model: str | None = import_data.get(CONF_MODEL)
        mac: str | None = None
        try:
            info = await self.hass.async_add_executor_job(
                fetch_device_info, host, token
            )
        except (CannotConnectError, InvalidTokenError) as err:
            # Imported anyway; model and MAC are completed once it responds.
            _LOGGER.warning(
                "The fan %s (%s) does not respond yet (%s); it is imported and "
                "set up as soon as it is reachable",
                import_data.get(CONF_NAME, DEFAULT_NAME),
                host,
                err,
            )
        else:
            mac = info.mac_address
            model = model or info.model
            if model not in SUPPORTED_MODELS:
                return self.async_abort(reason="unsupported_model")
            if mac:
                await self.async_set_unique_id(format_mac(mac))
                self._abort_if_unique_id_configured(
                    updates={CONF_HOST: host, CONF_TOKEN: token}
                )

        options: dict[str, Any] = {
            CONF_RETRIES: import_data.get(CONF_RETRIES, DEFAULT_RETRIES)
        }
        if import_data.get(CONF_PRESET_MODES_OVERRIDE) is not None:
            options[CONF_PRESET_MODES_OVERRIDE] = list(
                import_data[CONF_PRESET_MODES_OVERRIDE]
            )
        if import_data.get(CONF_SCAN_INTERVAL) is not None:
            options[CONF_SCAN_INTERVAL] = int(import_data[CONF_SCAN_INTERVAL])

        return self.async_create_entry(
            title=import_data.get(CONF_NAME, DEFAULT_NAME),
            data={CONF_HOST: host, CONF_TOKEN: token, CONF_MODEL: model, CONF_MAC: mac},
            options=options,
        )

    # ------------------------------------------------------------------
    # Changing IP address or token
    # ------------------------------------------------------------------

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the IP address or the token of a configured fan."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            token = user_input[CONF_TOKEN].strip()
            if not is_valid_token(token):
                errors[CONF_TOKEN] = "invalid_token_format"
            else:
                try:
                    info = await self.hass.async_add_executor_job(
                        fetch_device_info, host, token
                    )
                except CannotConnectError:
                    errors["base"] = "cannot_connect"
                except InvalidTokenError:
                    errors["base"] = "invalid_token"
                else:
                    unique_id = entry.unique_id
                    if info.mac_address:
                        await self.async_set_unique_id(format_mac(info.mac_address))
                        if unique_id is not None:
                            self._abort_if_unique_id_mismatch(reason="wrong_device")
                        unique_id = format_mac(info.mac_address)
                    return self.async_update_reload_and_abort(
                        entry,
                        unique_id=unique_id,
                        data_updates={
                            CONF_HOST: host,
                            CONF_TOKEN: token,
                            CONF_MODEL: entry.data.get(CONF_MODEL) or info.model,
                            CONF_MAC: entry.data.get(CONF_MAC) or info.mac_address,
                        },
                    )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_TOKEN): _password_selector(),
            }
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input or dict(entry.data)
            ),
            errors=errors,
        )


class XiaomiFanOptionsFlow(OptionsFlow):
    """Options of a fan."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            options: dict[str, Any] = {
                CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                CONF_RETRIES: int(user_input[CONF_RETRIES]),
            }
            if user_input.get(CONF_USE_PRESET_MODES_OVERRIDE):
                options[CONF_PRESET_MODES_OVERRIDE] = list(
                    user_input.get(CONF_PRESET_MODES_OVERRIDE) or []
                )
            return self.async_create_entry(data=options)

        current = self.config_entry.options
        override = current.get(CONF_PRESET_MODES_OVERRIDE)
        default_presets = self._default_preset_modes()
        preset_options = list(dict.fromkeys([*default_presets, *(override or [])]))
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=current.get(
                        CONF_SCAN_INTERVAL, int(DEFAULT_SCAN_INTERVAL.total_seconds())
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=5,
                        max=3600,
                        step=1,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_RETRIES, default=current.get(CONF_RETRIES, DEFAULT_RETRIES)
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1, max=100, step=1, mode=NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_USE_PRESET_MODES_OVERRIDE, default=override is not None
                ): BooleanSelector(),
                vol.Optional(
                    CONF_PRESET_MODES_OVERRIDE,
                    default=override if override is not None else default_presets,
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=preset_options, multiple=True, custom_value=True
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)

    def _default_preset_modes(self) -> list[str]:
        """Return the preset modes the fan offers without an override."""
        # Imported here to keep the config flow light until it is needed.
        from .fan import create_fan_entity  # noqa: PLC0415

        model = self.config_entry.data.get(CONF_MODEL)
        if not model:
            return []
        try:
            entity = create_fan_entity("", "127.0.0.1", "0" * 32, model, None)
            return list(entity.preset_modes or []) if entity else []
        except Exception:
            _LOGGER.debug("Unable to determine the preset modes of %s", model)
            return []
