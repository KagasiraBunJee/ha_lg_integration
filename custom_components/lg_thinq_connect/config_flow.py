"""Config flow for LG ThinQ Connect."""

from __future__ import annotations

import uuid

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_COUNTRY, CONF_TOKEN
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ThinQAuthError, ThinQConnectClient, ThinQError
from .const import (
    CONF_CLIENT_ID,
    CONF_ENABLE_REALTIME,
    CONF_POLL_INTERVAL,
    CONF_REGION,
    DEFAULT_COUNTRY,
    DEFAULT_ENABLE_REALTIME,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_REGION,
    DEVICE_TYPE_AIR_CONDITIONER,
    DOMAIN,
    REGION_BASE_URLS,
    REGION_LABELS,
)


class LGThinQConnectConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle an LG ThinQ Connect config flow."""

    VERSION = 1

    def __init__(self) -> None:
        self._reauth_entry = None

    async def async_step_user(self, user_input=None):
        """Handle the initial step."""

        errors = {}
        if user_input is not None:
            normalized_input = _normalize_input(user_input)
            client_id = f"ha-{uuid.uuid4().hex}"
            client = ThinQConnectClient(
                session=async_get_clientsession(self.hass),
                base_url=REGION_BASE_URLS[normalized_input[CONF_REGION]],
                token=normalized_input[CONF_TOKEN],
                country=normalized_input[CONF_COUNTRY],
                client_id=client_id,
            )

            try:
                devices = await client.get_devices()
            except ThinQAuthError:
                errors["base"] = "invalid_auth"
            except ThinQError:
                errors["base"] = "cannot_connect"
            else:
                if not _has_air_conditioner(devices):
                    errors["base"] = "no_air_conditioners"
                else:
                    await self.async_set_unique_id(
                        f"{DOMAIN}_{normalized_input[CONF_REGION]}_"
                        f"{normalized_input[CONF_COUNTRY]}"
                    )
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title="LG ThinQ Connect",
                        data={
                            CONF_TOKEN: normalized_input[CONF_TOKEN],
                            CONF_REGION: normalized_input[CONF_REGION],
                            CONF_COUNTRY: normalized_input[CONF_COUNTRY],
                            CONF_CLIENT_ID: client_id,
                        },
                        options={
                            CONF_ENABLE_REALTIME: normalized_input[
                                CONF_ENABLE_REALTIME
                            ],
                            CONF_POLL_INTERVAL: normalized_input[
                                CONF_POLL_INTERVAL
                            ],
                        },
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data):
        """Handle reauthentication."""

        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        """Confirm reauthentication."""

        errors = {}
        if user_input is not None:
            entry = self._reauth_entry
            client = ThinQConnectClient(
                session=async_get_clientsession(self.hass),
                base_url=REGION_BASE_URLS[entry.data[CONF_REGION]],
                token=user_input[CONF_TOKEN],
                country=entry.data[CONF_COUNTRY],
                client_id=entry.data[CONF_CLIENT_ID],
            )
            try:
                await client.get_devices()
            except ThinQAuthError:
                errors["base"] = "invalid_auth"
            except ThinQError:
                errors["base"] = "cannot_connect"
            else:
                self.hass.config_entries.async_update_entry(
                    entry,
                    data={
                        **entry.data,
                        CONF_TOKEN: user_input[CONF_TOKEN],
                    },
                )
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): str}),
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        """Return the options flow."""

        return LGThinQConnectOptionsFlow(config_entry)


class LGThinQConnectOptionsFlow(config_entries.OptionsFlow):
    """Handle options for LG ThinQ Connect."""

    def __init__(self, config_entry) -> None:
        self._config_entry = config_entry

    async def async_step_init(self, user_input=None):
        """Manage options."""

        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current = self._config_entry.options.get(
            CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL
        )
        enable_realtime = self._config_entry.options.get(
            CONF_ENABLE_REALTIME, DEFAULT_ENABLE_REALTIME
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_ENABLE_REALTIME,
                        default=enable_realtime,
                    ): bool,
                    vol.Required(CONF_POLL_INTERVAL, default=current): vol.All(
                        vol.Coerce(int), vol.Range(min=30, max=300)
                    ),
                }
            ),
        )


def _user_schema(user_input):
    """Return the config flow schema."""

    defaults = user_input or {}
    return vol.Schema(
        {
            vol.Required(CONF_TOKEN, default=defaults.get(CONF_TOKEN, "")): str,
            vol.Required(
                CONF_REGION,
                default=defaults.get(CONF_REGION, DEFAULT_REGION),
            ): vol.In(REGION_LABELS),
            vol.Required(
                CONF_COUNTRY,
                default=defaults.get(CONF_COUNTRY, DEFAULT_COUNTRY),
            ): str,
            vol.Required(
                CONF_POLL_INTERVAL,
                default=defaults.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
            ): vol.All(vol.Coerce(int), vol.Range(min=30, max=300)),
            vol.Required(
                CONF_ENABLE_REALTIME,
                default=defaults.get(CONF_ENABLE_REALTIME, DEFAULT_ENABLE_REALTIME),
            ): bool,
        }
    )


def _normalize_input(user_input):
    """Normalize config flow input."""

    normalized = dict(user_input)
    normalized[CONF_COUNTRY] = normalized[CONF_COUNTRY].strip().upper()
    token = normalized[CONF_TOKEN].strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    normalized[CONF_TOKEN] = token
    return normalized


def _has_air_conditioner(devices) -> bool:
    """Return whether the device list contains at least one AC."""

    for device in devices:
        info = device.get("deviceInfo") or {}
        if info.get("deviceType") == DEVICE_TYPE_AIR_CONDITIONER:
            return True
    return False
