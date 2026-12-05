"""Tests of the Xiaomi cloud client against a fake Xiaomi server."""

from __future__ import annotations

import base64
import hashlib
import json
from urllib.parse import urlparse

import pytest
import requests

from custom_components.xiaomi_miio_fan.cloud import (
    XiaomiCloud,
    XiaomiCloudCaptchaRequiredError,
    XiaomiCloudInvalidAuthError,
    XiaomiCloudQrExpiredError,
    XiaomiCloudTwoFactorRequiredError,
    _rc4,
)

SSECURITY = base64.b64encode(b"0123456789abcdef").decode()
STS = "https://sts.api.io.mi.com/sts?d=abc&ticket=1"
FAN = {
    "did": "123456",
    "name": "Ventilátor",
    "model": "dmaker.fan.p33",
    "localip": "192.168.0.150",
    "mac": "5C:E5:0C:AA:BB:CC",
    "token": "0123456789abcdef0123456789abcdef",
}


def _response(status: int = 200, text: str = "", headers=None, cookies=None):
    response = requests.Response()
    response.status_code = status
    response._content = text.encode()
    response.headers.update(headers or {})
    for name, value in (cookies or {}).items():
        response.cookies.set(name, value)
    response.url = "https://example"
    return response


def _json(data: dict) -> str:
    return "&&&START&&&" + json.dumps(data)


class FakeXiaomi:
    """A tiny Xiaomi account and device API."""

    def __init__(self, login_result: dict | None = None) -> None:
        """Initialize."""
        self.login_result = login_result or {
            "ssecurity": SSECURITY,
            "userId": 42,
            "location": STS,
            "code": 0,
        }
        self.calls: list[tuple[str, str]] = []
        self.qr_confirmed = True

    def __call__(self, session, method, url, **kwargs):
        self.calls.append((method, url))
        path = urlparse(url).path
        if path == "/pass/serviceLogin":
            return _response(text=_json({"_sign": "sign123"}))
        if path == "/pass/serviceLoginAuth2" and "/end" not in path:
            assert (
                kwargs["params"]["hash"] == hashlib.md5(b"secret").hexdigest().upper()
            )
            return _response(text=_json(self.login_result))
        if url.startswith("https://sts.api.io.mi.com/sts"):
            session.cookies.set(
                "serviceToken", "service-token", domain=".sts.api.io.mi.com"
            )
            session.cookies.set("userId", "42", domain=".sts.api.io.mi.com")
            return _response(text="ok", cookies={"serviceToken": "service-token"})
        if path == "/identity/authStart":
            return _response(text="<html/>")
        if path == "/identity/list":
            session.cookies.set("ick", "ick-value", domain=".account.xiaomi.com")
            return _response(text="<html/>")
        if path == "/identity/auth/sendEmailTicket":
            return _response(text=json.dumps({"code": 0}))
        if path == "/identity/auth/verifyEmail":
            if kwargs["data"]["ticket"] != "654321":
                return _response(text=json.dumps({"code": 70014}))
            return _response(
                text=json.dumps(
                    {
                        "code": 0,
                        "location": "https://account.xiaomi.com/identity/result/check?x=1",
                    }
                )
            )
        if path == "/identity/result/check":
            return _response(
                302,
                headers={
                    "Location": "https://account.xiaomi.com/pass/serviceLoginAuth2/end?x=1"
                },
            )
        if path == "/pass/serviceLoginAuth2/end":
            return _response(
                302,
                headers={
                    "extension-pragma": json.dumps({"ssecurity": SSECURITY}),
                    "Location": STS,
                },
            )
        if path == "/qr.png":
            response = _response(text="PNG")
            response.headers["Content-Type"] = "image/png"
            return response
        if path == "/longPolling/loginUrl":
            return _response(
                text=_json(
                    {
                        "qr": "https://account.xiaomi.com/qr.png",
                        "loginUrl": "https://account.xiaomi.com/login",
                        "lp": "https://account.xiaomi.com/lp/123",
                        "timeout": 300,
                    }
                )
            )
        if path == "/lp/123":
            if not self.qr_confirmed:
                raise requests.Timeout
            return _response(text=_json(self.login_result))
        if url.startswith("https://de.api.io.mi.com/app/"):
            return self._api(url, kwargs)
        if ".api.io.mi.com/app/" in url or url.startswith("https://api.io.mi.com/app/"):
            return _response(404)
        raise AssertionError(f"Unexpected request {method} {url}")

    def _api(self, url: str, kwargs: dict):
        assert kwargs["cookies"]["serviceToken"] == "service-token"
        params = kwargs["params"]
        signed_nonce = base64.b64decode(
            base64.b64encode(
                hashlib.sha256(
                    base64.b64decode(SSECURITY) + base64.b64decode(params["_nonce"])
                ).digest()
            )
        )
        data = json.loads(_rc4(signed_nonce, base64.b64decode(params["data"])))
        if url.endswith("/v2/homeroom/gethome"):
            result = {"result": {"homelist": [{"id": 7}]}}
        elif url.endswith("/v2/user/get_device_cnt"):
            result = {
                "result": {
                    "share": {"share_family": [{"home_id": 8, "home_owner": 99}]}
                }
            }
        elif url.endswith("/v2/home/home_device_list"):
            devices = (
                [FAN]
                if data["home_id"] == 7
                else [{**FAN, "did": "777", "name": "Sdílený"}]
            )
            result = {"result": {"device_info": devices}}
        else:
            raise AssertionError(url)
        encrypted = _rc4(signed_nonce, json.dumps(result).encode())
        return _response(text=base64.b64encode(encrypted).decode())


@pytest.fixture
def server(monkeypatch) -> FakeXiaomi:
    """Route all requests to the fake server."""
    fake = FakeXiaomi()
    monkeypatch.setattr(
        requests.Session,
        "request",
        lambda session, method, url, **kwargs: fake(session, method, url, **kwargs),
    )
    return fake


def test_password_login_and_devices(server: FakeXiaomi) -> None:
    """Log in with a password and list the devices of own and shared homes."""
    cloud = XiaomiCloud()
    cloud.login_password("martin@example.com", "secret")
    assert cloud.logged_in
    devices = cloud.get_devices("de")
    assert {(device["did"], device["server"]) for device in devices} == {
        ("123456", "de"),
        ("777", "de"),
    }


def test_password_login_2fa(server: FakeXiaomi) -> None:
    """The e-mail code finishes the login."""
    server.login_result = {
        "code": 0,
        "notificationUrl": "https://account.xiaomi.com/identity/authStart?context=CTX&sid=xiaomiio",
    }
    cloud = XiaomiCloud()
    with pytest.raises(XiaomiCloudTwoFactorRequiredError):
        cloud.login_password("martin@example.com", "secret")
    assert (
        "POST",
        "https://account.xiaomi.com/identity/auth/sendEmailTicket",
    ) in server.calls

    cloud.verify_code("654321")
    assert cloud.logged_in
    assert cloud.get_devices("de")


def test_password_login_errors(server: FakeXiaomi) -> None:
    """Wrong password and captcha are reported."""
    server.login_result = {"code": 70016, "desc": "wrong password"}
    with pytest.raises(XiaomiCloudInvalidAuthError):
        XiaomiCloud().login_password("martin@example.com", "secret")

    server.login_result = {"code": 87001, "captchaUrl": "/pass/getCode?icodeType=login"}
    with pytest.raises(XiaomiCloudCaptchaRequiredError):
        XiaomiCloud().login_password("martin@example.com", "secret")


def test_qr_login(server: FakeXiaomi) -> None:
    """The QR code login returns the session after the confirmation."""
    cloud = XiaomiCloud()
    qr = cloud.qr_start()
    assert qr.image_url == "data:image/png;base64," + base64.b64encode(b"PNG").decode()
    assert qr.login_url == "https://account.xiaomi.com/login"
    cloud.qr_wait()
    assert cloud.logged_in
    assert [device["did"] for device in cloud.get_devices("de")] == ["123456", "777"]


def test_qr_login_cancel(server: FakeXiaomi) -> None:
    """A cancelled QR login stops waiting."""
    server.qr_confirmed = False
    cloud = XiaomiCloud()
    cloud.qr_start()
    cloud.cancel()
    with pytest.raises(XiaomiCloudQrExpiredError):
        cloud.qr_wait()


def test_server_without_homes(server: FakeXiaomi) -> None:
    """A server where the account has nothing returns no devices."""
    cloud = XiaomiCloud()
    cloud.login_password("martin@example.com", "secret")
    assert cloud.get_devices("us") == []
