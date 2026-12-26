"""Helpers to talk to a fan before its entities exist."""

from __future__ import annotations

import re

from miio import Device, DeviceException
from miio.deviceinfo import DeviceInfo
from miio.miioprotocol import MiIOProtocol

TOKEN_REGEX = re.compile(r"^[0-9a-fA-F]{32}$")
TIMEOUT = 5


class CannotConnectError(Exception):
    """The device does not answer at all."""


class InvalidTokenError(Exception):
    """The device answers the handshake, but not the encrypted request."""


def is_valid_token(token: str) -> bool:
    """Return True for a 32 character hexadecimal token."""
    return bool(TOKEN_REGEX.match(token))


def fetch_device_info(host: str, token: str) -> DeviceInfo:
    """Return model, MAC address and firmware of the device (blocking).

    The unencrypted handshake tells an unreachable device apart from a wrong
    token: a device with a wrong token answers the handshake, but ignores the
    encrypted request.
    """
    try:
        MiIOProtocol(host, token, timeout=TIMEOUT).send_handshake(retry_count=1)
    except DeviceException as err:
        raise CannotConnectError(str(err)) from err

    device = Device(host, token, timeout=TIMEOUT)
    device.retry_count = 1
    try:
        return device.info()
    except DeviceException as err:
        raise InvalidTokenError(str(err)) from err
