"""Minimal Xiaomi cloud client used to look up the tokens of the fans.

The login and the device listing follow the logic of the Xiaomi Cloud Tokens
Extractor (https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor,
MIT license), which is maintained and works with the current Xiaomi account
login, including the e-mail verification (2FA) and the QR code login.

All methods are blocking and have to be run in an executor.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import json
import logging
import os
import random
import re
import threading
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests

_LOGGER = logging.getLogger(__name__)

ACCOUNT_URL = "https://account.xiaomi.com"
STS_CALLBACK = "https://sts.api.io.mi.com/sts"
REQUEST_TIMEOUT = 20
QR_POLL_TIMEOUT = 10


class XiaomiCloudError(Exception):
    """Base class of the Xiaomi cloud errors."""


class XiaomiCloudConnectionError(XiaomiCloudError):
    """The Xiaomi cloud could not be reached or answered unexpectedly."""


class XiaomiCloudInvalidAuthError(XiaomiCloudError):
    """The username or password is wrong."""


class XiaomiCloudCaptchaRequiredError(XiaomiCloudError):
    """Xiaomi asks for a captcha, which can't be solved here."""


class XiaomiCloudTwoFactorRequiredError(XiaomiCloudError):
    """Xiaomi sent a verification code to the e-mail address of the account."""


class XiaomiCloudInvalidCodeError(XiaomiCloudError):
    """The verification code is wrong or expired."""


class XiaomiCloudQrExpiredError(XiaomiCloudError):
    """The QR code was not confirmed in time."""


@dataclass
class QrLogin:
    """Data needed to show the QR code login."""

    image_url: str
    login_url: str
    timeout: int


def _rc4(key: bytes, data: bytes) -> bytes:
    """RC4 with the first 1024 bytes of the keystream dropped."""
    state = list(range(256))
    j = 0
    for i in range(256):
        j = (j + state[i] + key[i % len(key)]) & 0xFF
        state[i], state[j] = state[j], state[i]
    i = j = 0
    out = bytearray()
    for position in range(1024 + len(data)):
        i = (i + 1) & 0xFF
        j = (j + state[i]) & 0xFF
        state[i], state[j] = state[j], state[i]
        if position >= 1024:
            out.append(data[position - 1024] ^ state[(state[i] + state[j]) & 0xFF])
    return bytes(out)


def _to_json(text: str) -> dict[str, Any]:
    """Parse a Xiaomi account response."""
    try:
        return json.loads(text.replace("&&&START&&&", ""))
    except ValueError as err:
        raise XiaomiCloudConnectionError(
            f"Unexpected response from Xiaomi: {text[:200]}"
        ) from err


def _generate_agent() -> str:
    agent_id = "".join(chr(random.randint(65, 69)) for _ in range(13))
    random_text = "".join(chr(random.randint(97, 122)) for _ in range(18))
    return f"{random_text}-{agent_id} APP/com.xiaomi.mihome APPV/10.5.201"


def _generate_device_id() -> str:
    return "".join(chr(random.randint(97, 122)) for _ in range(6))


def _api_url(server: str) -> str:
    return "https://" + ("" if server == "cn" else f"{server}.") + "api.io.mi.com/app"


class XiaomiCloud:
    """Xiaomi account session."""

    def __init__(self) -> None:
        """Initialize the session."""
        self._agent = _generate_agent()
        self._device_id = _generate_device_id()
        self._session = requests.Session()
        self._ssecurity: str | None = None
        self.user_id: str | None = None
        self._service_token: str | None = None
        self._location: str | None = None
        self._username: str | None = None
        self._password_hash: str | None = None
        self._sign: str | None = None
        self._2fa_context: str | None = None
        self._qr_long_polling_url: str | None = None
        self._qr_deadline: float = 0
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        """Stop waiting for a QR code login (thread safe)."""
        self._cancelled.set()

    @property
    def logged_in(self) -> bool:
        """Return True when the session can call the device API."""
        return bool(self._ssecurity and self._service_token and self.user_id)

    def _request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        kwargs.setdefault("timeout", REQUEST_TIMEOUT)
        try:
            return self._session.request(method, url, **kwargs)
        except requests.RequestException as err:
            raise XiaomiCloudConnectionError(str(err)) from err

    def _cookie(self, name: str, domain: str | None = None) -> str | None:
        """Return a session cookie, tolerating duplicates on several domains."""
        for cookie in self._session.cookies:
            if cookie.name == name and (domain is None or cookie.domain == domain):
                return cookie.value
        return None

    def _form_headers(self) -> dict[str, str]:
        return {
            "User-Agent": self._agent,
            "Content-Type": "application/x-www-form-urlencoded",
        }

    # ------------------------------------------------------------------
    # Login with username and password
    # ------------------------------------------------------------------

    def login_password(self, username: str, password: str) -> None:
        """Log in with the username (e-mail, phone or user ID) and password.

        Raises XiaomiCloudTwoFactorRequiredError when Xiaomi sent a verification
        code by e-mail; continue with verify_code() then.
        """
        self._username = username
        self._password_hash = hashlib.md5(password.encode()).hexdigest().upper()
        for domain in ("mi.com", "xiaomi.com"):
            self._session.cookies.set("sdkVersion", "accountsdk-18.8.15", domain=domain)
            self._session.cookies.set("deviceId", self._device_id, domain=domain)

        self._login_step_1()
        if not self._ssecurity:
            self._login_step_2()
        self._login_step_3()

    def _login_step_1(self) -> None:
        response = self._request(
            "GET",
            f"{ACCOUNT_URL}/pass/serviceLogin?sid=xiaomiio&_json=true",
            headers=self._form_headers(),
            cookies={"userId": self._username or ""},
        )
        data = _to_json(response.text)
        if response.status_code != 200:
            raise XiaomiCloudConnectionError(
                f"Login step 1: HTTP {response.status_code}"
            )
        if "_sign" in data:
            self._sign = data["_sign"]
            return
        if "ssecurity" in data:
            self._store_login(data)
            return
        raise XiaomiCloudInvalidAuthError("Unknown username")

    def _login_step_2(self) -> None:
        fields = {
            "sid": "xiaomiio",
            "hash": self._password_hash,
            "callback": STS_CALLBACK,
            "qs": "%3Fsid%3Dxiaomiio%26_json%3Dtrue",
            "user": self._username,
            "_sign": self._sign,
            "_json": "true",
        }
        response = self._request(
            "POST",
            f"{ACCOUNT_URL}/pass/serviceLoginAuth2",
            headers=self._form_headers(),
            params=fields,
            allow_redirects=False,
        )
        if response.status_code != 200:
            raise XiaomiCloudConnectionError(
                f"Login step 2: HTTP {response.status_code}"
            )
        data = _to_json(response.text)
        _LOGGER.debug("Login step 2 response code: %s", data.get("code"))

        if data.get("captchaUrl"):
            raise XiaomiCloudCaptchaRequiredError

        if len(str(data.get("ssecurity") or "")) > 4:
            self._store_login(data)
            return

        if data.get("notificationUrl"):
            self._start_2fa(data["notificationUrl"])
            raise XiaomiCloudTwoFactorRequiredError

        raise XiaomiCloudInvalidAuthError(f"Login failed with code {data.get('code')}")

    def _login_step_3(self, headers: dict[str, str] | None = None) -> None:
        if self._service_token:
            return
        if not self._location:
            raise XiaomiCloudConnectionError("Login did not return a location")
        response = self._request(
            "GET", self._location, headers=headers or self._form_headers()
        )
        if response.status_code != 200:
            raise XiaomiCloudConnectionError(
                f"Login step 3: HTTP {response.status_code}"
            )
        self._service_token = response.cookies.get("serviceToken") or self._cookie(
            "serviceToken"
        )
        if not self._service_token:
            raise XiaomiCloudConnectionError("No service token received")

    def _store_login(self, data: dict[str, Any]) -> None:
        self._ssecurity = data["ssecurity"]
        self.user_id = str(data.get("userId") or self.user_id or "") or None
        self._location = data.get("location") or self._location

    # ------------------------------------------------------------------
    # E-mail verification (2FA)
    # ------------------------------------------------------------------

    def _start_2fa(self, notification_url: str) -> None:
        headers = self._form_headers()
        self._request("GET", notification_url, headers=headers)
        query = parse_qs(urlparse(notification_url).query)
        if "context" not in query:
            raise XiaomiCloudConnectionError("Verification URL without context")
        self._2fa_context = query["context"][0]
        self._request(
            "GET",
            f"{ACCOUNT_URL}/identity/list",
            params={
                "sid": "xiaomiio",
                "context": self._2fa_context,
                "_locale": "en_US",
            },
            headers=headers,
        )
        response = self._request(
            "POST",
            f"{ACCOUNT_URL}/identity/auth/sendEmailTicket",
            params={
                "_dc": str(int(time.time() * 1000)),
                "sid": "xiaomiio",
                "context": self._2fa_context,
                "mask": "0",
                "_locale": "en_US",
            },
            data={
                "retry": "0",
                "icode": "",
                "_json": "true",
                "ick": self._cookie("ick") or "",
            },
            headers=headers,
        )
        _LOGGER.debug("sendEmailTicket: HTTP %s", response.status_code)

    def verify_code(self, code: str) -> None:
        """Finish the login with the code from the verification e-mail."""
        if not self._2fa_context:
            raise XiaomiCloudConnectionError("No verification in progress")
        headers = self._form_headers()
        response = self._request(
            "POST",
            f"{ACCOUNT_URL}/identity/auth/verifyEmail",
            params={
                "_flag": "8",
                "_json": "true",
                "sid": "xiaomiio",
                "context": self._2fa_context,
                "mask": "0",
                "_locale": "en_US",
            },
            data={
                "_flag": "8",
                "ticket": code.strip(),
                "trust": "false",
                "_json": "true",
                "ick": self._cookie("ick") or "",
            },
            headers=headers,
        )
        if response.status_code != 200:
            raise XiaomiCloudInvalidCodeError(
                f"verifyEmail: HTTP {response.status_code}"
            )

        finish_location: str | None = None
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            if data.get("code") not in (None, 0):
                raise XiaomiCloudInvalidCodeError(
                    f"verifyEmail code {data.get('code')}"
                )
            finish_location = data.get("location")
        else:
            finish_location = response.headers.get("Location")
            if not finish_location and response.text:
                match = re.search(
                    r"https://account\.xiaomi\.com/identity/result/check\?[^\"']+",
                    response.text,
                )
                if match:
                    finish_location = match.group(0)

        if not finish_location:
            check = self._request(
                "GET",
                f"{ACCOUNT_URL}/identity/result/check",
                params={
                    "sid": "xiaomiio",
                    "context": self._2fa_context,
                    "_locale": "en_US",
                },
                headers=headers,
                allow_redirects=False,
            )
            if check.status_code in (301, 302) and check.headers.get("Location"):
                finish_location = (
                    check.url
                    if "serviceLoginAuth2/end" in check.url
                    else check.headers["Location"]
                )
        if not finish_location:
            raise XiaomiCloudInvalidCodeError("Unable to determine the finish location")

        if "identity/result/check" in finish_location:
            check = self._request(
                "GET", finish_location, headers=headers, allow_redirects=False
            )
            end_url = check.headers.get("Location")
        else:
            end_url = finish_location
        if not end_url:
            raise XiaomiCloudConnectionError("Missing the login end URL")

        end = self._request("GET", end_url, headers=headers, allow_redirects=False)
        if end.status_code == 200 and "Xiaomi Account - Tips" in end.text:
            end = self._request("GET", end_url, headers=headers, allow_redirects=False)

        if pragma := end.headers.get("extension-pragma"):
            try:
                if ssecurity := json.loads(pragma).get("ssecurity"):
                    self._ssecurity = ssecurity
            except ValueError:
                _LOGGER.debug("Unable to parse extension-pragma")
        if not self._ssecurity:
            raise XiaomiCloudConnectionError("Login did not return ssecurity")

        sts_url = end.headers.get("Location")
        if not sts_url and end.text:
            index = end.text.find(STS_CALLBACK)
            if index != -1:
                stop = end.text.find('"', index)
                sts_url = end.text[index : stop if stop != -1 else index + 300]
        if not sts_url:
            raise XiaomiCloudConnectionError("Login did not return the STS URL")

        sts = self._request("GET", sts_url, headers=headers, allow_redirects=True)
        if sts.status_code != 200:
            raise XiaomiCloudConnectionError(f"STS: HTTP {sts.status_code}")
        self._service_token = self._cookie(
            "serviceToken", ".sts.api.io.mi.com"
        ) or self._cookie("serviceToken")
        if not self._service_token:
            raise XiaomiCloudConnectionError("No service token received")
        self.user_id = (
            self.user_id
            or self._cookie("userId", ".xiaomi.com")
            or self._cookie("userId", ".sts.api.io.mi.com")
        )
        if not self.user_id:
            raise XiaomiCloudConnectionError("No user ID received")

    # ------------------------------------------------------------------
    # QR code login
    # ------------------------------------------------------------------

    def qr_start(self) -> QrLogin:
        """Request a QR code which can be scanned with the Xiaomi Home app."""
        response = self._request(
            "GET",
            f"{ACCOUNT_URL}/longPolling/loginUrl",
            params={
                "_qrsize": "480",
                "qs": "%3Fsid%3Dxiaomiio%26_json%3Dtrue",
                "callback": STS_CALLBACK,
                "_hasLogo": "false",
                "sid": "xiaomiio",
                "serviceParam": "",
                "_locale": "en_GB",
                "_dc": str(int(time.time() * 1000)),
            },
        )
        if response.status_code != 200:
            raise XiaomiCloudConnectionError(f"QR login: HTTP {response.status_code}")
        data = _to_json(response.text)
        if "qr" not in data or "lp" not in data:
            raise XiaomiCloudConnectionError("QR login: unexpected response")
        self._qr_long_polling_url = data["lp"]
        timeout = int(data.get("timeout") or 300)
        self._qr_deadline = time.monotonic() + timeout
        return QrLogin(
            image_url=self._qr_image(data["qr"]),
            login_url=data["loginUrl"],
            timeout=timeout,
        )

    def _qr_image(self, url: str) -> str:
        """Return the QR code as data URL, so the browser needs no cookies."""
        try:
            response = self._session.get(url, timeout=REQUEST_TIMEOUT)
        except requests.RequestException as err:
            _LOGGER.debug("Unable to download the QR code: %s", err)
            return url
        content_type = response.headers.get("Content-Type", "image/png").split(";")[0]
        if response.status_code != 200 or not content_type.startswith("image/"):
            return url
        encoded = base64.b64encode(response.content).decode()
        return f"data:{content_type};base64,{encoded}"

    def qr_wait(self) -> None:
        """Block until the QR code login is confirmed, raise when it expires."""
        if not self._qr_long_polling_url:
            raise XiaomiCloudConnectionError("No QR login in progress")
        while True:
            if self._cancelled.is_set() or time.monotonic() > self._qr_deadline:
                raise XiaomiCloudQrExpiredError
            try:
                response = self._session.get(
                    self._qr_long_polling_url, timeout=QR_POLL_TIMEOUT
                )
            except requests.Timeout:
                continue
            except requests.RequestException as err:
                raise XiaomiCloudConnectionError(str(err)) from err
            if response.status_code == 200:
                break
            _LOGGER.debug("QR long polling: HTTP %s", response.status_code)
            self._cancelled.wait(1)

        data = _to_json(response.text)
        if "ssecurity" not in data or "location" not in data:
            raise XiaomiCloudConnectionError("QR login: unexpected response")
        self._store_login(data)
        self._login_step_3({"content-type": "application/x-www-form-urlencoded"})

    # ------------------------------------------------------------------
    # Device API
    # ------------------------------------------------------------------

    def _signed_nonce(self, nonce: str) -> str:
        digest = hashlib.sha256(
            base64.b64decode(self._ssecurity or "") + base64.b64decode(nonce)
        ).digest()
        return base64.b64encode(digest).decode()

    @staticmethod
    def _enc_signature(url: str, method: str, signed_nonce: str, params: dict) -> str:
        parts = [method.upper(), url.split("com")[1].replace("/app/", "/")]
        parts.extend(f"{key}={value}" for key, value in params.items())
        parts.append(signed_nonce)
        return base64.b64encode(
            hashlib.sha1("&".join(parts).encode()).digest()
        ).decode()

    def _api_call(
        self, session: requests.Session, url: str, data: str
    ) -> dict[str, Any] | None:
        nonce = base64.b64encode(
            os.urandom(8) + int(time.time() * 1000 / 60000).to_bytes(4, "big")
        ).decode()
        signed_nonce = self._signed_nonce(nonce)
        key = base64.b64decode(signed_nonce)
        params: dict[str, str] = {"data": data}
        params["rc4_hash__"] = self._enc_signature(url, "POST", signed_nonce, params)
        params = {
            name: base64.b64encode(_rc4(key, value.encode())).decode()
            for name, value in params.items()
        }
        params["signature"] = self._enc_signature(url, "POST", signed_nonce, params)
        params["ssecurity"] = self._ssecurity or ""
        params["_nonce"] = nonce

        try:
            response = session.post(
                url,
                headers={
                    "Accept-Encoding": "identity",
                    "User-Agent": self._agent,
                    "Content-Type": "application/x-www-form-urlencoded",
                    "x-xiaomi-protocal-flag-cli": "PROTOCAL-HTTP2",
                    "MIOT-ENCRYPT-ALGORITHM": "ENCRYPT-RC4",
                },
                cookies={
                    "userId": str(self.user_id),
                    "yetAnotherServiceToken": str(self._service_token),
                    "serviceToken": str(self._service_token),
                    "locale": "en_GB",
                    "timezone": "GMT+02:00",
                    "is_daylight": "1",
                    "dst_offset": "3600000",
                    "channel": "MI_APP_STORE",
                },
                params=params,
                timeout=REQUEST_TIMEOUT,
            )
        except requests.RequestException as err:
            _LOGGER.debug("API call %s failed: %s", url, err)
            return None
        if response.status_code != 200:
            _LOGGER.debug("API call %s: HTTP %s", url, response.status_code)
            return None
        try:
            decrypted = _rc4(
                base64.b64decode(self._signed_nonce(nonce)),
                base64.b64decode(response.text),
            )
            return json.loads(decrypted)
        except ValueError as err:
            _LOGGER.debug("API call %s: unable to decode the response: %s", url, err)
            return None

    def get_devices(self, server: str) -> list[dict[str, Any]]:
        """Return the devices of all homes (own and shared) on a server."""
        if not self.logged_in:
            raise XiaomiCloudConnectionError("Not logged in")
        base = _api_url(server)
        homes: list[tuple[int, int]] = []
        with requests.Session() as session:
            result = self._api_call(
                session,
                f"{base}/v2/homeroom/gethome",
                '{"fg": true, "fetch_share": true, "fetch_share_dev": true, '
                '"limit": 300, "app_ver": 7}',
            )
            for home in ((result or {}).get("result") or {}).get("homelist") or []:
                homes.append((home["id"], int(self.user_id or 0)))

            result = self._api_call(
                session,
                f"{base}/v2/user/get_device_cnt",
                '{ "fetch_own": true, "fetch_share": true}',
            )
            shared = (((result or {}).get("result") or {}).get("share") or {}).get(
                "share_family"
            ) or []
            homes.extend((home["home_id"], home["home_owner"]) for home in shared)

            devices: dict[str, dict[str, Any]] = {}
            for home_id, owner in homes:
                result = self._api_call(
                    session,
                    f"{base}/v2/home/home_device_list",
                    '{"home_owner": '
                    + str(owner)
                    + ',"home_id": '
                    + str(home_id)
                    + ',  "limit": 200,  "get_split_device": true, '
                    '"support_smart_home": true}',
                )
                for device in ((result or {}).get("result") or {}).get(
                    "device_info"
                ) or []:
                    if "did" in device:
                        devices[str(device["did"])] = {**device, "server": server}
        _LOGGER.debug(
            "Server %s: %s homes, %s devices", server, len(homes), len(devices)
        )
        return list(devices.values())
