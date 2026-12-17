"""Tests de bout en bout : HA de test + faux serveur OctoPrint local."""

from __future__ import annotations

import io
import json
from unittest.mock import patch

import aiohttp
import pytest
from aiohttp import web
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.octoprint_control.const import CONF_SOURCE_ENTRY, DOMAIN

from .samples import PRUSA

pytestmark = pytest.mark.enable_socket

API_KEY = "CLE-TEST"


class FakeOctoPrint:
    def __init__(self) -> None:
        self.files = {"piece.gcode": PRUSA.encode(), "dossier/cube.gcode": PRUSA.encode()}
        self.calls: list[tuple[str, str, object]] = []
        self.printing = False
        self.filepos = 0
        self.uploads: list[dict] = []

    def app(self) -> web.Application:
        app = web.Application(client_max_size=1024**3)
        app.middlewares.append(self._auth)
        r = app.router
        r.add_get("/api/version", lambda req: web.json_response({"server": "1.10.0"}))
        r.add_get("/api/job", self.job)
        r.add_post("/api/job", self.record)
        r.add_get("/api/printer", self.printer)
        r.add_get("/api/connection", lambda req: web.json_response({"current": {"state": "Operational"}}))
        r.add_post("/api/connection", self.record)
        r.add_get("/api/printerprofiles", self.profiles)
        r.add_get("/api/files/local", self.listing)
        r.add_post("/api/files/local", self.upload)
        r.add_get("/api/files/local/{path:.*}", self.info)
        r.add_post("/api/files/local/{path:.*}", self.record)
        r.add_delete("/api/files/local/{path:.*}", self.delete)
        r.add_get("/downloads/files/local/{path:.*}", self.download)
        r.add_post("/api/printer/printhead", self.record)
        r.add_post("/api/printer/tool", self.record)
        r.add_post("/api/printer/bed", self.record)
        r.add_post("/api/printer/command", self.record)
        r.add_get("/plugin/prusaslicerthumbnails/thumbnail/{name}", self.thumb)
        return app

    @web.middleware
    async def _auth(self, request, handler):
        if request.headers.get("X-Api-Key") != API_KEY:
            return web.json_response({"error": "Invalid API key"}, status=403)
        return await handler(request)

    async def job(self, request):
        return web.json_response(
            {
                "state": "Printing" if self.printing else "Operational",
                "job": {
                    "file": {"name": "piece.gcode", "display": "piece.gcode", "path": "piece.gcode", "origin": "local", "date": 1700000000, "size": len(PRUSA)},
                    "estimatedPrintTime": 3600,
                    "filament": {"tool0": {"length": 1234.5}},
                },
                "progress": {"completion": 42.0, "filepos": self.filepos, "printTime": 600, "printTimeLeft": 900},
            }
        )

    async def printer(self, request):
        return web.json_response(
            {
                "state": {"text": "Printing" if self.printing else "Operational", "flags": {"operational": True, "printing": self.printing, "ready": not self.printing}},
                "temperature": {"tool0": {"actual": 210.3, "target": 210}, "bed": {"actual": 59.8, "target": 60}},
            }
        )

    async def profiles(self, request):
        return web.json_response({"profiles": {"_default": {"name": "Ender", "default": True, "current": True, "volume": {"width": 235, "depth": 235, "height": 250, "origin": "lowerleft", "formFactor": "rectangular"}}}})

    async def listing(self, request):
        return web.json_response(
            {
                "files": [
                    {"type": "machinecode", "name": "piece.gcode", "display": "piece.gcode", "path": "piece.gcode", "origin": "local", "size": 100, "date": 1700000000,
                     "gcodeAnalysis": {"estimatedPrintTime": 3600, "filament": {"tool0": {"length": 1000}}}, "thumbnail": "plugin/prusaslicerthumbnails/thumbnail/piece.png?123",
                     "prints": {"success": 2, "failure": 1, "last": {"success": True, "date": 1700000500}}},
                    {"type": "folder", "name": "dossier", "path": "dossier", "children": [
                        {"type": "machinecode", "name": "cube.gcode", "path": "dossier/cube.gcode", "origin": "local", "size": 50, "date": 1700000100}
                    ]},
                ],
                "free": 10_000_000_000,
            }
        )

    async def info(self, request):
        path = request.match_info["path"]
        if path not in self.files:
            return web.json_response({"error": "File not found"}, status=404)
        return web.json_response({"type": "machinecode", "path": path, "date": 1700000000, "size": len(self.files[path])})

    async def download(self, request):
        path = request.match_info["path"]
        return web.Response(body=self.files[path], content_type="text/plain")

    async def record(self, request):
        body = await request.json() if request.can_read_body else None
        self.calls.append((request.method, request.path, body))
        if request.path.startswith("/api/files/local/") and body and body.get("print") and self.printing:
            return web.json_response({"error": "Printer is already printing"}, status=409)
        return web.Response(status=204)

    async def delete(self, request):
        self.calls.append(("DELETE", request.path, None))
        return web.Response(status=204)

    async def upload(self, request):
        reader = await request.multipart()
        got: dict = {}
        while (part := await reader.next()) is not None:
            if part.name == "file":
                data = await part.read()
                got["filename"] = part.filename
                got["size"] = len(data)
            else:
                got[part.name] = await part.text()
        self.uploads.append(got)
        return web.json_response({"done": True, "files": {"local": {"name": got["filename"]}}}, status=201)

    async def thumb(self, request):
        return web.Response(body=b"\x89PNG\r\n\x1a\nfake", content_type="image/png")


@pytest.fixture
async def octo(aiohttp_server):
    fake = FakeOctoPrint()
    server = await aiohttp_server(fake.app())
    fake.port = server.port
    return fake


async def _setup(hass: HomeAssistant, octo: FakeOctoPrint) -> MockConfigEntry:
    source = MockConfigEntry(
        domain="octoprint",
        title="octopi.local",
        data={"host": "127.0.0.1", "port": octo.port, "ssl": False, "path": "/", "api_key": API_KEY, "verify_ssl": True},
    )
    source.add_to_hass(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="OctoPrint", data={CONF_SOURCE_ENTRY: source.entry_id})
    entry.add_to_hass(hass)
    hass.config.components.add("frontend")
    with patch("custom_components.octoprint_control.add_extra_js_url") as js:
        assert await async_setup_component(hass, DOMAIN, {})
        await hass.async_block_till_done()
        js.assert_called_once()
        assert js.call_args[0][1].startswith("/octoprint_control/octoprint-control-card.js?v=")
    return entry


@pytest.fixture
def no_frontend(hass):
    """Pas de paquet hass_frontend dans l'environnement de test."""
    hass.config.components.add("frontend")
    with patch("custom_components.octoprint_control.add_extra_js_url"):
        yield


async def test_config_flow_reuses_octoprint(hass, octo, no_frontend):
    source = MockConfigEntry(domain="octoprint", title="octopi.local",
                             data={"host": "127.0.0.1", "port": octo.port, "ssl": False, "path": "/", "api_key": API_KEY, "verify_ssl": True})
    source.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] == "form" and result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"source": source.entry_id})
    assert result["type"] == "create_entry"
    assert result["data"] == {CONF_SOURCE_ENTRY: source.entry_id}


async def test_config_flow_manual_bad_key(hass, octo, no_frontend):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["step_id"] == "manual"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "127.0.0.1", "port": octo.port, "path": "/", "api_key": "MAUVAISE", "ssl": False, "verify_ssl": True}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "127.0.0.1", "port": octo.port, "path": "/", "api_key": API_KEY, "ssl": False, "verify_ssl": True}
    )
    assert result["type"] == "create_entry" and result["data"]["api_key"] == API_KEY


async def test_status_files_card(hass, hass_client, octo):
    await _setup(hass, octo)
    client = await hass_client()

    resp = await client.get("/api/octoprint_control/status")
    assert resp.status == 200
    st = await resp.json()
    assert st["job"]["file"]["path"] == "piece.gcode"
    assert st["temps"]["tool0"] == {"actual": 210.3, "target": 210.0}
    assert st["profile"]["width"] == 235
    assert st["layer_plugin"] is None  # plugin absent -> pas d'erreur
    assert st["state"]["flags"]["ready"] is True
    assert st["job"]["filament_mm"] == 1234.5

    resp = await client.get("/api/octoprint_control/files")
    files = (await resp.json())["files"]
    assert [f["path"] for f in files] == ["dossier/cube.gcode", "piece.gcode"]
    assert files[1]["success"] == 2 and files[1]["last_success"] is True
    assert files[0]["folder"] == "dossier"

    resp = await client.get("/api/octoprint_control/thumbnail", params={"url": files[1]["thumbnail"]})
    assert resp.status == 200 and resp.content_type == "image/png"
    resp = await client.get("/api/octoprint_control/thumbnail", params={"url": "../../etc/passwd"})
    assert resp.status == 400
    resp = await client.get("/api/octoprint_control/thumbnail", params={"url": "http://ailleurs/x.png"})
    assert resp.status == 400

    resp = await client.get("/octoprint_control/octoprint-control-card.js")
    assert resp.status == 200
    assert "octoprint-control-card" in await resp.text()


async def test_layers(hass, hass_client, octo):
    await _setup(hass, octo)
    client = await hass_client()
    resp = await client.get("/api/octoprint_control/layers", params={"path": "piece.gcode"})
    idx = await resp.json()
    assert resp.status == 200, idx
    assert idx["total"] == 3 and idx["z"] == [0.2, 0.4, 0.6] and idx["date"] == 1700000000
    resp = await client.get("/api/octoprint_control/layers", params={"path": "piece.gcode", "date": "1700000000", "layer": "0"})
    lay = await resp.json()
    assert lay["layer"] == 0 and len(lay["polylines"]) == 2
    # même date : pas de nouveau téléchargement
    calls_before = len(octo.calls)
    resp = await client.get("/api/octoprint_control/layers", params={"path": "piece.gcode", "date": "1700000000", "layer": "99"})
    assert (await resp.json())["layer"] == 2  # borné
    assert len(octo.calls) == calls_before
    resp = await client.get("/api/octoprint_control/layers", params={"path": "../secret"})
    assert resp.status == 400
    resp = await client.get("/api/octoprint_control/layers", params={"path": "absent.gcode"})
    assert resp.status == 404


async def test_commands(hass, hass_client, octo):
    await _setup(hass, octo)
    client = await hass_client()

    async def cmd(body, status=200):
        resp = await client.post("/api/octoprint_control/command", json=body)
        data = await resp.json()
        assert resp.status == status, data
        return data

    await cmd({"command": "print", "path": "dossier/cube.gcode"})
    assert octo.calls[-1] == ("POST", "/api/files/local/dossier/cube.gcode", {"command": "select", "print": True})
    await cmd({"command": "pause"})
    assert octo.calls[-1][2] == {"command": "pause", "action": "pause"}
    await cmd({"command": "jog", "x": 10, "z": -0.1})
    assert octo.calls[-1][2] == {"command": "jog", "x": 10.0, "z": -0.1}
    await cmd({"command": "home", "axes": ["x", "y", "evil"]})
    assert octo.calls[-1][2] == {"command": "home", "axes": ["x", "y"]}
    await cmd({"command": "fan", "speed": 50})
    assert octo.calls[-1][2] == {"commands": ["M106 S128"]}
    await cmd({"command": "fan", "speed": 0})
    assert octo.calls[-1][2] == {"commands": ["M107"]}
    await cmd({"command": "tool_target", "target": 999})
    assert octo.calls[-1][2] == {"command": "target", "targets": {"tool0": 300.0}}
    await cmd({"command": "gcode", "commands": ["M117 a\nG28", "  ", "M114"]})
    assert octo.calls[-1][2] == {"commands": ["M117 a G28", "M114"]}
    await cmd({"command": "delete", "path": "piece.gcode"})
    assert octo.calls[-1] == ("DELETE", "/api/files/local/piece.gcode", None)
    await cmd({"command": "feedrate", "factor": 150})
    assert octo.calls[-1][2] == {"command": "feedrate", "factor": 150}
    await cmd({"command": "delete", "path": "../x"}, 400)
    await cmd({"command": "nimporte"}, 400)

    octo.printing = True
    data = await cmd({"command": "print", "path": "piece.gcode"}, 409)
    assert "refusée" in data["error"]


async def test_upload(hass, hass_client, octo):
    await _setup(hass, octo)
    client = await hass_client()
    big = b"G1 X1 Y1 E1\n" * 2_000_000  # ~24 Mo : au-delà de la limite de 16 Mo de HA pour un corps lu d'un coup
    form = aiohttp.FormData()
    form.add_field("select", "true")
    form.add_field("print", "false")
    form.add_field("file", io.BytesIO(big), filename="grosse pièce.gcode", content_type="application/octet-stream")
    resp = await client.post("/api/octoprint_control/upload", data=form)
    data = await resp.json()
    assert resp.status == 200, data
    assert octo.uploads[-1] == {"filename": "grosse pièce.gcode", "size": len(big), "select": "true", "print": "false"}

    form = aiohttp.FormData()
    form.add_field("file", io.BytesIO(b"x"), filename="virus.exe")
    resp = await client.post("/api/octoprint_control/upload", data=form)
    assert resp.status == 400

    # fichiers temporaires nettoyés
    import os

    cache = hass.config.path("octoprint_control_cache")
    assert not [f for f in os.listdir(cache) if f.startswith("upload_")]


async def test_non_admin_refused(hass, hass_client, hass_read_only_user, octo):
    await _setup(hass, octo)
    from homeassistant.auth.models import Credentials  # noqa: F401

    token = hass.auth.async_create_access_token(
        await hass.auth.async_create_refresh_token(hass_read_only_user, "https://example.com/app")
    )
    client = await hass_client(token)
    resp = await client.post("/api/octoprint_control/command", json={"command": "pause"})
    assert resp.status == 403
    resp = await client.get("/api/octoprint_control/status")
    assert resp.status == 200  # lecture autorisée


async def test_services(hass, octo, tmp_path):
    await _setup(hass, octo)
    await hass.services.async_call(DOMAIN, "print_file", {"path": "piece.gcode"}, blocking=True)
    assert octo.calls[-1][2] == {"command": "select", "print": True}
    await hass.services.async_call(DOMAIN, "send_gcode", {"commands": ["M117 HA"]}, blocking=True)
    assert octo.calls[-1][2] == {"commands": ["M117 HA"]}

    src = tmp_path / "depuis_ha.gcode"
    src.write_bytes(PRUSA.encode())
    hass.config.allowlist_external_dirs = {str(tmp_path)}
    await hass.services.async_call(DOMAIN, "upload_file", {"source": str(src), "start": True}, blocking=True)
    assert octo.uploads[-1]["filename"] == "depuis_ha.gcode" and octo.uploads[-1]["print"] == "true"

    from homeassistant.exceptions import HomeAssistantError

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(DOMAIN, "upload_file", {"source": "/etc/passwd"}, blocking=True)


async def test_upload_via_browser_link(hass, hass_client, hass_client_no_auth, hass_read_only_user, octo):
    await _setup(hass, octo)
    client = await hass_client()
    anon = await hass_client_no_auth()

    # sans jeton : refusé
    resp = await anon.get("/octoprint_control/envoi")
    assert resp.status == 403
    resp = await anon.post("/octoprint_control/envoi/fichier?t=faux", data=b"x")
    assert resp.status == 403

    # un non-administrateur ne peut pas créer de lien
    token = hass.auth.async_create_access_token(
        await hass.auth.async_create_refresh_token(hass_read_only_user, "https://example.com/app")
    )
    ro = await hass_client(token)
    assert (await ro.post("/api/octoprint_control/upload_link", json={})).status == 403

    # l'administrateur obtient un lien, la page s'ouvre sans être connecté
    resp = await client.post("/api/octoprint_control/upload_link", json={})
    link = (await resp.json())["url"]
    assert link.startswith("/octoprint_control/envoi?t=")
    resp = await anon.get(link)
    assert resp.status == 200
    page = await resp.text()
    assert "Envoyer un G-code" in page and "__TOKEN__" not in page

    tok = link.split("t=")[1]
    form = aiohttp.FormData()
    form.add_field("select", "true")
    form.add_field("print", "true")
    form.add_field("file", io.BytesIO(b"G1 X1\n"), filename="depuis le téléphone.gcode")
    resp = await anon.post(f"/octoprint_control/envoi/fichier?t={tok}", data=form)
    assert resp.status == 200, await resp.text()
    assert octo.uploads[-1]["filename"] == "depuis le téléphone.gcode" and octo.uploads[-1]["print"] == "true"

    # jeton expiré
    hass.data["octoprint_control"]["upload_tokens"][tok] = 0
    resp = await anon.get(link)
    assert resp.status == 403


async def test_upload_page_back_button(hass, hass_client, hass_client_no_auth, octo):
    await _setup(hass, octo)
    client = await hass_client()
    anon = await hass_client_no_auth()
    resp = await client.post("/api/octoprint_control/upload_link", json={"back": "/pour-claude/imprimante-3d"})
    link = (await resp.json())["url"]
    assert link.startswith("/octoprint_control/envoi?r=/pour-claude/imprimante-3d&t=")
    page = await (await anon.get(link)).text()
    assert "Retour à Home Assistant" in page and 'href="/pour-claude/imprimante-3d"' in page
    assert "homeassistant://navigate" in page and "__BACK__" not in page

    # une adresse extérieure n'est jamais reprise dans la page
    for bad in ("https://pirate.example", "//pirate.example", "/x\"><script>", 42):
        resp = await client.post("/api/octoprint_control/upload_link", json={"back": bad})
        link = (await resp.json())["url"]
        assert "r=" not in link
    tok = link.split("t=")[1]
    page = await (await anon.get(f"/octoprint_control/envoi?r=//pirate.example&t={tok}")).text()
    assert "pirate" not in page and 'href="/"' in page
