"""Lien public temporaire vers le live de la caméra de l'imprimante.

Un administrateur crée un lien (service ``create_live_link``). Le lien contient un
jeton aléatoire, expire tout seul et ne donne accès qu'à :
- une page « en direct » (image de la caméra + avancement de l'impression),
- le flux de la caméra choisie,
- un résumé de l'impression (état, pourcentage, temps restant, températures).

Aucun accès à Home Assistant ni aux commandes d'OctoPrint. Le lien passe par
l'adresse externe de Home Assistant (Nabu Casa en priorité) : rien à installer
sur le Raspberry Pi d'OctoPrint, aucun service payant en plus.
"""

from __future__ import annotations

import html
import logging
import secrets
import time
from typing import Any

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.helpers.storage import Store

from .api import OctoPrintError, get_client
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

LIVE_BASE = f"/{DOMAIN}/live"
_STORE_KEY = f"{DOMAIN}_live_links"
_MAX_LINKS = 10
_MAX_STREAMS_PER_LINK = 4
_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
}


class LiveLinks:
    """Jetons des liens publics, conservés après un redémarrage de Home Assistant."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store = Store(hass, 1, _STORE_KEY)
        self.links: dict[str, dict[str, Any]] = {}
        self.streams: dict[str, int] = {}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.links = dict(data.get("links", {}))
        self._purge()

    def _purge(self) -> bool:
        now = time.time()
        dead = [t for t, v in self.links.items() if v.get("expires", 0) <= now]
        for t in dead:
            self.links.pop(t, None)
        return bool(dead)

    async def _save(self) -> None:
        await self._store.async_save({"links": self.links})

    async def async_create(self, camera: str, hours: float) -> dict[str, Any]:
        if not camera.startswith("camera.") or self.hass.states.get(camera) is None:
            raise HomeAssistantError(f"Caméra introuvable : {camera}")
        self._purge()
        while len(self.links) >= _MAX_LINKS:
            oldest = min(self.links, key=lambda t: self.links[t]["expires"])
            self.links.pop(oldest)
        token = secrets.token_urlsafe(24)
        expires = time.time() + hours * 3600
        self.links[token] = {"camera": camera, "expires": expires}
        await self._save()
        try:
            base = get_url(self.hass, allow_internal=False, prefer_cloud=True)
        except NoURLAvailableError as err:
            self.links.pop(token, None)
            await self._save()
            raise HomeAssistantError(
                "Home Assistant n'a pas d'adresse accessible depuis Internet "
                "(activez l'accès à distance Nabu Casa ou renseignez l'URL externe)"
            ) from err
        return {
            "url": f"{base}{LIVE_BASE}/{token}",
            "expires": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(expires)),
            "hours": hours,
        }

    async def async_revoke_all(self) -> int:
        count = len(self.links)
        self.links.clear()
        await self._save()
        return count

    def get(self, token: str) -> dict[str, Any] | None:
        if self._purge():
            self.hass.async_create_task(self._save())
        return self.links.get(token)


def live_links(hass: HomeAssistant) -> LiveLinks:
    return hass.data[DOMAIN]["live_links"]


def _expired_page() -> web.Response:
    return web.Response(
        text=_EXPIRED_PAGE, content_type="text/html", status=404, headers=_HEADERS
    )


class LivePageView(HomeAssistantView):
    url = LIVE_BASE + "/{token}"
    name = "octoprint_control:live_page"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, token: str) -> web.Response:
        link = live_links(self.hass).get(token)
        if link is None:
            return _expired_page()
        page = _LIVE_PAGE.replace("__BASE__", html.escape(f"{LIVE_BASE}/{token}")).replace(
            "__EXPIRES__", str(int(link["expires"] * 1000))
        )
        return web.Response(text=page, content_type="text/html", headers=_HEADERS)


class LiveStreamView(HomeAssistantView):
    url = LIVE_BASE + "/{token}/flux"
    name = "octoprint_control:live_stream"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, token: str) -> web.StreamResponse:
        links = live_links(self.hass)
        link = links.get(token)
        if link is None:
            return _expired_page()
        if links.streams.get(token, 0) >= _MAX_STREAMS_PER_LINK:
            return web.Response(text="Trop de spectateurs sur ce lien", status=429, headers=_HEADERS)
        from homeassistant.components.camera import async_get_mjpeg_stream

        links.streams[token] = links.streams.get(token, 0) + 1
        try:
            resp = await async_get_mjpeg_stream(self.hass, request, link["camera"])
        except HomeAssistantError:
            resp = None
        finally:
            links.streams[token] = max(0, links.streams.get(token, 1) - 1)
        if resp is None:
            return web.Response(text="Flux indisponible", status=503, headers=_HEADERS)
        return resp


class LiveSnapshotView(HomeAssistantView):
    url = LIVE_BASE + "/{token}/image"
    name = "octoprint_control:live_snapshot"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, token: str) -> web.Response:
        link = live_links(self.hass).get(token)
        if link is None:
            return _expired_page()
        from homeassistant.components.camera import async_get_image

        try:
            image = await async_get_image(self.hass, link["camera"], timeout=10)
        except HomeAssistantError:
            return web.Response(text="Image indisponible", status=503, headers=_HEADERS)
        return web.Response(body=image.content, content_type=image.content_type, headers=_HEADERS)


class LiveStatusView(HomeAssistantView):
    url = LIVE_BASE + "/{token}/etat"
    name = "octoprint_control:live_status"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, token: str) -> web.Response:
        link = live_links(self.hass).get(token)
        if link is None:
            return web.json_response({"expired": True}, status=404, headers=_HEADERS)
        out: dict[str, Any] = {"expires": int(link["expires"] * 1000)}
        try:
            client = get_client(self.hass)
            job = await client.request("GET", "api/job", timeout=8) or {}
            printer = await client.request("GET", "api/printer", timeout=8) or {}
        except OctoPrintError:
            out["state"] = "Imprimante injoignable"
            return web.json_response(out, headers=_HEADERS)
        prog = job.get("progress") or {}
        name = ((job.get("job") or {}).get("file") or {}).get("display") or ""
        temps = printer.get("temperature") or {}
        out.update(
            {
                "state": job.get("state") or "",
                "file": name,
                "completion": prog.get("completion"),
                "time_left": prog.get("printTimeLeft"),
                "time_spent": prog.get("printTime"),
                "tool": (temps.get("tool0") or {}).get("actual"),
                "bed": (temps.get("bed") or {}).get("actual"),
            }
        )
        return web.json_response(out, headers=_HEADERS)


LIVE_VIEWS = (LivePageView, LiveStreamView, LiveSnapshotView, LiveStatusView)


_EXPIRED_PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Lien expiré</title><style>body{font-family:system-ui,sans-serif;background:#14181f;color:#eee;
display:flex;min-height:90vh;align-items:center;justify-content:center;text-align:center;padding:20px}</style>
</head><body><div><h2>Ce lien a expiré</h2><p>Demandez un nouveau lien à la personne qui vous l'a envoyé.</p></div></body></html>"""

_LIVE_PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Imprimante 3D en direct</title>
<style>
*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;background:#14181f;color:#eee}
main{max-width:860px;margin:auto;padding:14px}h1{font-size:19px;margin:4px 0 12px;display:flex;align-items:center;gap:8px}
.dot{width:10px;height:10px;border-radius:50%;background:#ff4d4d;box-shadow:0 0 8px #ff4d4d;animation:p 1.6s infinite}
@keyframes p{50%{opacity:.35}}
.cam{position:relative;background:#000;border-radius:14px;overflow:hidden;aspect-ratio:16/9}
.cam img{width:100%;height:100%;object-fit:contain;display:block}
.msg{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:#aaa}
.card{background:#1e2430;border-radius:14px;padding:14px;margin-top:12px}
.bar{height:10px;background:#2c3442;border-radius:6px;overflow:hidden;margin:10px 0}
.bar div{height:100%;width:0;background:linear-gradient(90deg,#21c17c,#4fd1ff);transition:width .6s}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px}
.k{font-size:12px;opacity:.6}.v{font-size:18px;font-weight:700;margin-top:2px}
.foot{font-size:12px;opacity:.5;margin-top:12px;text-align:center}
</style></head><body><main>
<h1><span class="dot"></span>Imprimante 3D en direct</h1>
<div class="cam"><img id="cam" alt="Caméra de l'imprimante"><div class="msg" id="msg">Connexion à la caméra…</div></div>
<div class="card">
 <div id="file" style="font-weight:600">—</div>
 <div class="bar"><div id="bar"></div></div>
 <div class="grid">
  <div><div class="k">État</div><div class="v" id="state">—</div></div>
  <div><div class="k">Avancement</div><div class="v" id="pct">—</div></div>
  <div><div class="k">Temps restant</div><div class="v" id="left">—</div></div>
  <div><div class="k">Fin estimée</div><div class="v" id="end">—</div></div>
  <div><div class="k">Buse / plateau</div><div class="v" id="temp">—</div></div>
 </div>
</div>
<div class="foot" id="foot"></div>
</main><script>
const B="__BASE__",EXP=__EXPIRES__;
const $=id=>document.getElementById(id);
const STATES={"Printing":"Impression en cours","Operational":"Prête","Paused":"En pause","Pausing":"Mise en pause",
"Cancelling":"Annulation","Finishing":"Fin d'impression","Offline":"Hors ligne","Error":"Erreur"};
const fmt=s=>{if(s==null||s<0)return"—";s=Math.round(s);const h=Math.floor(s/3600),m=Math.floor(s%3600/60);return h?`${h} h ${String(m).padStart(2,"0")}`:`${m} min`;};
let snap=null;
function useSnapshots(){if(snap)return;$("msg").textContent="";const t=()=>{$("cam").src=`${B}/image?_=${Date.now()}`};t();snap=setInterval(t,2500);}
$("cam").onload=()=>{$("msg").textContent=""};
$("cam").onerror=()=>{if(!snap)useSnapshots();else $("msg").textContent="Caméra indisponible";};
$("cam").src=`${B}/flux`;
async function poll(){
 if(Date.now()>EXP){document.body.innerHTML='<main><h2>Ce lien a expiré</h2></main>';return;}
 try{const r=await fetch(`${B}/etat`,{cache:"no-store"});const d=await r.json();
  if(d.expired){location.reload();return;}
  $("state").textContent=STATES[d.state]||d.state||"—";
  $("file").textContent=d.file||"Aucun fichier en cours";
  const c=d.completion;$("pct").textContent=c==null?"—":`${c.toFixed(1)} %`;$("bar").style.width=`${c||0}%`;
  $("left").textContent=fmt(d.time_left);
  $("end").textContent=d.time_left>0?new Date(Date.now()+d.time_left*1000).toLocaleTimeString("fr-FR",{hour:"2-digit",minute:"2-digit"}):"—";
  $("temp").textContent=d.tool==null?"—":`${Math.round(d.tool)}° / ${Math.round(d.bed||0)}°`;
 }catch(e){$("state").textContent="Connexion perdue";}
 setTimeout(poll,5000);
}
$("foot").textContent="Lien valable jusqu'au "+new Date(EXP).toLocaleString("fr-FR",{weekday:"long",hour:"2-digit",minute:"2-digit"});
poll();
</script></body></html>"""
