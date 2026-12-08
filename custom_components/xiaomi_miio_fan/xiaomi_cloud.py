"""Retrieve fan tokens after a user approves a Xiaomi Account QR login.

QR login and Mi Home request signing are adapted from Xiaomi Cloud Tokens Extractor.
Copyright (c) 2020 Piotr Machowski. See LICENSE.xiaomi-cloud-tokens-extractor.
"""

from asyncio import timeout
from base64 import b64decode, b64encode
from dataclasses import dataclass, field
import hashlib
from ipaddress import IPv4Address
import json
import re
from secrets import token_bytes
from time import monotonic, time
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout
from cryptography.hazmat.decrepit.ciphers.algorithms import ARC4
from cryptography.hazmat.primitives.ciphers import Cipher
from yarl import URL

from .fan import SUPPORTED_MODELS

REGIONS = ("cn", "de", "us", "ru", "tw", "sg", "in", "i2")
ACCOUNT_HOST = "account.xiaomi.com"
STS_HOST = "sts.api.io.mi.com"
REQUEST_TIMEOUT = ClientTimeout(total=12)
POLL_TIMEOUT = ClientTimeout(total=8)
TOKEN_PATTERN = re.compile(r"[0-9a-fA-F]{32}")


class CloudError(Exception):
    """A Xiaomi cloud request failed or returned unexpected data."""


class LoginExpiredError(CloudError):
    """The user needs a fresh QR code."""


@dataclass(frozen=True, slots=True)
class QrLogin:
    """Short-lived Xiaomi Account login challenge."""

    image_url: URL = field(repr=False)
    poll_url: URL = field(repr=False)
    expires_at: float


@dataclass(frozen=True, slots=True)
class CloudFan:
    """Details for a supported fan on the Xiaomi account."""

    name: str
    host: str
    model: str
    token: str = field(repr=False)


def _xiaomi_url(value: str, host: str, *, allow_subdomains: bool = False) -> URL:
    url = URL(value)
    valid_host = url.host == host or (
        allow_subdomains and (url.host or "").endswith(f".{host}")
    )
    if (
        url.scheme != "https"
        or not valid_host
        or url.port != 443
        or url.user
        or url.password
    ):
        raise CloudError
    return url


def _read_json(raw: str) -> dict[str, Any]:
    data = json.loads(raw.removeprefix("&&&START&&&"))
    if not isinstance(data, dict):
        raise CloudError
    return data


async def async_start_qr_login() -> QrLogin:
    """Request a QR code from Xiaomi without sending account credentials."""
    params = {
        "_qrsize": "480",
        "qs": "%3Fsid%3Dxiaomiio%26_json%3Dtrue",
        "callback": f"https://{STS_HOST}/sts",
        "_hasLogo": "false",
        "sid": "xiaomiio",
        "serviceParam": "",
        "_locale": "en_GB",
        "_dc": str(int(time() * 1000)),
    }
    try:
        async with (
            ClientSession(timeout=REQUEST_TIMEOUT, trust_env=True) as session,
            session.get(
                f"https://{ACCOUNT_HOST}/longPolling/loginUrl",
                params=params,
                allow_redirects=False,
            ) as response,
        ):
            if response.status != 200:
                raise CloudError
            data = _read_json(await response.text())
        timeout = max(0, min(int(data["timeout"]), 300))
        return QrLogin(
            _xiaomi_url(data["qr"], ACCOUNT_HOST, allow_subdomains=True),
            _xiaomi_url(data["lp"], ACCOUNT_HOST, allow_subdomains=True),
            monotonic() + timeout,
        )
    except (ClientError, TimeoutError, KeyError, TypeError, ValueError):
        raise CloudError from None


async def async_get_cloud_fans(login: QrLogin, region: str) -> list[CloudFan] | None:
    """Return supported fans or None while Xiaomi is waiting for approval."""
    if monotonic() >= login.expires_at:
        raise LoginExpiredError
    if region not in REGIONS:
        raise CloudError

    try:
        async with (
            timeout(45),
            ClientSession(timeout=REQUEST_TIMEOUT, trust_env=True) as session,
        ):
            try:
                async with session.get(
                    login.poll_url, timeout=POLL_TIMEOUT, allow_redirects=False
                ) as response:
                    if response.status in (204, 408, 504):
                        return None
                    if response.status != 200:
                        raise CloudError
                    auth = _read_json(await response.text())
            except TimeoutError:
                return None

            async with session.get(
                _xiaomi_url(auth["location"], STS_HOST),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                allow_redirects=False,
            ) as response:
                if response.status != 200 or "serviceToken" not in response.cookies:
                    raise CloudError
                service_token = response.cookies["serviceToken"].value

            return await _async_list_fans(
                session, region, str(auth["userId"]), service_token, auth["ssecurity"]
            )
    except (ClientError, TimeoutError, KeyError, TypeError, ValueError):
        raise CloudError from None


async def _async_list_fans(
    session: ClientSession, region: str, user_id: str, service_token: str, security: str
) -> list[CloudFan]:
    prefix = "" if region == "cn" else f"{region}."
    base_url = f"https://{prefix}api.io.mi.com/app"
    cookies = {
        "userId": user_id,
        "serviceToken": service_token,
        "yetAnotherServiceToken": service_token,
        "locale": "en_GB",
        "timezone": "GMT+02:00",
        "is_daylight": "1",
        "dst_offset": "3600000",
        "channel": "MI_APP_STORE",
    }

    async def get(path: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await _async_mi_home_request(
            session, base_url, path, cookies, security, payload
        )

    owned = await get(
        "/v2/homeroom/gethome",
        {
            "fg": True,
            "fetch_share": True,
            "fetch_share_dev": True,
            "limit": 300,
            "app_ver": 7,
        },
    )
    shared = await get(
        "/v2/user/get_device_cnt", {"fetch_own": True, "fetch_share": True}
    )
    homes = {(int(home["id"]), int(user_id)) for home in owned.get("homelist") or []}
    homes.update(
        (int(home["home_id"]), int(home["home_owner"]))
        for home in (shared.get("share") or {}).get("share_family") or []
    )

    fans: dict[str, CloudFan] = {}
    for home_id, owner_id in sorted(homes):
        devices = await get(
            "/v2/home/home_device_list",
            {
                "home_id": home_id,
                "home_owner": owner_id,
                "limit": 200,
                "get_split_device": True,
                "support_smart_home": True,
            },
        )
        for device in devices.get("device_info") or []:
            model = device.get("model")
            token = device.get("token") or ""
            if model in SUPPORTED_MODELS and TOKEN_PATTERN.fullmatch(token):
                fans[str(device["did"])] = CloudFan(
                    name=device.get("name") or model,
                    host=_local_ip(device.get("localip")),
                    model=model,
                    token=token,
                )
    return list(fans.values())


def _local_ip(value: str | None) -> str:
    try:
        address = IPv4Address(value or "")
    except ValueError:
        return ""
    return (
        str(address)
        if address.is_private
        and not (address.is_unspecified or address.is_loopback or address.is_link_local)
        else ""
    )


async def _async_mi_home_request(
    session: ClientSession,
    base_url: str,
    path: str,
    cookies: dict[str, str],
    security: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Sign a read-only Mi Home API request using the Xiaomi session."""
    nonce = token_bytes(8) + int(time() / 60).to_bytes(4, "big")
    key = hashlib.sha256(b64decode(security, validate=True) + nonce).digest()
    signed_nonce = b64encode(key).decode()

    def sign(params: dict[str, str]) -> str:
        parts = ["POST", path, *(f"{k}={v}" for k, v in params.items()), signed_nonce]
        # SHA-1 and RC4 are wire protocol requirements of the Mi Home API.
        return b64encode(hashlib.sha1("&".join(parts).encode()).digest()).decode()

    def cipher(data: bytes) -> bytes:
        arc4 = Cipher(ARC4(key), mode=None).encryptor()
        arc4.update(bytes(1024))
        return arc4.update(data) + arc4.finalize()

    fields = {"data": json.dumps(payload, separators=(",", ":"))}
    fields["rc4_hash__"] = sign(fields)
    fields = {
        key: b64encode(cipher(val.encode())).decode() for key, val in fields.items()
    }
    fields.update(
        signature=sign(fields), ssecurity=security, _nonce=b64encode(nonce).decode()
    )
    headers = {
        "Accept-Encoding": "identity",
        "Content-Type": "application/x-www-form-urlencoded",
        "MIOT-ENCRYPT-ALGORITHM": "ENCRYPT-RC4",
        "User-Agent": "HomeAssistant APP/com.xiaomi.mihome APPV/10.5.201",
        "x-xiaomi-protocal-flag-cli": "PROTOCAL-HTTP2",
    }
    async with session.post(
        f"{base_url}{path}",
        params=fields,
        headers=headers,
        cookies=cookies,
        allow_redirects=False,
    ) as response:
        if response.status != 200:
            raise CloudError
        data = _read_json(cipher(b64decode(await response.text())).decode())
    if data.get("code") != 0 or not isinstance(result := data.get("result"), dict):
        raise CloudError
    return result
