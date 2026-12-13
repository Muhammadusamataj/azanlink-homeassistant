"""Talks to azanlink.live — the same device API the Android app uses."""
from __future__ import annotations

import aiohttp

from .const import API_BASE


class AzanLinkError(Exception):
    """The server said no (message is shown to the user)."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class NotConnected(AzanLinkError):
    """The connection was removed on the website (token revoked)."""


async def _json(resp: aiohttp.ClientResponse) -> dict:
    try:
        data = await resp.json(content_type=None)
    except (aiohttp.ContentTypeError, ValueError) as err:
        if resp.status == 401:
            raise NotConnected("Not connected") from err
        if resp.status >= 400:
            raise AzanLinkError(f"Server error {resp.status}", resp.status) from err
        # A 200 that isn't JSON (maintenance page, captive portal, login redirect) must never be
        # treated as a plan: that would wipe the saved times and cancel every alarm.
        raise AzanLinkError(f"Bad answer from the server ({resp.status})", resp.status) from err
    if not isinstance(data, dict):
        raise AzanLinkError("Bad answer from the server", resp.status)
    if resp.status == 401:
        raise NotConnected(data.get("error") or "Not connected")
    if resp.status >= 400:
        raise AzanLinkError(data.get("error") or f"Server error {resp.status}", resp.status)
    return data


async def pair(session: aiohttp.ClientSession, code: str, name: str = "Home Assistant") -> str:
    """Swaps the 6-character code from azanlink.live/account for a device token."""
    async with session.post(
        f"{API_BASE}/api/device/pair",
        json={"code": code.strip().upper(), "name": name},
        timeout=aiohttp.ClientTimeout(total=20),
    ) as resp:
        data = await _json(resp)
    token = data.get("token")
    if not token:
        raise AzanLinkError("No token in the answer")
    return token


async def fetch_plan(session: aiohttp.ClientSession, token: str) -> dict:
    """A week ahead (168 h) of times and events, so it keeps working while the internet is down."""
    async with session.get(
        f"{API_BASE}/api/device/plan?hours=168",
        headers={"Authorization": f"Bearer {token}", "User-Agent": "AzanLinkHomeAssistant"},
        timeout=aiohttp.ClientTimeout(total=30),
    ) as resp:
        return await _json(resp)


async def unpair(session: aiohttp.ClientSession, token: str) -> None:
    try:
        async with session.post(
            f"{API_BASE}/api/device/unpair",
            headers={"Authorization": f"Bearer {token}"},
            timeout=aiohttp.ClientTimeout(total=15),
        ):
            pass
    except (aiohttp.ClientError, TimeoutError):
        pass
