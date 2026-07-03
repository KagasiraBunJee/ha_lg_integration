"""Tests for ThinQ API helpers."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types

PACKAGE_ROOT = (
    Path(__file__).resolve().parents[1] / "custom_components" / "lg_thinq_connect"
)

custom_components = sys.modules.setdefault(
    "custom_components",
    types.ModuleType("custom_components"),
)
package = sys.modules.setdefault(
    "custom_components.lg_thinq_connect",
    types.ModuleType("custom_components.lg_thinq_connect"),
)
package.__path__ = [str(PACKAGE_ROOT)]

aiohttp = sys.modules.setdefault("aiohttp", types.ModuleType("aiohttp"))
aiohttp.ClientError = Exception
aiohttp.ClientResponseError = Exception


def load_module(name: str):
    """Load an integration module from its source file."""

    spec = importlib.util.spec_from_file_location(
        f"custom_components.lg_thinq_connect.{name}",
        PACKAGE_ROOT / f"{name}.py",
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_extract_error_message_from_nested_response():
    """Nested API error payloads produce useful messages."""

    api = load_module("api")

    assert (
        api._extract_error_message(
            {"error": {"message": "Retry request", "code": "2210"}},
            400,
        )
        == "Retry request"
    )
    assert (
        api._extract_error_code({"error": {"message": "Retry request", "code": "2210"}})
        == "2210"
    )


def test_thinq_api_error_includes_method_and_path():
    """HTTP errors identify which endpoint failed."""

    api = load_module("api")
    err = api.ThinQApiError(400, "Bad request", "GET", "/devices", {})

    assert "GET /devices" in str(err)
    assert err.status == 400
    assert err.path == "/devices"


def test_retry_request_error_is_retryable():
    """LG code 2210 is retryable."""

    api = load_module("api")
    err = api.ThinQApiError(
        400,
        "Retry request",
        "GET",
        "/devices/example/state",
        {},
        code="2210",
    )

    assert err.retryable


def test_energy_permission_error_is_not_auth_error():
    """LG code 1309 means the API call is disallowed, not that PAT is invalid."""

    api = load_module("api")
    err = api.ThinQApiError(
        401,
        "Not allowed api call",
        "GET",
        "/devices/energy/example/usage",
        {},
        code="1309",
    )

    assert err.code in api.NON_AUTH_401_ERROR_CODES
    assert not err.retryable


def test_energy_not_supported_product_error_is_not_retryable():
    """LG code 1221 means the product does not support Energy API."""

    api = load_module("api")
    err = api.ThinQApiError(
        406,
        "Not supported product",
        "GET",
        "/devices/energy/example/usage",
        {},
        code="1221",
    )

    assert err.code == "1221"
    assert not err.retryable
