"""OctoPrint Control : piloter OctoPrint en entier depuis Home Assistant.

- Routes HTTP authentifiées pour la carte (fichiers, envoi, lancement, couches…)
- Carte Lovelace « custom:octoprint-control-card » chargée automatiquement
- Services pour les automatisations : print_file, upload_file, send_gcode
- Lien public temporaire vers le live caméra : create_live_link, revoke_live_links
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .api import OctoPrintError, get_client, quote_path, safe_filename, safe_folder
from .const import (
    CARD_FILENAME,
    CARD_URL,
    DOMAIN,
    GCODE_EXTENSIONS,
    SERVICE_PRINT_FILE,
    SERVICE_SEND_GCODE,
    SERVICE_UPLOAD_FILE,
    VERSION,
)
from .live import LIVE_VIEWS, LiveLinks, live_links
from .views import register_views, run_command

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PRINT_SCHEMA = vol.Schema(
    {vol.Required("path"): cv.string, vol.Optional("start", default=True): cv.boolean}
)
UPLOAD_SCHEMA = vol.Schema(
    {
        vol.Required("source"): cv.string,
        vol.Optional("folder", default=""): cv.string,
        vol.Optional("select", default=False): cv.boolean,
        vol.Optional("start", default=False): cv.boolean,
    }
)
GCODE_SCHEMA = vol.Schema({vol.Required("commands"): vol.All(cv.ensure_list, [cv.string])})
LIVE_SCHEMA = vol.Schema(
    {
        vol.Optional("camera", default="camera.octoprint_camera"): cv.entity_id,
        vol.Optional("hours", default=4): vol.All(vol.Coerce(float), vol.Range(min=0.25, max=48)),
    }
)
SERVICE_CREATE_LIVE_LINK = "create_live_link"
SERVICE_REVOKE_LIVE_LINKS = "revoke_live_links"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Sert la carte et enregistre les routes (une seule fois)."""
    hass.data.setdefault(DOMAIN, {})
    card_path = Path(__file__).parent / "www" / CARD_FILENAME
    mtime = await hass.async_add_executor_job(os.path.getmtime, card_path)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(card_path), False)]
    )
    # Le paramètre change à chaque mise à jour : le navigateur recharge la carte
    add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}-{int(mtime)}")
    register_views(hass)
    links = LiveLinks(hass)
    await links.async_load()
    hass.data[DOMAIN]["live_links"] = links
    for view in LIVE_VIEWS:
        hass.http.register_view(view(hass))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Enregistre les services."""

    async def _print_file(call: ServiceCall) -> None:
        try:
            quote_path(call.data["path"])
            await run_command(
                get_client(hass),
                {"command": "print" if call.data["start"] else "select", "path": call.data["path"]},
            )
        except OctoPrintError as err:
            raise HomeAssistantError(str(err)) from err

    async def _upload_file(call: ServiceCall) -> None:
        source = call.data["source"]
        if not hass.config.is_allowed_path(source):
            raise HomeAssistantError(
                f"Chemin non autorisé : {source} (ajoutez son dossier à allowlist_external_dirs, ou utilisez /media)"
            )
        if not await hass.async_add_executor_job(os.path.isfile, source):
            raise HomeAssistantError(f"Fichier introuvable : {source}")
        try:
            name = safe_filename(os.path.basename(source), GCODE_EXTENSIONS)
            await get_client(hass).upload_local_file(
                source, name, safe_folder(call.data["folder"]), call.data["select"], call.data["start"]
            )
        except OctoPrintError as err:
            raise HomeAssistantError(str(err)) from err

    async def _send_gcode(call: ServiceCall) -> None:
        try:
            await run_command(get_client(hass), {"command": "gcode", "commands": call.data["commands"]})
        except OctoPrintError as err:
            raise HomeAssistantError(str(err)) from err

    async def _create_live_link(call: ServiceCall) -> ServiceResponse:
        return await live_links(hass).async_create(call.data["camera"], call.data["hours"])

    async def _revoke_live_links(call: ServiceCall) -> None:
        await live_links(hass).async_revoke_all()

    hass.services.async_register(
        DOMAIN,
        SERVICE_CREATE_LIVE_LINK,
        _create_live_link,
        schema=LIVE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(DOMAIN, SERVICE_REVOKE_LIVE_LINKS, _revoke_live_links)
    hass.services.async_register(DOMAIN, SERVICE_PRINT_FILE, _print_file, schema=PRINT_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_UPLOAD_FILE, _upload_file, schema=UPLOAD_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_SEND_GCODE, _send_gcode, schema=GCODE_SCHEMA)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    for service in (
        SERVICE_PRINT_FILE,
        SERVICE_UPLOAD_FILE,
        SERVICE_SEND_GCODE,
        SERVICE_CREATE_LIVE_LINK,
        SERVICE_REVOKE_LIVE_LINKS,
    ):
        hass.services.async_remove(DOMAIN, service)
    hass.data.get(DOMAIN, {}).pop("profile", None)
    return True
