"""Configure Xiaomi fans from the Home Assistant UI."""

from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_TOKEN
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from miio import Device, DeviceException
import voluptuous as vol

from .fan import CONF_MODEL, DATA_KEY, DEFAULT_NAME, DOMAIN, SUPPORTED_MODELS
from .xiaomi_cloud import (
    REGIONS,
    TOKEN_PATTERN,
    CloudError,
    CloudFan,
    LoginExpiredError,
    QrLogin,
    async_get_cloud_fans,
    async_start_qr_login,
)

MODEL_AUTO = "auto"
CONF_MODEL_OVERRIDE = "model_override"
CONF_REGION = "region"
CONF_CLOUD_DEVICE = "cloud_device"


class XiaomiFanConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a Xiaomi fan using its local address and token."""

    VERSION = 1

    def __init__(self) -> None:
        """Keep in-progress cloud credentials scoped to this flow."""
        self._cloud_login: tuple[QrLogin, str] | None = None
        self._cloud_fans: list[CloudFan] = []
        self._cloud_fan: CloudFan | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose how to configure a fan."""
        return self.async_show_menu(step_id="user", menu_options=["manual", "cloud"])

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a fan using a token the user already has."""
        return await self._async_configure("manual", user_input)

    async def async_step_cloud(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the Xiaomi Home region and request a QR code."""
        if user_input is not None:
            region = user_input[CONF_REGION]
            try:
                login = await async_start_qr_login()
            except CloudError:
                return self._show_region_form(region, "cloud_unavailable")
            self._cloud_login = (login, region)
            return await self.async_step_cloud_login()
        return self._show_region_form()

    def _show_region_form(
        self, region: str | None = None, error: str | None = None
    ) -> ConfigFlowResult:
        """Show the Xiaomi Home region selector."""
        return self.async_show_form(
            step_id="cloud",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_REGION, default=region or vol.UNDEFINED
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=list(REGIONS), translation_key="region"
                        )
                    )
                }
            ),
            errors={"base": error} if error else {},
        )

    async def async_step_cloud_login(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Continue after the user approves the QR login with Xiaomi."""
        if self._cloud_login is None:
            return self._show_region_form()
        login, region = self._cloud_login
        if user_input is None:
            return self._show_qr_form(login)

        try:
            fans = await async_get_cloud_fans(login, region)
        except CloudError as err:
            self._cloud_login = None
            error = (
                "qr_expired"
                if isinstance(err, LoginExpiredError)
                else "cloud_unavailable"
            )
            return self._show_region_form(region, error)

        if fans is None:
            return self._show_qr_form(login, "qr_pending")
        self._cloud_login = None
        if not fans:
            return self._show_region_form(region, "no_cloud_fans")
        self._cloud_fans = fans
        return await self.async_step_cloud_device()

    def _show_qr_form(
        self, login: QrLogin, error: str | None = None
    ) -> ConfigFlowResult:
        """Link the user to Xiaomi's QR code without exposing the poll URL."""
        return self.async_show_form(
            step_id="cloud_login",
            data_schema=vol.Schema({}),
            description_placeholders={"qr_url": str(login.image_url)},
            errors={"base": error} if error else {},
        )

    async def async_step_cloud_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose which fan to add from the authenticated account."""
        if user_input is not None:
            self._cloud_fan = self._cloud_fans[int(user_input[CONF_CLOUD_DEVICE])]
            self._cloud_fans = []
            return await self.async_step_cloud_confirm()

        options: list[SelectOptionDict] = [
            {"value": str(index), "label": f"{fan.name} ({fan.model})"}
            for index, fan in enumerate(self._cloud_fans)
        ]
        return self.async_show_form(
            step_id="cloud_device",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_CLOUD_DEVICE): SelectSelector(
                        SelectSelectorConfig(options=options)
                    )
                }
            ),
        )

    async def async_step_cloud_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the fan's local address using the retrieved token."""
        if self._cloud_fan is None:
            return self._show_region_form()
        if user_input is None:
            return self._show_form(
                "cloud_confirm",
                None,
                {
                    CONF_HOST: self._cloud_fan.host,
                    CONF_NAME: self._cloud_fan.name,
                    CONF_MODEL_OVERRIDE: self._cloud_fan.model,
                },
                {},
            )
        return await self._async_configure("cloud_confirm", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Update the connection details of a configured fan."""
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        if entry is None:
            return self.async_abort(reason="entry_not_found")
        return await self._async_configure("reconfigure", user_input, entry)

    async def _async_configure(
        self,
        step_id: str,
        user_input: dict[str, Any] | None,
        entry: ConfigEntry | None = None,
    ) -> ConfigFlowResult:
        """Validate and store connection settings."""
        if user_input is None:
            return self._show_form(step_id, entry, {}, {})

        host = user_input[CONF_HOST].strip()
        token = user_input.get(CONF_TOKEN, "").strip()
        if step_id == "cloud_confirm" and self._cloud_fan is not None:
            token = self._cloud_fan.token
        elif entry is not None and not token:
            token = entry.data[CONF_TOKEN]

        errors: dict[str, str] = {}
        if not host:
            errors[CONF_HOST] = "invalid_host"
        if not TOKEN_PATTERN.fullmatch(token):
            errors[CONF_TOKEN] = "invalid_token"
        if errors:
            return self._show_form(step_id, entry, user_input, errors)

        try:
            info = await self.hass.async_add_executor_job(Device(host, token).info)
        except (DeviceException, OSError):
            return self._show_form(
                step_id, entry, user_input, {"base": "cannot_connect"}
            )

        override = user_input.get(CONF_MODEL_OVERRIDE, MODEL_AUTO)
        model = info.model if override == MODEL_AUTO else override
        if model not in SUPPORTED_MODELS:
            return self._show_form(
                step_id, entry, user_input, {"base": "unsupported_model"}
            )
        if not info.mac_address:
            return self._show_form(step_id, entry, user_input, {"base": "missing_mac"})

        unique_id = f"{info.model}-{info.mac_address}"
        name = user_input.get(CONF_NAME, DEFAULT_NAME).strip() or DEFAULT_NAME
        data = {
            CONF_HOST: host,
            CONF_NAME: name,
            CONF_TOKEN: token,
            CONF_MODEL: model,
            CONF_MODEL_OVERRIDE: override,
        }
        return await self._async_save_entry(entry, unique_id, data)

    async def _async_save_entry(
        self, entry: ConfigEntry | None, unique_id: str, data: dict[str, str]
    ) -> ConfigFlowResult:
        """Update the same fan or register a new one."""
        host = data[CONF_HOST]
        if entry is not None:
            if entry.unique_id != unique_id:
                return self.async_abort(reason="different_device")
            if host != entry.data[CONF_HOST]:
                self._async_abort_entries_match({CONF_HOST: host})
                if host in self.hass.data.get(DATA_KEY, {}):
                    return self.async_abort(reason="already_configured_yaml")
            return self.async_update_reload_and_abort(
                entry,
                title=data[CONF_NAME],
                data={**entry.data, **data},
                reason="reconfigure_successful",
            )

        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()
        self._async_abort_entries_match({CONF_HOST: host})
        active_fans = self.hass.data.get(DATA_KEY, {})
        if host in active_fans or any(
            fan.unique_id == unique_id for fan in active_fans.values()
        ):
            return self.async_abort(reason="already_configured_yaml")
        return self.async_create_entry(title=data[CONF_NAME], data=data)

    def _show_form(
        self,
        step_id: str,
        entry: ConfigEntry | None,
        user_input: dict[str, Any],
        errors: dict[str, str],
    ) -> ConfigFlowResult:
        """Display the settings without exposing the saved token."""
        defaults = {**(entry.data if entry else {}), **user_input}
        token_field = vol.Required if entry is None else vol.Optional
        fields: dict[vol.Marker, Any] = {
            vol.Required(
                CONF_HOST, default=defaults.get(CONF_HOST, vol.UNDEFINED)
            ): str,
        }
        if step_id != "cloud_confirm":
            fields[token_field(CONF_TOKEN)] = TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            )
        fields.update(
            {
                vol.Optional(
                    CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)
                ): str,
                vol.Optional(
                    CONF_MODEL_OVERRIDE,
                    default=defaults.get(CONF_MODEL_OVERRIDE, MODEL_AUTO),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[MODEL_AUTO, *SUPPORTED_MODELS],
                        translation_key="model_override",
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(fields),
            errors=errors,
        )
