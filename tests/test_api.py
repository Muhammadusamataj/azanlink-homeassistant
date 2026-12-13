"""A bad answer from the server must be an error, never an empty plan (which would wipe the saved times)."""
import asyncio
import pathlib
import sys
import types

import pytest

# Load api.py as one module of a lightweight `azanlink` package (no Home Assistant needed).
PKG = pathlib.Path(__file__).parents[1] / "custom_components" / "azanlink"
_pkg = types.ModuleType("azanlink")
_pkg.__path__ = [str(PKG)]
sys.modules.setdefault("azanlink", _pkg)

# api.py only needs aiohttp for its response type and ContentTypeError; stub it so these tests
# run without Home Assistant or aiohttp installed.
if "aiohttp" not in sys.modules:
    _aiohttp = types.ModuleType("aiohttp")

    class _ContentTypeError(Exception):
        pass

    _aiohttp.ContentTypeError = _ContentTypeError
    _aiohttp.ClientResponse = object
    sys.modules["aiohttp"] = _aiohttp

from azanlink import api  # noqa: E402


class FakeResponse:
    def __init__(self, status, payload=None, broken=False):
        self.status = status
        self._payload = payload
        self._broken = broken

    async def json(self, content_type=None):
        if self._broken:
            raise ValueError("not JSON")
        return self._payload


def run(resp):
    return asyncio.run(api._json(resp))


def test_200_html_is_an_error_not_an_empty_plan():
    with pytest.raises(api.AzanLinkError):
        run(FakeResponse(200, broken=True))


def test_200_json_array_is_an_error():
    with pytest.raises(api.AzanLinkError):
        run(FakeResponse(200, []))


def test_401_means_not_connected():
    with pytest.raises(api.NotConnected):
        run(FakeResponse(401, {"error": "Invalid token"}))


def test_error_message_and_status_are_kept():
    with pytest.raises(api.AzanLinkError) as info:
        run(FakeResponse(500, {"error": "boom"}))
    assert str(info.value) == "boom"
    assert info.value.status == 500


def test_good_plan_is_returned():
    plan = {"events": [], "needsSetup": True}
    assert run(FakeResponse(200, plan)) == plan
