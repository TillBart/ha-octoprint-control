"""Configuration : reprend l'intégration OctoPrint existante (aucune clé à ressaisir)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.const import (
    CONF_API_KEY,
    CONF_HOST,
    CONF_PATH,
    CONF_PORT,
    CONF_SSL,
    CONF_VERIFY_SSL,
)

from .api import OctoPrintError, client_from_data
from .const import CONF_SOURCE_ENTRY, DOMAIN

_MANUAL = "manual"


class OctoPrintControlConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Assistant de configuration."""

    VERSION = 1

    async def _test(self, data: dict[str, Any]) -> str | None:
        try:
            await client_from_data(self.hass, data).request("GET", "api/version", timeout=10)
        except OctoPrintError as err:
            return "invalid_auth" if err.status in (401, 403) else "cannot_connect"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        sources = self.hass.config_entries.async_entries("octoprint")
        if not sources:
            return await self.async_step_manual()

        errors: dict[str, str] = {}
        if user_input is not None:
            choice = user_input["source"]
            if choice == _MANUAL:
                return await self.async_step_manual()
            source = self.hass.config_entries.async_get_entry(choice)
            if source is None:
                errors["base"] = "cannot_connect"
            else:
                error = await self._test(dict(source.data))
                if error:
                    errors["base"] = error
                else:
                    return self.async_create_entry(
                        title=f"OctoPrint {source.title}", data={CONF_SOURCE_ENTRY: choice}
                    )

        options = {e.entry_id: f"OctoPrint – {e.title}" for e in sources}
        options[_MANUAL] = "Saisie manuelle (adresse + clé API)"
        schema = vol.Schema({vol.Required("source", default=sources[0].entry_id): vol.In(options)})
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await self._test(user_input)
            if error:
                errors["base"] = error
            else:
                return self.async_create_entry(title=f"OctoPrint {user_input[CONF_HOST]}", data=user_input)

        defaults = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
                vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, 80)): int,
                vol.Required(CONF_PATH, default=defaults.get(CONF_PATH, "/")): str,
                vol.Required(CONF_API_KEY, default=defaults.get(CONF_API_KEY, "")): str,
                vol.Required(CONF_SSL, default=defaults.get(CONF_SSL, False)): bool,
                vol.Required(CONF_VERIFY_SSL, default=defaults.get(CONF_VERIFY_SSL, True)): bool,
            }
        )
        return self.async_show_form(step_id="manual", data_schema=schema, errors=errors)
