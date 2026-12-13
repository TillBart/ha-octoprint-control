"""Client HTTP minimal vers l'API REST d'OctoPrint."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any
from urllib.parse import quote

import aiohttp

from homeassistant.const import (
    CONF_API_KEY,
    CONF_HOST,
    CONF_PATH,
    CONF_PORT,
    CONF_SSL,
    CONF_VERIFY_SSL,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_SOURCE_ENTRY, DOMAIN

_LOGGER = logging.getLogger(__name__)

_CHUNK = 256 * 1024


class OctoPrintError(Exception):
    """Erreur renvoyée à la carte avec un code HTTP et un message lisible."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def quote_path(path: str) -> str:
    """Valide et encode un chemin de fichier OctoPrint (pas de « .. »)."""
    path = (path or "").strip().strip("/")
    parts = path.split("/")
    if not path or any(p in ("", ".", "..") for p in parts) or "\\" in path:
        raise OctoPrintError(400, "Chemin de fichier invalide")
    return quote(path, safe="/")


def _error_text(raw: str, status: int) -> str:
    text = (raw or "").strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict) and data.get("error"):
            text = str(data["error"])
    except ValueError:
        pass
    if text.startswith("<"):  # page HTML d'erreur
        text = ""
    text = text[:300]
    if status == 409:
        return "Action refusée par OctoPrint dans l'état actuel de l'imprimante" + (
            f" ({text})" if text else ""
        )
    if status in (401, 403):
        return "Clé API OctoPrint refusée" + (f" ({text})" if text else "")
    if status == 404:
        return "Introuvable sur OctoPrint" + (f" ({text})" if text else "")
    return text or f"Erreur OctoPrint (HTTP {status})"


class OctoPrintClient:
    """Accès à OctoPrint avec la clé API stockée dans Home Assistant."""

    def __init__(
        self,
        hass: HomeAssistant,
        host: str,
        port: int,
        ssl: bool,
        path: str,
        api_key: str,
        verify_ssl: bool = True,
    ) -> None:
        scheme = "https" if ssl else "http"
        base_path = "/" + (path or "/").strip("/")
        if not base_path.endswith("/"):
            base_path += "/"
        self.base = f"{scheme}://{host}:{port}{base_path}"
        self._api_key = api_key
        self._session = async_get_clientsession(hass, verify_ssl=verify_ssl)
        self._hass = hass

    def url(self, rel: str) -> str:
        return self.base + rel.lstrip("/")

    @property
    def headers(self) -> dict[str, str]:
        return {"X-Api-Key": self._api_key}

    async def request(
        self,
        method: str,
        rel: str,
        *,
        json_body: Any = None,
        data: Any = None,
        params: dict[str, str] | None = None,
        timeout: float = 20,
    ) -> Any:
        """Appel JSON. Renvoie le JSON décodé, ou None si pas de contenu."""
        try:
            async with self._session.request(
                method,
                self.url(rel),
                headers=self.headers,
                json=json_body,
                data=data,
                params=params,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                if resp.status >= 400:
                    raise OctoPrintError(
                        resp.status, _error_text(await resp.text(), resp.status)
                    )
                if resp.status == 204:
                    return None
                if resp.content_type == "application/json":
                    return await resp.json()
                await resp.read()
                return None
        except asyncio.TimeoutError as err:
            raise OctoPrintError(504, "OctoPrint ne répond pas (délai dépassé)") from err
        except aiohttp.ClientError as err:
            raise OctoPrintError(502, f"OctoPrint injoignable : {err}") from err

    async def fetch_bytes(self, rel: str, timeout: float = 20) -> tuple[bytes, str]:
        """Télécharge une petite ressource (miniature)."""
        try:
            async with self._session.get(
                self.url(rel),
                headers=self.headers,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                if resp.status >= 400:
                    raise OctoPrintError(
                        resp.status, _error_text(await resp.text(), resp.status)
                    )
                return await resp.read(), resp.content_type or ""
        except asyncio.TimeoutError as err:
            raise OctoPrintError(504, "OctoPrint ne répond pas (délai dépassé)") from err
        except aiohttp.ClientError as err:
            raise OctoPrintError(502, f"OctoPrint injoignable : {err}") from err

    async def download(self, rel: str, dest: str, timeout: float = 600) -> int:
        """Télécharge un fichier en flux vers le disque (gros G-code)."""
        size = 0
        try:
            async with self._session.get(
                self.url(rel),
                headers=self.headers,
                timeout=aiohttp.ClientTimeout(total=timeout, sock_read=60),
            ) as resp:
                if resp.status >= 400:
                    raise OctoPrintError(
                        resp.status, _error_text(await resp.text(), resp.status)
                    )
                fh = await self._hass.async_add_executor_job(open, dest, "wb")
                try:
                    async for chunk in resp.content.iter_chunked(_CHUNK):
                        size += len(chunk)
                        await self._hass.async_add_executor_job(fh.write, chunk)
                finally:
                    await self._hass.async_add_executor_job(fh.close)
        except asyncio.TimeoutError as err:
            raise OctoPrintError(504, "Téléchargement du fichier trop long") from err
        except aiohttp.ClientError as err:
            raise OctoPrintError(502, f"OctoPrint injoignable : {err}") from err
        return size

    async def upload_local_file(
        self,
        local_path: str,
        filename: str,
        folder: str = "",
        select: bool = False,
        start: bool = False,
    ) -> Any:
        """Envoie un fichier présent sur le disque de HA vers OctoPrint."""
        # quote_fields=False : nom de fichier transmis tel quel (espaces, accents)
        form = aiohttp.FormData(quote_fields=False)
        fh = await self._hass.async_add_executor_job(open, local_path, "rb")
        try:
            form.add_field(
                "file", fh, filename=filename, content_type="application/octet-stream"
            )
            if folder:
                form.add_field("path", folder)
            form.add_field("select", "true" if (select or start) else "false")
            form.add_field("print", "true" if start else "false")
            return await self.request("POST", "api/files/local", data=form, timeout=900)
        finally:
            await self._hass.async_add_executor_job(fh.close)


def client_from_data(hass: HomeAssistant, data: dict[str, Any]) -> OctoPrintClient:
    """Construit un client à partir des données d'une entrée de configuration."""
    try:
        return OctoPrintClient(
            hass,
            data[CONF_HOST],
            int(data.get(CONF_PORT) or 80),
            bool(data.get(CONF_SSL, False)),
            data.get(CONF_PATH) or "/",
            data[CONF_API_KEY],
            bool(data.get(CONF_VERIFY_SSL, True)),
        )
    except KeyError as err:
        raise OctoPrintError(503, f"Configuration OctoPrint incomplète ({err})") from err


def get_client(hass: HomeAssistant) -> OctoPrintClient:
    """Client de l'entrée configurée (suit l'intégration OctoPrint officielle)."""
    entries = hass.config_entries.async_entries(DOMAIN)
    if not entries:
        raise OctoPrintError(503, "L'intégration OctoPrint Control n'est pas configurée")
    data = dict(entries[0].data)
    source_id = data.get(CONF_SOURCE_ENTRY)
    if source_id:
        source = hass.config_entries.async_get_entry(source_id)
        if source is None:
            raise OctoPrintError(
                503, "L'intégration OctoPrint d'origine a été supprimée : reconfigurez OctoPrint Control"
            )
        data = dict(source.data)
    return client_from_data(hass, data)


def safe_folder(folder: str) -> str:
    """Valide un dossier de destination OctoPrint (vide = racine)."""
    folder = (folder or "").strip().strip("/")
    if not folder:
        return ""
    quote_path(folder)  # lève si invalide
    return folder


def safe_filename(name: str, extensions: tuple[str, ...]) -> str:
    """Nom de fichier sans chemin, avec une extension G-code."""
    name = os.path.basename((name or "").replace("\\", "/")).strip()
    if not name or name.startswith("."):
        raise OctoPrintError(400, "Nom de fichier invalide")
    if not name.lower().endswith(extensions):
        raise OctoPrintError(
            400, "Seuls les fichiers G-code sont acceptés (" + ", ".join(extensions) + ")"
        )
    return name
