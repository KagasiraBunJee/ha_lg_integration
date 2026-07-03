"""Async client for LG ThinQ Connect."""

from __future__ import annotations

import asyncio
import base64
import logging
import uuid
from typing import Optional

from aiohttp import ClientError, ClientResponseError

from .const import LG_API_KEY

_LOGGER = logging.getLogger(__name__)

RETRYABLE_ERROR_CODES = {"2210"}
RETRYABLE_HTTP_STATUSES = {429, 500, 502, 503, 504}
NON_AUTH_401_ERROR_CODES = {"1309"}


class ThinQError(Exception):
    """Base LG ThinQ Connect error."""


class ThinQAuthError(ThinQError):
    """Authentication failed."""


class ThinQApiError(ThinQError):
    """ThinQ API returned an error."""

    def __init__(
        self,
        status: int,
        message: str,
        method: str,
        path: str,
        body=None,
        code: Optional[str] = None,
    ) -> None:
        super().__init__(f"ThinQ Connect {method} {path} returned HTTP {status}: {message}")
        self.status = status
        self.method = method
        self.path = path
        self.body = body
        self.code = code

    @property
    def retryable(self) -> bool:
        """Return whether the API error should be retried."""

        return (
            self.status in RETRYABLE_HTTP_STATUSES
            or self.code in RETRYABLE_ERROR_CODES
        )


def make_message_id() -> str:
    """Return a 22-character url-safe UUIDv4 message id."""

    return base64.urlsafe_b64encode(uuid.uuid4().bytes).decode("ascii").rstrip("=")


class ThinQConnectClient:
    """LG ThinQ Connect API client."""

    def __init__(
        self,
        session,
        base_url: str,
        token: str,
        country: str,
        client_id: str,
    ) -> None:
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._country = country.upper()
        self._client_id = client_id

    async def get_route(self) -> dict:
        """Return ThinQ route information."""

        return await self._request("GET", "/route", authenticated=False)

    async def get_devices(self) -> list[dict]:
        """Return account devices."""

        response = await self._request("GET", "/devices")
        return response if isinstance(response, list) else []

    async def get_device_profile(self, device_id: str) -> dict:
        """Return a device profile."""

        response = await self._request("GET", f"/devices/{device_id}/profile")
        return response if isinstance(response, dict) else {}

    async def get_device_state(self, device_id: str) -> dict:
        """Return a device state."""

        response = await self._request("GET", f"/devices/{device_id}/state")
        return response if isinstance(response, dict) else {}

    async def control_device(self, device_id: str, payload: dict) -> None:
        """Send a device control request."""

        await self._request(
            "POST",
            f"/devices/{device_id}/control",
            json=payload,
            conditional_control=True,
        )

    async def get_energy_profile(self, device_id: str) -> dict:
        """Return a device energy profile."""

        response = await self._request("GET", f"/devices/energy/{device_id}/profile")
        return response if isinstance(response, dict) else {}

    async def get_energy_usage(
        self,
        device_id: str,
        period: str,
        start_date: str,
        end_date: str,
    ) -> dict:
        """Return device energy usage."""

        response = await self._request(
            "GET",
            f"/devices/energy/{device_id}/usage",
            params={
                "period": period,
                "startDate": start_date,
                "endDate": end_date,
            },
        )
        return response if isinstance(response, dict) else {}

    async def register_client(self) -> dict:
        """Register this client for MQTT messages."""

        return await self._request(
            "POST",
            "/client",
            json={
                "body": {
                    "service-code": "SVC202",
                    "device-type": "607",
                    "type": "MQTT",
                }
            },
        )

    async def unregister_client(self) -> dict:
        """Unregister this client from MQTT messages."""

        return await self._request(
            "DELETE",
            "/client",
            json={"body": {"service-code": "SVC202", "type": "MQTT"}},
        )

    async def issue_client_certificate(self, csr: str) -> dict:
        """Issue an MQTT client certificate for a CSR."""

        return await self._request(
            "POST",
            "/client/certificate",
            json={"body": {"service-code": "SVC202", "csr": csr}},
        )

    async def get_event_subscriptions(self) -> list[dict]:
        """Return subscribed event devices."""

        response = await self._request("GET", "/event")
        return response if isinstance(response, list) else []

    async def subscribe_events(
        self,
        device_id: str,
        timer: int = 1,
        unit: str = "HOUR",
    ) -> dict:
        """Subscribe to status-change events for a device."""

        return await self._request(
            "POST",
            f"/event/{device_id}/subscribe",
            json={"expire": {"timer": timer, "unit": unit}},
        )

    async def unsubscribe_events(self, device_id: str) -> dict:
        """Unsubscribe from status-change events for a device."""

        return await self._request("DELETE", f"/event/{device_id}/unsubscribe")

    async def get_push_subscriptions(self) -> list[dict]:
        """Return devices subscribed for push messages."""

        response = await self._request("GET", "/push")
        return response if isinstance(response, list) else []

    async def subscribe_push(self, device_id: str) -> dict:
        """Subscribe to push messages for a device."""

        return await self._request("POST", f"/push/{device_id}/subscribe")

    async def unsubscribe_push(self, device_id: str) -> dict:
        """Unsubscribe from push messages for a device."""

        return await self._request("DELETE", f"/push/{device_id}/unsubscribe")

    async def _request(
        self,
        method: str,
        path: str,
        json: Optional[dict] = None,
        params: Optional[dict] = None,
        authenticated: bool = True,
        conditional_control: Optional[bool] = None,
        attempts: int = 3,
    ):
        """Make a ThinQ API request and return its response payload."""

        headers = {
            "accept": "application/json",
            "x-api-key": LG_API_KEY,
            "x-country": self._country,
        }

        if json is not None:
            headers["content-type"] = "application/json"

        if authenticated:
            headers["Authorization"] = f"Bearer {self._token}"
            headers["x-client-id"] = self._client_id
        else:
            headers["x-service-phase"] = "OP"

        if conditional_control is not None:
            headers["x-conditional-control"] = (
                "true" if conditional_control else "false"
            )

        url = f"{self._base_url}{path}"
        last_error = None
        for attempt in range(1, attempts + 1):
            try:
                return await self._request_once(
                    method=method,
                    path=path,
                    url=url,
                    headers=headers,
                    json=json,
                    params=params,
                )
            except ThinQApiError as err:
                last_error = err
                if attempt >= attempts or not err.retryable:
                    raise
                delay = min(2 ** (attempt - 1), 4)
                _LOGGER.debug(
                    "Retrying ThinQ Connect %s %s after retryable error %s "
                    "(attempt %s/%s)",
                    method,
                    path,
                    err.code or err.status,
                    attempt,
                    attempts,
                )
                await asyncio.sleep(delay)

        if last_error is not None:
            raise last_error
        raise ThinQError(f"ThinQ Connect {method} {path} failed without a response")

    async def _request_once(
        self,
        method: str,
        path: str,
        url: str,
        headers: dict,
        json: Optional[dict],
        params: Optional[dict],
    ):
        """Make one ThinQ API request attempt."""

        request_headers = dict(headers)
        request_headers["x-message-id"] = make_message_id()

        try:
            async with self._session.request(
                method,
                url,
                headers=request_headers,
                json=json,
                params=params,
            ) as response:
                try:
                    body = await response.json(content_type=None)
                except Exception:
                    body = {"message": await response.text()}

                if response.status >= 400:
                    message = _extract_error_message(body, response.status)
                    code = _extract_error_code(body)
                    if (
                        response.status == 401
                        and code not in NON_AUTH_401_ERROR_CODES
                    ):
                        raise ThinQAuthError("ThinQ Connect token was rejected")

                    _LOGGER.warning(
                        "ThinQ Connect %s %s failed with HTTP %s%s: %s",
                        method,
                        path,
                        response.status,
                        f" code {code}" if code else "",
                        _safe_body_for_log(body),
                    )
                    raise ThinQApiError(
                        response.status,
                        message,
                        method,
                        path,
                        body,
                        code=code,
                    )

                if isinstance(body, dict) and "response" in body:
                    return body["response"]
                return body
        except ThinQError:
            raise
        except (ClientError, ClientResponseError) as err:
            raise ThinQError(f"ThinQ Connect request failed: {err}") from err


def _extract_error_message(body, status: int) -> str:
    """Extract a readable API error message."""

    if isinstance(body, dict):
        for key in ("message", "error", "result", "code"):
            value = body.get(key)
            if isinstance(value, str):
                return value
            if isinstance(value, dict):
                nested = _extract_error_message(value, status)
                if nested:
                    return nested
        response = body.get("response")
        if isinstance(response, str):
            return response
        if isinstance(response, dict):
            for key in ("message", "error", "result", "code"):
                value = response.get(key)
                if isinstance(value, str):
                    return value
    return f"ThinQ Connect API returned HTTP {status}"


def _extract_error_code(body) -> Optional[str]:
    """Extract a ThinQ API error code."""

    if isinstance(body, dict):
        for key in ("code", "errorCode"):
            value = body.get(key)
            if value is not None:
                return str(value)
        for key in ("error", "response", "result"):
            value = body.get(key)
            code = _extract_error_code(value)
            if code is not None:
                return code
    return None


def _safe_body_for_log(body) -> str:
    """Return an API response body without leaking credentials."""

    text = repr(body)
    if len(text) > 1000:
        return f"{text[:1000]}..."
    return text
