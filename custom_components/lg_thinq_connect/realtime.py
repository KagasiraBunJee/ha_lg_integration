"""Realtime MQTT listener for LG ThinQ Connect events."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .api import ThinQApiError, ThinQConnectClient, ThinQError
from .const import DOMAIN
from .coordinator import ThinQConnectCoordinator

try:
    import paho.mqtt.client as mqtt
except ImportError:  # pragma: no cover - guarded runtime dependency
    mqtt = None

_LOGGER = logging.getLogger(__name__)

EVENT_RENEW_INTERVAL = 23 * 60 * 60
EVENT_SUBSCRIBE_HOURS = 24
HA_PUSH_EVENT = f"{DOMAIN}_push"
PUSH_REFRESH_TYPES = {
    "DEVICE_REGISTERED",
    "DEVICE_UNREGISTERED",
    "DEVICE_ALIAS_CHANGED",
    "DEVICE_PUSH",
}
STORE_VERSION = 1


@dataclass
class ThinQMqttCredentials:
    """Stored MQTT client certificate material."""

    private_key_pem: str
    certificate_pem: str
    subscriptions: list[str]


class ThinQRealtimeManager:
    """Manage ThinQ Connect realtime event subscriptions over MQTT."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: ThinQConnectClient,
        coordinator: ThinQConnectCoordinator,
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._client = client
        self._coordinator = coordinator
        self._store: Store[dict[str, Any]] = Store(
            hass,
            STORE_VERSION,
            f"{DOMAIN}_{entry.entry_id}_mqtt",
        )
        self._mqtt_client = None
        self._renew_task: asyncio.Task | None = None
        self._topics: list[str] = []
        self._started = False

    async def async_start(self) -> None:
        """Start MQTT listening if ThinQ realtime setup succeeds."""

        if self._started:
            return
        if mqtt is None:
            _LOGGER.warning(
                "ThinQ Connect realtime updates are disabled because paho-mqtt "
                "is not installed"
            )
            return

        try:
            route = await self._client.get_route()
            credentials = await self._async_get_or_create_credentials()
            self._topics = credentials.subscriptions
            await self._async_subscribe_current_devices()

            if not self._topics:
                _LOGGER.warning(
                    "ThinQ Connect did not return MQTT subscriptions; "
                    "falling back to polling"
                )
                return

            await self._async_start_mqtt(route, credentials)
            self._renew_task = self._hass.loop.create_task(
                self._async_renew_event_subscriptions()
            )
            self._started = True
        except ThinQError as err:
            _LOGGER.warning(
                "ThinQ Connect realtime setup failed; falling back to polling: %s",
                err,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "ThinQ Connect realtime setup failed; falling back to polling: %s",
                err,
            )

    async def async_stop(self) -> None:
        """Stop MQTT listening."""

        if self._renew_task is not None:
            self._renew_task.cancel()
            self._renew_task = None

        if self._mqtt_client is not None:
            await self._hass.async_add_executor_job(self._stop_mqtt_sync)
            self._mqtt_client = None

        self._started = False

    async def async_control_device(self, device_id: str, payload: dict) -> bool:
        """Attempt MQTT control.

        LG's public OpenAPI documents MQTT topics for receiving events, but it
        does not publish a command topic contract. Returning False keeps HTTP
        control as the documented fallback without guessing an unsafe payload.
        """

        return False

    async def _async_get_or_create_credentials(self) -> ThinQMqttCredentials:
        """Return stored MQTT credentials, creating them with LG if needed."""

        stored = await self._store.async_load()
        if _has_stored_credentials(stored):
            return ThinQMqttCredentials(
                private_key_pem=stored["private_key_pem"],
                certificate_pem=stored["certificate_pem"],
                subscriptions=list(stored["subscriptions"]),
            )

        key_pem, csr_pem = _generate_private_key_and_csr(self._entry.data["client_id"])

        try:
            await self._client.register_client()
        except ThinQError as err:
            _LOGGER.debug("ThinQ Connect MQTT client registration failed: %s", err)

        response = await self._client.issue_client_certificate(csr_pem)
        certificate_pem = _certificate_from_response(response)
        subscriptions = _subscriptions_from_response(response)

        credentials = ThinQMqttCredentials(
            private_key_pem=key_pem,
            certificate_pem=certificate_pem,
            subscriptions=subscriptions,
        )
        await self._store.async_save(
            {
                "private_key_pem": credentials.private_key_pem,
                "certificate_pem": credentials.certificate_pem,
                "subscriptions": credentials.subscriptions,
            }
        )
        return credentials

    async def _async_subscribe_current_devices(self) -> None:
        """Subscribe all currently discovered ACs to events and push messages."""

        device_ids = list((self._coordinator.data or {}).keys())
        for device_id in device_ids:
            try:
                await self._client.subscribe_events(
                    device_id,
                    timer=EVENT_SUBSCRIBE_HOURS,
                    unit="HOUR",
                )
            except ThinQApiError as err:
                log = _LOGGER.debug if err.retryable else _LOGGER.warning
                log(
                    "ThinQ Connect event subscription failed for %s: %s",
                    device_id,
                    err,
                )
            except ThinQError as err:
                _LOGGER.warning(
                    "ThinQ Connect event subscription failed for %s: %s",
                    device_id,
                    err,
                )
            try:
                await self._client.subscribe_push(device_id)
            except ThinQApiError as err:
                log = _LOGGER.debug if err.retryable else _LOGGER.warning
                log(
                    "ThinQ Connect push subscription failed for %s: %s",
                    device_id,
                    err,
                )
            except ThinQError as err:
                _LOGGER.warning(
                    "ThinQ Connect push subscription failed for %s: %s",
                    device_id,
                    err,
                )

    async def _async_renew_event_subscriptions(self) -> None:
        """Renew event subscriptions before LG's maximum 24 hour expiry."""

        while True:
            await asyncio.sleep(EVENT_RENEW_INTERVAL)
            await self._async_subscribe_current_devices()

    async def _async_start_mqtt(
        self,
        route: dict[str, Any],
        credentials: ThinQMqttCredentials,
    ) -> None:
        """Create and connect the paho MQTT client in an executor."""

        connection = _mqtt_connection_from_route(route)
        cert_path, key_path = self._write_certificate_files(credentials)
        await self._hass.async_add_executor_job(
            self._start_mqtt_sync,
            connection,
            cert_path,
            key_path,
        )

    def _start_mqtt_sync(
        self,
        connection: "_MqttConnection",
        cert_path: Path,
        key_path: Path,
    ) -> None:
        """Start paho MQTT in its network thread."""

        mqtt_client = _create_mqtt_client(
            self._entry.data["client_id"],
            connection.transport,
        )
        mqtt_client.tls_set(certfile=str(cert_path), keyfile=str(key_path))
        if connection.transport == "websockets":
            mqtt_client.ws_set_options(path=connection.path)

        mqtt_client.on_connect = self._on_mqtt_connect
        mqtt_client.on_disconnect = self._on_mqtt_disconnect
        mqtt_client.on_message = self._on_mqtt_message
        mqtt_client.connect(connection.host, connection.port, keepalive=60)
        mqtt_client.loop_start()
        self._mqtt_client = mqtt_client

    def _stop_mqtt_sync(self) -> None:
        """Disconnect paho MQTT from its network thread."""

        if self._mqtt_client is None:
            return
        self._mqtt_client.disconnect()
        self._mqtt_client.loop_stop()

    def _on_mqtt_connect(self, mqtt_client, _userdata, _flags, reason_code, *_args):
        """Subscribe to LG-provided topics after MQTT connects."""

        code = getattr(reason_code, "value", reason_code)
        if _reason_code_int(code) != 0:
            _LOGGER.warning(
                "ThinQ Connect MQTT connection failed with code %s",
                reason_code,
            )
            return

        _LOGGER.info("ThinQ Connect MQTT connected")
        for topic in self._topics:
            mqtt_client.subscribe(topic)

    def _on_mqtt_disconnect(self, _mqtt_client, _userdata, *args):
        """Log MQTT disconnects."""

        reason_code = _disconnect_reason_code(args)
        code = getattr(reason_code, "value", reason_code)
        if _reason_code_int(code) != 0:
            _LOGGER.warning(
                "ThinQ Connect MQTT disconnected with code %s",
                reason_code,
            )

    def _on_mqtt_message(self, _mqtt_client, _userdata, message):
        """Handle paho MQTT messages from its worker thread."""

        payload = message.payload.decode("utf-8", errors="replace")
        asyncio.run_coroutine_threadsafe(
            self._async_handle_mqtt_message(payload),
            self._hass.loop,
        )

    async def _async_handle_mqtt_message(self, payload: str) -> None:
        """Parse a ThinQ MQTT event and apply device state reports."""

        try:
            message = json.loads(payload)
        except ValueError:
            _LOGGER.debug("Ignoring non-JSON ThinQ Connect MQTT payload")
            return

        if event := _event_from_message(message):
            self._async_handle_event_message(event)
            return

        if push := _push_from_message(message):
            self._async_handle_push_message(push)

    def _async_handle_event_message(self, event: dict[str, Any]) -> None:
        """Apply a ThinQ status event message."""

        device_id = event.get("deviceId")
        report = event.get("report")
        if isinstance(device_id, str) and isinstance(report, dict):
            self._coordinator.async_apply_event_report(device_id, report)

    def _async_handle_push_message(self, push: dict[str, Any]) -> None:
        """Fire a Home Assistant event for ThinQ push messages."""

        push_type = push.get("pushType")
        event_data = {
            "push_type": push_type,
            "device_id": push.get("deviceId"),
            "device_type": push.get("deviceType"),
            "service_id": push.get("serviceId"),
            "alias": push.get("alias"),
            "model_name": push.get("modelName"),
            "push_code": push.get("pushCode"),
            "user_number": push.get("userNumber"),
            "user_list": push.get("userList"),
        }
        self._hass.bus.async_fire(
            HA_PUSH_EVENT,
            {key: value for key, value in event_data.items() if value is not None},
        )

        if push_type in PUSH_REFRESH_TYPES:
            self._hass.async_create_task(self._coordinator.async_request_refresh())

    def _write_certificate_files(
        self,
        credentials: ThinQMqttCredentials,
    ) -> tuple[Path, Path]:
        """Write MQTT certificate material to HA storage for paho TLS."""

        storage_dir = Path(self._hass.config.path(".storage", DOMAIN))
        storage_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        cert_path = storage_dir / f"{self._entry.entry_id}.crt"
        key_path = storage_dir / f"{self._entry.entry_id}.key"
        _write_private_file(cert_path, credentials.certificate_pem)
        _write_private_file(key_path, credentials.private_key_pem)
        return cert_path, key_path


@dataclass(frozen=True)
class _MqttConnection:
    """MQTT route details."""

    host: str
    port: int
    transport: str
    path: str = "/mqtt"


def _create_mqtt_client(client_id: str, transport: str):
    """Create a paho MQTT client across paho 1.x/2.x APIs."""

    if hasattr(mqtt, "CallbackAPIVersion"):
        return mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=client_id,
            transport=transport,
        )
    return mqtt.Client(client_id=client_id, transport=transport)


def _mqtt_connection_from_route(route: dict[str, Any]) -> _MqttConnection:
    """Return MQTT connection details from ThinQ route data."""

    parsed = urlparse(str(route.get("mqttServer") or ""))
    if parsed.hostname:
        return _MqttConnection(
            host=parsed.hostname,
            port=parsed.port or 8883,
            transport="tcp",
        )
    if parsed.path and "://" not in parsed.path:
        return _MqttConnection(
            host=parsed.path,
            port=8883,
            transport="tcp",
        )

    parsed = urlparse(str(route.get("webSocketServer") or ""))
    if parsed.hostname:
        return _MqttConnection(
            host=parsed.hostname,
            port=parsed.port or 443,
            transport="websockets",
            path=parsed.path or "/mqtt",
        )
    if parsed.path and "://" not in parsed.path:
        return _MqttConnection(
            host=parsed.path,
            port=443,
            transport="websockets",
        )

    raise ThinQError("ThinQ Connect route did not include an MQTT server")


def _generate_private_key_and_csr(client_id: str) -> tuple[str, str]:
    """Generate an RSA private key and PEM CSR for LG's certificate API."""

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    csr = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(
            x509.Name(
                [
                    x509.NameAttribute(NameOID.COMMON_NAME, client_id),
                    x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Home Assistant"),
                ]
            )
        )
        .sign(private_key, hashes.SHA256())
    )

    private_key_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ).decode("utf-8")
    csr_pem = csr.public_bytes(serialization.Encoding.PEM).decode("utf-8")
    return private_key_pem, csr_pem


def _certificate_from_response(response: dict[str, Any]) -> str:
    """Extract certificate PEM from LG's certificate response."""

    result = response.get("result") if isinstance(response, dict) else None
    if isinstance(result, dict):
        certificate = result.get("certificatePem")
        if isinstance(certificate, str) and certificate:
            return certificate

    certificate = response.get("certificatePem") if isinstance(response, dict) else None
    if isinstance(certificate, str) and certificate:
        return certificate

    raise ThinQError("ThinQ Connect certificate response did not include a cert")


def _subscriptions_from_response(response: dict[str, Any]) -> list[str]:
    """Extract MQTT topic subscriptions from LG's certificate response."""

    result = response.get("result") if isinstance(response, dict) else None
    subscriptions = None
    if isinstance(result, dict):
        subscriptions = result.get("subscriptions")
    if subscriptions is None and isinstance(response, dict):
        subscriptions = response.get("subscriptions")

    topics = []
    for item in _iterable(subscriptions):
        if isinstance(item, str):
            topics.append(item)
        elif isinstance(item, dict):
            topic = item.get("topic") or item.get("subscription")
            if isinstance(topic, str):
                topics.append(topic)
    return topics


def _event_from_message(message: Any) -> dict[str, Any]:
    """Return the event object from LG's MQTT message wrapper."""

    if not isinstance(message, dict):
        return {}
    event = message.get("event")
    if isinstance(event, dict):
        return event
    if "deviceId" in message and "report" in message:
        return message
    return {}


def _push_from_message(message: Any) -> dict[str, Any]:
    """Return the push object from LG's MQTT message wrapper."""

    if not isinstance(message, dict):
        return {}
    push = message.get("push")
    if isinstance(push, dict):
        return push
    if "pushType" in message and "report" not in message:
        return message
    return {}


def _has_stored_credentials(stored: dict[str, Any] | None) -> bool:
    """Return whether stored MQTT certificate data is complete."""

    return (
        isinstance(stored, dict)
        and isinstance(stored.get("private_key_pem"), str)
        and isinstance(stored.get("certificate_pem"), str)
        and isinstance(stored.get("subscriptions"), list)
    )


def _disconnect_reason_code(args: tuple[Any, ...]) -> Any:
    """Return paho 1.x or 2.x disconnect reason code from callback args."""

    if len(args) >= 2:
        return args[1]
    if args:
        return args[0]
    return 0


def _reason_code_int(reason_code: Any) -> int:
    """Best-effort conversion of paho reason codes to integers."""

    try:
        return int(reason_code)
    except (TypeError, ValueError):
        return 0 if str(reason_code).lower() == "normal disconnection" else 1


def _iterable(value: Any) -> Iterable:
    """Return value if it is iterable for topic extraction."""

    if isinstance(value, Iterable) and not isinstance(value, (str, bytes, dict)):
        return value
    return []


def _write_private_file(path: Path, contents: str) -> None:
    """Write a private TLS file only when contents changed."""

    if path.exists() and path.read_text(encoding="utf-8") == contents:
        return
    path.write_text(contents, encoding="utf-8")
    os.chmod(path, 0o600)
