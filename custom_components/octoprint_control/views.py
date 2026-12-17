"""Routes HTTP de la carte : /api/octoprint_control/...

Toutes passent par l'authentification de Home Assistant : elles fonctionnent
en local comme via Nabu Casa, et la clé API OctoPrint ne quitte jamais le serveur.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import re
import time
import uuid
from collections import OrderedDict
import secrets
from urllib.parse import unquote
from typing import Any

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .api import (
    OctoPrintClient,
    OctoPrintError,
    get_client,
    quote_path,
    safe_filename,
    safe_folder,
)
from .const import (
    API_BASE,
    UPLOAD_PAGE_URL,
    UPLOAD_PUBLIC_URL,
    CACHE_DIRNAME,
    CACHE_MAX_FILES,
    DOMAIN,
    GCODE_EXTENSIONS,
)
from .gcode import build_index, render_layer

_LOGGER = logging.getLogger(__name__)

_PROFILE_TTL = 600  # s
_THUMB_RE = re.compile(r"^[A-Za-z0-9_\-./%?=&+]+$")


def _num(value: Any) -> float | None:
    try:
        return float(str(value).replace("%", "").strip())
    except (TypeError, ValueError):
        return None


def _require_admin(request: web.Request) -> None:
    user = request.get("hass_user")
    if user is None or not user.is_admin:
        raise OctoPrintError(403, "Action réservée aux administrateurs de Home Assistant")


def _clamp(value: Any, low: float, high: float, name: str) -> float:
    num = _num(value)
    if num is None:
        raise OctoPrintError(400, f"Valeur invalide pour {name}")
    return max(low, min(high, num))


# --------------------------------------------------------------------------- cache G-code


class GcodeCache:
    """Garde sur disque les derniers fichiers analysés et leur index de couches."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.dir = hass.config.path(CACHE_DIRNAME)
        self._entries: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._locks: dict[str, asyncio.Lock] = {}

    def _paths(self, path: str) -> tuple[str, str]:
        name = hashlib.sha1(path.encode()).hexdigest()[:20] + ".gcode"
        dest = os.path.join(self.dir, name)
        return dest, dest + ".part"

    async def get(self, client: OctoPrintClient, path: str, date: str | None) -> dict[str, Any]:
        qpath = quote_path(path)
        ent = self._entries.get(path)
        if ent is not None and date and str(ent["key"][0]) == str(date):
            self._entries.move_to_end(path)
            return ent

        lock = self._locks.setdefault(path, asyncio.Lock())
        async with lock:
            info = await client.request("GET", f"api/files/local/{qpath}")
            if not isinstance(info, dict) or info.get("type") == "folder":
                raise OctoPrintError(404, "Fichier introuvable sur OctoPrint")
            key = (info.get("date"), info.get("size"))
            ent = self._entries.get(path)
            if ent is not None and ent["key"] == key:
                self._entries.move_to_end(path)
                return ent

            dest, tmp = self._paths(path)
            await self.hass.async_add_executor_job(lambda: os.makedirs(self.dir, exist_ok=True))
            try:
                await client.download(f"downloads/files/local/{qpath}", tmp)
                await self.hass.async_add_executor_job(os.replace, tmp, dest)
            finally:
                await self.hass.async_add_executor_job(_silent_remove, tmp)
            started = time.monotonic()
            index = await self.hass.async_add_executor_job(build_index, dest)
            _LOGGER.debug(
                "Index G-code %s : %s couches en %.1f s",
                path,
                len(index["starts"]),
                time.monotonic() - started,
            )
            ent = {"key": key, "file": dest, "index": index}
            self._entries[path] = ent
            self._entries.move_to_end(path)
            while len(self._entries) > CACHE_MAX_FILES:
                _, old = self._entries.popitem(last=False)
                await self.hass.async_add_executor_job(_silent_remove, old["file"])
            return ent


def _silent_remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


# --------------------------------------------------------------------------- vues


class _Base(HomeAssistantView):
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    @property
    def store(self) -> dict[str, Any]:
        return self.hass.data.setdefault(DOMAIN, {})

    def error(self, err: Exception) -> web.Response:
        if isinstance(err, OctoPrintError):
            status = err.status if 400 <= err.status < 600 else 502
            return self.json({"error": str(err)}, status_code=status)
        _LOGGER.exception("Erreur inattendue OctoPrint Control")
        return self.json({"error": f"Erreur interne : {err}"}, status_code=500)


class StatusView(_Base):
    url = f"{API_BASE}/status"
    name = "api:octoprint_control:status"

    async def get(self, request: web.Request) -> web.Response:
        try:
            return self.json(await self._status())
        except Exception as err:  # noqa: BLE001
            return self.error(err)

    async def _profile(self, client: OctoPrintClient) -> dict[str, Any] | None:
        cached = self.store.get("profile")
        if cached and time.monotonic() - cached[0] < _PROFILE_TTL:
            return cached[1]
        try:
            data = await client.request("GET", "api/printerprofiles", timeout=8)
        except OctoPrintError:
            return cached[1] if cached else None
        profiles = (data or {}).get("profiles") or {}
        chosen = next((p for p in profiles.values() if p.get("current")), None)
        chosen = chosen or next((p for p in profiles.values() if p.get("default")), None)
        chosen = chosen or next(iter(profiles.values()), None)
        result = None
        if chosen:
            vol = chosen.get("volume") or {}
            result = {
                "name": chosen.get("name"),
                "width": _num(vol.get("width")) or 220,
                "depth": _num(vol.get("depth")) or 220,
                "height": _num(vol.get("height")) or 250,
                "origin": vol.get("origin") or "lowerleft",
                "form": vol.get("formFactor") or "rectangular",
            }
        self.store["profile"] = (time.monotonic(), result)
        return result

    async def _status(self) -> dict[str, Any]:
        client = get_client(self.hass)
        job, printer, conn, dlp, profile = await asyncio.gather(
            client.request("GET", "api/job", timeout=8),
            client.request("GET", "api/printer", timeout=8),
            client.request("GET", "api/connection", timeout=8),
            client.request("GET", "plugin/DisplayLayerProgress/values", timeout=5),
            self._profile(client),
            return_exceptions=True,
        )
        if isinstance(job, Exception):
            raise job if isinstance(job, OctoPrintError) else OctoPrintError(502, str(job))

        job = job or {}
        printer = printer if isinstance(printer, dict) else {}
        conn = conn if isinstance(conn, dict) else {}
        profile = profile if isinstance(profile, dict) else None

        state = printer.get("state") or {}
        flags = state.get("flags") or {"operational": False, "closedOrError": True}
        temps_raw = printer.get("temperature") or {}

        def temp(key: str) -> dict[str, Any] | None:
            t = temps_raw.get(key)
            if not isinstance(t, dict):
                return None
            return {"actual": _num(t.get("actual")), "target": _num(t.get("target"))}

        jinfo = job.get("job") or {}
        jfile = jinfo.get("file") or {}
        filament = jinfo.get("filament") or {}
        fil_mm = sum((_num((v or {}).get("length")) or 0) for v in filament.values() if isinstance(v, dict))

        layer = None
        if isinstance(dlp, dict) and isinstance(dlp.get("layer"), dict):
            lay = dlp.get("layer") or {}
            hei = dlp.get("height") or {}
            layer = {
                "current": _num(lay.get("current")),
                "total": _num(lay.get("total")),
                "height": _num(hei.get("current")),
                "height_total": _num(hei.get("totalWithExtrusion") or hei.get("total")),
                "fan": dlp.get("fanSpeed"),
                "feedrate": dlp.get("feedrate"),
            }

        return {
            "state": {"text": job.get("state") or state.get("text"), "flags": flags},
            "connection": (conn.get("current") or {}).get("state"),
            "job": {
                "file": {
                    "name": jfile.get("display") or jfile.get("name"),
                    "path": jfile.get("path"),
                    "origin": jfile.get("origin"),
                    "size": jfile.get("size"),
                    "date": jfile.get("date"),
                },
                "estimated": _num(jinfo.get("estimatedPrintTime")),
                "filament_mm": fil_mm or None,
            },
            "progress": job.get("progress") or {},
            "temps": {"tool0": temp("tool0"), "bed": temp("bed"), "chamber": temp("chamber")},
            "layer_plugin": layer,
            "profile": profile,
        }


class FilesView(_Base):
    url = f"{API_BASE}/files"
    name = "api:octoprint_control:files"

    async def get(self, request: web.Request) -> web.Response:
        try:
            client = get_client(self.hass)
            data = await client.request("GET", "api/files/local", params={"recursive": "true"})
            files: list[dict[str, Any]] = []
            _flatten((data or {}).get("files") or [], files)
            files.sort(key=lambda f: f.get("date") or 0, reverse=True)
            return self.json({"files": files, "free": (data or {}).get("free"), "total": (data or {}).get("total")})
        except Exception as err:  # noqa: BLE001
            return self.error(err)


def _flatten(items: list[dict[str, Any]], out: list[dict[str, Any]]) -> None:
    for item in items:
        if item.get("type") == "folder":
            _flatten(item.get("children") or [], out)
            continue
        if item.get("type") not in (None, "machinecode"):
            continue
        analysis = item.get("gcodeAnalysis") or {}
        filament = analysis.get("filament") or {}
        length = sum((_num((v or {}).get("length")) or 0) for v in filament.values() if isinstance(v, dict))
        prints = item.get("prints") or {}
        last = prints.get("last") or {}
        path = item.get("path") or item.get("name")
        out.append(
            {
                "name": item.get("display") or item.get("name"),
                "path": path,
                "folder": os.path.dirname(path or ""),
                "size": item.get("size"),
                "date": item.get("date"),
                "estimated": _num(analysis.get("estimatedPrintTime")),
                "filament_mm": length or None,
                "thumbnail": item.get("thumbnail"),
                "success": prints.get("success") or 0,
                "failure": prints.get("failure") or 0,
                "last_success": last.get("success"),
                "last_date": last.get("date"),
            }
        )


class CommandView(_Base):
    url = f"{API_BASE}/command"
    name = "api:octoprint_control:command"

    async def post(self, request: web.Request) -> web.Response:
        try:
            _require_admin(request)
            try:
                body = await request.json()
            except ValueError as err:
                raise OctoPrintError(400, "Requête invalide") from err
            if not isinstance(body, dict):
                raise OctoPrintError(400, "Requête invalide")
            await run_command(get_client(self.hass), body)
            return self.json({"ok": True})
        except Exception as err:  # noqa: BLE001
            return self.error(err)


async def run_command(client: OctoPrintClient, body: dict[str, Any]) -> None:
    """Traduit une commande de la carte en appel API OctoPrint."""
    cmd = body.get("command")
    post = lambda rel, payload: client.request("POST", rel, json_body=payload)  # noqa: E731

    if cmd in ("select", "print"):
        await post(f"api/files/local/{quote_path(body.get('path', ''))}", {"command": "select", "print": cmd == "print"})
    elif cmd == "delete":
        await client.request("DELETE", f"api/files/local/{quote_path(body.get('path', ''))}")
    elif cmd in ("start", "cancel", "restart"):
        await post("api/job", {"command": cmd})
    elif cmd in ("pause", "resume"):
        await post("api/job", {"command": "pause", "action": cmd})
    elif cmd == "jog":
        payload: dict[str, Any] = {"command": "jog"}
        for axis in ("x", "y", "z"):
            if body.get(axis) not in (None, "", 0):
                payload[axis] = _clamp(body[axis], -400, 400, axis.upper())
        if len(payload) == 1:
            raise OctoPrintError(400, "Aucun axe à déplacer")
        await post("api/printer/printhead", payload)
    elif cmd == "home":
        axes = [a for a in (body.get("axes") or ["x", "y", "z"]) if a in ("x", "y", "z")]
        await post("api/printer/printhead", {"command": "home", "axes": axes or ["x", "y", "z"]})
    elif cmd == "extrude":
        await post("api/printer/tool", {"command": "extrude", "amount": _clamp(body.get("amount"), -100, 100, "longueur")})
    elif cmd == "tool_target":
        await post("api/printer/tool", {"command": "target", "targets": {"tool0": _clamp(body.get("target"), 0, 300, "consigne buse")}})
    elif cmd == "bed_target":
        await post("api/printer/bed", {"command": "target", "target": _clamp(body.get("target"), 0, 130, "consigne plateau")})
    elif cmd == "feedrate":
        await post("api/printer/printhead", {"command": "feedrate", "factor": int(_clamp(body.get("factor"), 10, 500, "vitesse"))})
    elif cmd == "flowrate":
        await post("api/printer/tool", {"command": "flowrate", "factor": int(_clamp(body.get("factor"), 50, 150, "débit"))})
    elif cmd == "fan":
        pct = _clamp(body.get("speed"), 0, 100, "ventilateur")
        gcode = "M107" if pct <= 0 else f"M106 S{int(pct * 255 / 100 + 0.5)}"
        await post("api/printer/command", {"commands": [gcode]})
    elif cmd == "motors_off":
        await post("api/printer/command", {"commands": ["M18"]})
    elif cmd == "gcode":
        commands = body.get("commands")
        if isinstance(commands, str):
            commands = [commands]
        if not isinstance(commands, list):
            raise OctoPrintError(400, "Commandes G-code invalides")
        clean = [str(c).replace("\r", " ").replace("\n", " ").strip() for c in commands][:20]
        clean = [c for c in clean if c]
        if not clean:
            raise OctoPrintError(400, "Aucune commande G-code")
        await post("api/printer/command", {"commands": clean})
    elif cmd in ("connect", "disconnect"):
        await post("api/connection", {"command": cmd})
    else:
        raise OctoPrintError(400, f"Commande inconnue : {cmd}")


class UploadView(_Base):
    url = f"{API_BASE}/upload"
    name = "api:octoprint_control:upload"

    async def post(self, request: web.Request) -> web.Response:
        try:
            _require_admin(request)
        except OctoPrintError as err:
            return self.error(err)
        return await receive_upload(self, request)


async def receive_upload(view: _Base, request: web.Request) -> web.Response:
    """Reçoit le fichier en flux et le transmet à OctoPrint (partagé par les deux routes d'envoi)."""
    hass = view.hass
    tmp: str | None = None
    if True:  # bloc conservé pour garder l'indentation d'origine
        try:
            client = get_client(hass)
            cache_dir = hass.config.path(CACHE_DIRNAME)
            await hass.async_add_executor_job(lambda: os.makedirs(cache_dir, exist_ok=True))

            folder = ""
            select = False
            start = False
            filename: str | None = None
            # Lecture en flux : pas de limite de taille côté Home Assistant
            reader = await request.multipart()
            while True:
                part = await reader.next()
                if part is None:
                    break
                if part.name == "file":
                    filename = safe_filename(unquote(part.filename or ""), GCODE_EXTENSIONS)
                    tmp = os.path.join(cache_dir, f"upload_{uuid.uuid4().hex}")
                    fh = await hass.async_add_executor_job(open, tmp, "wb")
                    try:
                        while True:
                            chunk = await part.read_chunk(256 * 1024)
                            if not chunk:
                                break
                            await hass.async_add_executor_job(fh.write, chunk)
                    finally:
                        await hass.async_add_executor_job(fh.close)
                elif part.name == "path":
                    folder = safe_folder(await part.text())
                elif part.name == "select":
                    select = (await part.text()).strip().lower() == "true"
                elif part.name == "print":
                    start = (await part.text()).strip().lower() == "true"

            if not filename or tmp is None:
                raise OctoPrintError(400, "Aucun fichier reçu")

            result = await client.upload_local_file(tmp, filename, folder, select, start)
            done = (result or {}).get("done", True) if isinstance(result, dict) else True
            return view.json({"ok": True, "name": filename, "done": done})
        except Exception as err:  # noqa: BLE001
            return view.error(err)
        finally:
            if tmp:
                await hass.async_add_executor_job(_silent_remove, tmp)


# ------------------------------------------------------------------ envoi via le navigateur du téléphone
# L'appli mobile Home Assistant peut recharger la page au retour du sélecteur de fichiers
# (le fichier choisi est alors perdu). On propose donc une petite page d'envoi autonome,
# ouverte dans le navigateur du téléphone, protégée par un jeton à usage limité dans le temps
# et créé uniquement par un administrateur connecté.

_TOKEN_TTL = 30 * 60  # s


def _tokens(hass: HomeAssistant) -> dict[str, float]:
    store = hass.data.setdefault(DOMAIN, {}).setdefault("upload_tokens", {})
    now = time.monotonic()
    for key in [k for k, exp in store.items() if exp < now]:
        store.pop(key, None)
    return store


def _check_token(hass: HomeAssistant, token: str | None) -> None:
    if not token or token not in _tokens(hass):
        raise OctoPrintError(403, "Lien d'envoi expiré ou invalide : rouvrez-le depuis Home Assistant")


_BACK_RE = re.compile(r"^/[A-Za-z0-9_\-/]{0,120}$")


def _safe_back(path: Any) -> str:
    """Page du tableau de bord où revenir après l'envoi (chemin interne uniquement)."""
    if isinstance(path, str) and _BACK_RE.match(path) and "//" not in path:
        return path
    return ""


class UploadLinkView(_Base):
    url = f"{API_BASE}/upload_link"
    name = "api:octoprint_control:upload_link"

    async def post(self, request: web.Request) -> web.Response:
        try:
            _require_admin(request)
            token = secrets.token_urlsafe(32)
            store = _tokens(self.hass)
            if len(store) > 20:
                store.pop(next(iter(store)))
            store[token] = time.monotonic() + _TOKEN_TTL
            back = ""
            try:
                body = await request.json()
                back = _safe_back((body or {}).get("back"))
            except ValueError:
                pass
            query = f"r={back}&t={token}" if back else f"t={token}"
            return self.json({"url": f"{UPLOAD_PAGE_URL}?{query}", "expires_in": _TOKEN_TTL})
        except Exception as err:  # noqa: BLE001
            return self.error(err)


class UploadPageView(_Base):
    url = UPLOAD_PAGE_URL
    name = "octoprint_control:upload_page"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        token = request.query.get("t")
        try:
            _check_token(self.hass, token)
        except OctoPrintError as err:
            return web.Response(text=_PAGE_EXPIRED.format(msg=str(err)), content_type="text/html", status=403)
        back = _safe_back(request.query.get("r")) or "/"
        page = (
            _UPLOAD_PAGE.replace("__TOKEN__", token)
            .replace("__POST__", UPLOAD_PUBLIC_URL)
            .replace("__BACK__", back)
        )
        return web.Response(text=page, content_type="text/html", headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


class UploadPublicView(_Base):
    url = UPLOAD_PUBLIC_URL
    name = "octoprint_control:upload_public"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        try:
            _check_token(self.hass, request.query.get("t"))
        except OctoPrintError as err:
            return self.error(err)
        return await receive_upload(self, request)


_PAGE_EXPIRED = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Envoi impossible</title><style>body{{background:#111318;color:#e8e8ea;font-family:system-ui,sans-serif;padding:24px}}</style></head>
<body><h2>Envoi impossible</h2><p>{msg}</p></body></html>"""

_UPLOAD_PAGE = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Envoyer un G-code à l'imprimante 3D</title>
<style>
[hidden]{display:none!important}*{box-sizing:border-box}body{margin:0;background:#111318;color:#e8e8ea;font-family:system-ui,-apple-system,Roboto,sans-serif;padding:18px}
.card{max-width:520px;margin:0 auto;background:rgba(36,38,46,.85);border:1px solid rgba(255,255,255,.08);border-radius:18px;padding:18px}
h1{font-size:19px;margin:0 0 4px}p{color:rgba(255,255,255,.6);font-size:14px;margin:0 0 16px}
.pick{display:block;width:100%;padding:18px;border:2px dashed rgba(79,209,255,.6);border-radius:14px;text-align:center;font-size:16px;font-weight:600;color:#fff;background:rgba(79,209,255,.08)}
input[type=file]{display:none}.name{margin:12px 0;font-size:14px;word-break:break-all;color:#4fd1ff;min-height:18px}
label.c{display:flex;align-items:center;gap:10px;font-size:15px;margin:12px 0}label.c input{width:22px;height:22px}
button{width:100%;padding:15px;border-radius:14px;border:1px solid rgba(33,193,124,.7);background:rgba(33,193,124,.25);color:#fff;font-size:16px;font-weight:700;margin-top:8px}
button:disabled{opacity:.35}.bar{height:22px;border-radius:11px;background:rgba(255,255,255,.08);overflow:hidden;position:relative;margin-top:14px}
.bar div{height:100%;width:0;background:#4fd1ff;transition:width .3s}.bar span{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:700}
.back{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;max-width:520px;margin:0 auto 12px;padding:13px;border-radius:14px;border:1px solid rgba(79,209,255,.6);background:rgba(79,209,255,.12);color:#fff;font-size:15px;font-weight:700;text-decoration:none}
.back.big{background:rgba(79,209,255,.3);margin-top:14px}
.msg{margin-top:14px;font-size:15px;padding:10px 12px;border-radius:12px}.ok{background:rgba(33,193,124,.18);color:#7fe0b0}.err{background:rgba(255,90,90,.15);color:#ff9a9a}
</style></head><body><a class="back" id="back" href="__BACK__">&#8592; Retour à Home Assistant</a><div class="card">
<h1>Envoyer un G-code</h1><p>Le fichier est transmis à OctoPrint via Home Assistant. Lien valable 30 minutes.</p>
<label class="pick" for="f">Choisir un fichier .gcode</label><input type="file" id="f">
<div class="name" id="n"></div>
<label class="c"><input type="checkbox" id="sel">Sélectionner après l'envoi</label>
<label class="c"><input type="checkbox" id="pr">Lancer l'impression après l'envoi</label>
<button id="go" disabled>Envoyer</button>
<div class="bar" id="bar" hidden><div id="fill"></div><span id="txt">0 %</span></div>
<div class="msg" id="msg" hidden></div>
<a class="back big" id="back2" href="__BACK__" hidden>&#8592; Retour à Home Assistant</a></div>
<script>
// Sur téléphone, le bouton rouvre l'appli Home Assistant à la page de l'imprimante
(()=>{const p='__BACK__',m=/Android|iPhone|iPad/i.test(navigator.userAgent);
 for(const id of ['back','back2']){const a=document.getElementById(id);if(m)a.href='homeassistant://navigate'+p;
  a.addEventListener('click',()=>{if(m)setTimeout(()=>{try{window.close()}catch(e){}},1500)});}})();
const f=document.getElementById('f'),go=document.getElementById('go'),n=document.getElementById('n'),pr=document.getElementById('pr'),sel=document.getElementById('sel');
const bar=document.getElementById('bar'),fill=document.getElementById('fill'),txt=document.getElementById('txt'),msg=document.getElementById('msg');
const ok=/\.(gcode|gco|g|gc|bgcode)$/i;
f.onchange=()=>{const x=f.files[0];msg.hidden=true;if(!x){go.disabled=true;n.textContent='';return}
 if(!ok.test(x.name)){n.textContent='';show('Ce fichier n\'est pas un G-code (.gcode)',false);go.disabled=true;return}
 n.textContent=x.name+' ('+(x.size/1048576).toFixed(1)+' Mo)';go.disabled=false;};
pr.onchange=()=>{if(pr.checked)sel.checked=true};
function show(t,good){msg.hidden=false;msg.className='msg '+(good?'ok':'err');msg.textContent=t}
go.onclick=()=>{const x=f.files[0];if(!x)return;
 if(pr.checked&&!confirm('Envoyer « '+x.name+' » et lancer l\'impression dès la fin de l\'envoi ?'))return;
 const fd=new FormData();fd.append('select',(sel.checked||pr.checked)?'true':'false');fd.append('print',pr.checked?'true':'false');fd.append('file',x,x.name);
 go.disabled=true;bar.hidden=false;msg.hidden=true;
 const r=new XMLHttpRequest();r.open('POST','__POST__?t=__TOKEN__');
 r.upload.onprogress=e=>{if(!e.lengthComputable)return;const p=e.loaded/e.total*100;fill.style.width=p+'%';txt.textContent=p>=99.9?'Transfert vers OctoPrint…':p.toFixed(0)+' %'};
 r.onload=()=>{let d={};try{d=JSON.parse(r.responseText)}catch(e){}
  if(r.status<300){fill.style.width='100%';txt.textContent='Terminé';show('« '+x.name+' » envoyé'+(pr.checked?', impression lancée.':'.'),true);f.value='';n.textContent='';document.getElementById('back2').hidden=false}
  else{show(d.error||('Erreur HTTP '+r.status),false);go.disabled=false}};
 r.onerror=()=>{show('Erreur réseau pendant l\'envoi',false);go.disabled=false};
 r.send(fd);};
</script></body></html>"""


class LayersView(_Base):
    url = f"{API_BASE}/layers"
    name = "api:octoprint_control:layers"

    async def get(self, request: web.Request) -> web.Response:
        try:
            path = request.query.get("path", "")
            date = request.query.get("date")
            layer = request.query.get("layer")
            cache: GcodeCache = self.store.setdefault("cache", GcodeCache(self.hass))
            ent = await cache.get(get_client(self.hass), path, date)
            index = ent["index"]
            total = len(index["starts"])
            if layer is None:
                return self.json(
                    {
                        "path": path,
                        "date": ent["key"][0],
                        "total": total,
                        "size": index["size"],
                        "starts": index["starts"],
                        "z": index["z"],
                        "bounds": index["bounds"],
                        "method": index["method"],
                    }
                )
            if total == 0:
                raise OctoPrintError(
                    422, "Aperçu indisponible : aucune couche détectée (fichier binaire ou sans extrusion)"
                )
            n = int(_clamp(layer, 0, total - 1, "couche"))
            data = await self.hass.async_add_executor_job(render_layer, ent["file"], index, n)
            return self.json(data)
        except Exception as err:  # noqa: BLE001
            return self.error(err)


class ThumbnailView(_Base):
    url = f"{API_BASE}/thumbnail"
    name = "api:octoprint_control:thumbnail"

    async def get(self, request: web.Request) -> web.Response:
        try:
            rel = request.query.get("url", "")
            if not rel or not _THUMB_RE.match(rel) or ".." in rel or rel.startswith("/") or "://" in rel:
                raise OctoPrintError(400, "Adresse de miniature invalide")
            body, ctype = await get_client(self.hass).fetch_bytes(rel)
            if not ctype.startswith("image/"):
                raise OctoPrintError(415, "La miniature n'est pas une image")
            return web.Response(
                body=body, content_type=ctype, headers={"Cache-Control": "private, max-age=86400"}
            )
        except Exception as err:  # noqa: BLE001
            return self.error(err)


def register_views(hass: HomeAssistant) -> None:
    for view in (
        StatusView, FilesView, CommandView, UploadView, LayersView, ThumbnailView,
        UploadLinkView, UploadPageView, UploadPublicView,
    ):
        hass.http.register_view(view(hass))
