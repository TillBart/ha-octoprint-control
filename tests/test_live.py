"""Lien public temporaire vers le live caméra."""

from __future__ import annotations

import time
from unittest.mock import patch

import pytest
from homeassistant.components.camera import Image
from homeassistant.exceptions import HomeAssistantError

from custom_components.octoprint_control.const import DOMAIN

from .test_integration import _setup, octo  # noqa: F401  (fixture)

pytestmark = pytest.mark.enable_socket

CAM = "camera.octoprint_camera"


async def _ready(hass, octo):  # noqa: F811
    await _setup(hass, octo)
    await hass.config.async_update(external_url="https://maison.example.org")
    hass.states.async_set(CAM, "idle")


async def _create(hass, **data):
    resp = await hass.services.async_call(
        DOMAIN, "create_live_link", data, blocking=True, return_response=True
    )
    assert resp["url"].startswith("https://maison.example.org/octoprint_control/live/")
    return resp["url"].removeprefix("https://maison.example.org")


async def test_live_link_page_status_image(hass, hass_client_no_auth, octo):  # noqa: F811
    await _ready(hass, octo)
    path = await _create(hass, hours=2)
    client = await hass_client_no_auth()

    page = await client.get(path)
    assert page.status == 200
    text = await page.text()
    assert "Imprimante 3D en direct" in text and path in text
    assert page.headers["Cache-Control"] == "no-store"

    etat = await client.get(path + "/etat")
    assert etat.status == 200
    data = await etat.json()
    assert "state" in data and "completion" in data and data["expires"] > time.time() * 1000
    assert "api_key" not in str(data).lower()

    with patch(
        "homeassistant.components.camera.async_get_image",
        return_value=Image("image/jpeg", b"jpeg"),
    ) as img:
        r = await client.get(path + "/image")
        assert r.status == 200 and await r.read() == b"jpeg"
        assert img.call_args[0][1] == CAM

    with patch(
        "homeassistant.components.camera.async_get_image",
        side_effect=HomeAssistantError("x"),
    ):
        assert (await client.get(path + "/image")).status == 503


async def test_live_link_invalid_expired_revoked(hass, hass_client_no_auth, octo):  # noqa: F811
    await _ready(hass, octo)
    client = await hass_client_no_auth()
    assert (await client.get("/octoprint_control/live/faux-jeton")).status == 404
    assert (await client.get("/octoprint_control/live/faux-jeton/etat")).status == 404
    assert (await client.get("/octoprint_control/live/faux-jeton/flux")).status == 404

    path = await _create(hass)
    token = path.rsplit("/", 1)[1]
    hass.data[DOMAIN]["live_links"].links[token]["expires"] = time.time() - 1
    assert (await client.get(path)).status == 404

    path = await _create(hass)
    assert (await client.get(path)).status == 200
    await hass.services.async_call(DOMAIN, "revoke_live_links", {}, blocking=True)
    assert (await client.get(path)).status == 404


async def test_live_link_bad_camera_and_no_url(hass, octo):  # noqa: F811
    await _setup(hass, octo)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, "create_live_link", {"camera": "camera.inconnue"}, blocking=True, return_response=True
        )
    hass.states.async_set(CAM, "idle")
    with pytest.raises(HomeAssistantError, match="Internet"):
        await hass.services.async_call(
            DOMAIN, "create_live_link", {}, blocking=True, return_response=True
        )
    assert hass.data[DOMAIN]["live_links"].links == {}


async def test_live_link_survives_reload(hass, octo):  # noqa: F811
    await _ready(hass, octo)
    path = await _create(hass)
    token = path.rsplit("/", 1)[1]
    links = hass.data[DOMAIN]["live_links"]
    from custom_components.octoprint_control.live import LiveLinks

    fresh = LiveLinks(hass)
    fresh._store = links._store  # même stockage
    await fresh.async_load()
    assert token in fresh.links
