/*
 * OctoPrint Control – carte Lovelace
 * type: custom:octoprint-control-card
 *
 * Options :
 *   title: "Imprimante 3D"        (facultatif)
 *   poll_interval: 2              (secondes)
 *   default_tab: print | files | control
 *   presets: [{name: "PLA", tool: 200, bed: 60}, ...]
 *   camera: camera.octoprint_camera   (auto si présente ; false pour masquer)
 *   camera_mode: stream | snapshot    (snapshot = image rafraîchie, plus léger via Nabu Casa)
 *   print_cards: [ ...cartes HA... ]   (ajoutées sous la vue des couches)
 *   extra_tabs:                         (onglets supplémentaires remplis de cartes HA)
 *     - name: Atelier
 *       icon: mdi:thermometer
 *       cards: [ ...cartes HA, grid_options.columns respecté (12 = pleine largeur)... ]
 */
const OCC_VERSION = "1.3.0";

// Vrai dans l'appli compagnon Home Assistant (Android : externalApp, iOS : getExternalAuth)
function inCompanionApp() {
  try {
    return !!(window.externalApp || (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.getExternalAuth));
  } catch (_e) {
    return false;
  }
}
const OCC_API = "/api/octoprint_control";

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const fmtDur = (s) => {
  if (s == null || isNaN(s) || s < 0) return "—";
  s = Math.round(s);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (h) return `${h} h ${String(m).padStart(2, "0")} min`;
  if (m) return `${m} min`;
  return `${s} s`;
};
const fmtSize = (b) => {
  if (b == null || isNaN(b)) return "—";
  if (b < 1024) return `${b} o`;
  if (b < 1048576) return `${(b / 1024).toFixed(0)} Ko`;
  if (b < 1073741824) return `${(b / 1048576).toFixed(1)} Mo`;
  return `${(b / 1073741824).toFixed(2)} Go`;
};
const fmtDate = (ts) =>
  ts ? new Date(ts * 1000).toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—";
const fmtClock = (ms) => new Date(ms).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
const fmtLen = (mm) => (mm ? `${(mm / 1000).toFixed(2)} m` : "—");
const fmtTemp = (t) => (t && t.actual != null ? `${t.actual.toFixed(1)}°` : "—");
const fmtTarget = (t) => (t && t.target ? `${Math.round(t.target)}°` : "arrêt");

const DEFAULT_PRESETS = [
  { name: "PLA", tool: 200, bed: 60 },
  { name: "PETG", tool: 235, bed: 80 },
];

const STYLE = `
:host { display:block; --occ-bg: rgba(36,38,46,0.55); --occ-bd: rgba(255,255,255,0.08); --occ-accent:#4fd1ff; --occ-ok:#21c17c; --occ-warn:#ffb84d; --occ-err:#ff5a5a; --occ-mute:rgba(255,255,255,0.55); }
ha-card { border-radius:18px; background:var(--occ-bg); border:1px solid var(--occ-bd); padding:14px 16px 16px; color:var(--primary-text-color); overflow:hidden; }
* { box-sizing:border-box; }
[hidden] { display:none !important; }
.head { display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:10px; }
.title { display:flex; align-items:center; gap:8px; font-size:16px; font-weight:700; min-width:0; }
.title span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.badge { padding:3px 10px; border-radius:999px; font-size:11px; font-weight:700; letter-spacing:.5px; text-transform:uppercase; white-space:nowrap; border:1px solid currentColor; }
.tabs { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:12px; background:rgba(255,255,255,0.04); padding:4px; border-radius:14px; }
.tab { flex:1 1 0; min-width:84px; border:0; background:none; color:var(--occ-mute); padding:8px 4px; border-radius:10px; font:inherit; font-size:13px; font-weight:600; cursor:pointer; display:flex; align-items:center; justify-content:center; gap:6px; }
@media (max-width:520px) { .tab { min-width:0; font-size:12px; padding:8px 2px; } .tab ha-icon { display:none; } }
.tab.on { background:rgba(79,209,255,0.16); color:#fff; }
.tab ha-icon { --mdc-icon-size:18px; }
.pane { display:none; } .pane.on { display:block; }
.err { padding:8px 12px; border-radius:12px; background:rgba(255,90,90,.12); border:1px solid rgba(255,90,90,.5); color:#ff9a9a; font-size:13px; margin-bottom:10px; }
.muted { color:var(--occ-mute); }
.small { font-size:12px; }
.row { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.spacer { flex:1; }
.file { font-weight:600; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.bar { position:relative; height:22px; border-radius:11px; background:rgba(255,255,255,0.07); overflow:hidden; margin:10px 0; }
.bar > div { height:100%; background:linear-gradient(90deg, #4fd1ffaa, #4fd1ff); transition:width .6s; }
.bar > span { position:absolute; inset:0; display:flex; align-items:center; justify-content:center; font-size:12px; font-weight:700; }
.stats { display:grid; grid-template-columns:repeat(auto-fill, minmax(110px,1fr)); gap:8px; margin-bottom:10px; }
.stat { background:rgba(255,255,255,0.04); border-radius:12px; padding:8px 10px; }
.stat b { display:block; font-size:15px; margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.stat small { color:var(--occ-mute); font-size:11px; text-transform:uppercase; letter-spacing:.4px; }
button.btn, a.btn { border:1px solid var(--occ-bd); background:rgba(255,255,255,0.06); color:var(--primary-text-color); border-radius:12px; padding:9px 12px; font:inherit; font-size:13px; font-weight:600; cursor:pointer; display:inline-flex; align-items:center; justify-content:center; gap:6px; min-height:38px; }
button.btn ha-icon { --mdc-icon-size:18px; }
button.btn:hover:not(:disabled) { background:rgba(255,255,255,0.12); }
button.btn:disabled { opacity:.35; cursor:not-allowed; }
button.btn.pri { background:rgba(79,209,255,0.18); border-color:rgba(79,209,255,0.6); }
button.btn.ok { background:rgba(33,193,124,0.18); border-color:rgba(33,193,124,0.6); }
button.btn.warn { background:rgba(255,184,77,0.16); border-color:rgba(255,184,77,0.6); }
button.btn.dang { background:rgba(255,90,90,0.14); border-color:rgba(255,90,90,0.55); }
button.btn.sm { padding:5px 8px; min-height:30px; font-size:12px; border-radius:10px; }
button.btn.sel { background:rgba(79,209,255,0.28); border-color:var(--occ-accent); }
.actions { display:grid; grid-template-columns:repeat(4, 1fr); gap:6px; margin-bottom:12px; }
.actions button.btn { padding:8px 4px; font-size:12px; gap:4px; }
.cam { position:relative; background:#000; border:1px solid var(--occ-bd); border-radius:14px; overflow:hidden; margin-bottom:12px; cursor:pointer; }
.cam img { width:100%; display:block; min-height:120px; object-fit:contain; }
.cam .camoff { position:absolute; inset:0; display:flex; align-items:center; justify-content:center; color:var(--occ-mute); font-size:13px; }
.cam .camtag { position:absolute; left:8px; top:8px; background:rgba(0,0,0,0.55); border-radius:8px; padding:2px 8px; font-size:11px; font-weight:700; }
.camhead { display:flex; align-items:center; gap:8px; margin-bottom:6px; }
.xgrid { display:grid; grid-template-columns:repeat(12, minmax(0,1fr)); gap:8px; margin-top:12px; }
.xgrid > div { min-width:0; }
.viewer { background:rgba(0,0,0,0.25); border:1px solid var(--occ-bd); border-radius:14px; padding:10px; }
.canvaswrap { position:relative; width:100%; }
canvas { width:100%; display:block; border-radius:10px; touch-action:pan-y; }
.overlay { position:absolute; inset:0; display:flex; align-items:center; justify-content:center; text-align:center; padding:20px; color:var(--occ-mute); font-size:13px; pointer-events:none; }
input[type=range] { width:100%; accent-color:var(--occ-accent); }
.vlabel { font-size:13px; font-weight:600; }
.legend { display:flex; gap:12px; font-size:11px; color:var(--occ-mute); margin-top:6px; flex-wrap:wrap; }
.legend i { display:inline-block; width:10px; height:3px; border-radius:2px; margin-right:4px; vertical-align:middle; }
.drop { border:2px dashed rgba(255,255,255,0.18); border-radius:14px; padding:14px; text-align:center; margin-bottom:12px; transition:border-color .2s, background .2s; }
.drop.over { border-color:var(--occ-accent); background:rgba(79,209,255,0.08); }
.drop label.chk { display:inline-flex; align-items:center; gap:6px; font-size:13px; margin:8px 8px 0; cursor:pointer; }
input[type=text], input[type=number], input[type=search], select { background:rgba(255,255,255,0.06); border:1px solid var(--occ-bd); color:var(--primary-text-color); border-radius:10px; padding:8px 10px; font:inherit; font-size:13px; min-width:0; }
select option { color:#000; }
.files { display:flex; flex-direction:column; gap:8px; max-height:620px; overflow:auto; padding-right:2px; }
.fitem { display:flex; gap:10px; background:rgba(255,255,255,0.04); border:1px solid transparent; border-radius:14px; padding:8px; }
.fitem.cur { border-color:rgba(79,209,255,0.6); }
.thumb { width:64px; height:64px; flex:none; border-radius:10px; background:rgba(255,255,255,0.05); display:flex; align-items:center; justify-content:center; overflow:hidden; }
.thumb img { width:100%; height:100%; object-fit:contain; }
.thumb ha-icon { --mdc-icon-size:28px; color:var(--occ-mute); }
.finfo { flex:1; min-width:0; }
.fmeta { font-size:11px; color:var(--occ-mute); margin-top:2px; display:flex; flex-wrap:wrap; gap:4px 10px; }
.fbtns { display:flex; gap:6px; margin-top:6px; flex-wrap:wrap; }
.box { background:rgba(255,255,255,0.04); border-radius:14px; padding:10px 12px; margin-bottom:10px; }
.box h4 { margin:0 0 8px; font-size:13px; font-weight:700; display:flex; align-items:center; gap:6px; }
.box h4 ha-icon { --mdc-icon-size:18px; color:var(--occ-accent); }
.jog { display:grid; grid-template-columns:repeat(3, 52px); grid-template-rows:repeat(3, 44px); gap:6px; }
.jog button.btn { min-height:0; padding:0; }
.jogz { display:grid; grid-template-rows:repeat(3, 44px); gap:6px; width:52px; }
.jogz button.btn { min-height:0; padding:0; }
.steps { display:flex; gap:6px; flex-wrap:wrap; }
.term { font-family:monospace; font-size:12px; background:rgba(0,0,0,0.3); border-radius:10px; padding:6px 8px; max-height:120px; overflow:auto; margin-top:8px; white-space:pre-wrap; }
.note { font-size:12px; color:var(--occ-warn); margin-bottom:8px; }
.slider-row { display:grid; grid-template-columns:90px 1fr 52px auto; align-items:center; gap:8px; margin:6px 0; font-size:13px; }
.modal { color:var(--primary-text-color); font-family:var(--primary-font-family, inherit); position:fixed; inset:0; background:rgba(0,0,0,0.55); display:flex; align-items:center; justify-content:center; z-index:9999; padding:20px; }
.modal > div { background:#23252d; border:1px solid var(--occ-bd); border-radius:16px; padding:18px; max-width:420px; width:100%; box-shadow:0 10px 40px rgba(0,0,0,0.5); }
.modal p { margin:0 0 16px; font-size:14px; line-height:1.4; }
.modal .row { justify-content:flex-end; }
.toast { position:absolute; left:50%; bottom:14px; transform:translateX(-50%); background:#2b2e38; border:1px solid var(--occ-bd); border-radius:12px; padding:8px 14px; font-size:13px; box-shadow:0 6px 20px rgba(0,0,0,0.4); z-index:5; max-width:90%; }
.toast.err { border-color:rgba(255,90,90,0.7); color:#ffb0b0; }
.cardwrap { position:relative; }
`;

class OctoPrintControlCard extends HTMLElement {
  constructor() {
    super();
    this._status = null;
    this._files = null;
    this._free = null;
    this._tab = "print";
    this._timer = null;
    this._polling = false;
    this._wasActive = false;
    this._indexes = new Map(); // path|date -> index
    this._layers = new Map(); // path|date|n -> layer data
    this._thumbs = new Map(); // url -> blob URL | "loading" | "error"
    this._preview = { path: null, date: null, name: null, layer: 0, follow: true };
    this._viewMode = "part";
    this._viewMsg = "";
    this._jogStep = 10;
    this._history = [];
    this._search = "";
    this._sort = "date";
    this._uploading = false;
  }

  static getStubConfig() {
    return { title: "Imprimante 3D" };
  }

  setConfig(config) {
    this._config = { poll_interval: 2, default_tab: "print", presets: DEFAULT_PRESETS, ...(config || {}) };
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this._tab = this._config.default_tab;
      this._build();
    }
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._start();
    this._updateCam();
    (this._extraEls || []).forEach((el) => (el.hass = hass));
  }

  getCardSize() {
    return 14;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto", min_columns: 6 };
  }

  connectedCallback() {
    this._start();
  }

  disconnectedCallback() {
    this._stop();
    this._stopCam();
  }

  // ------------------------------------------------------------------ caméra
  _camEntity() {
    const c = this._config.camera;
    if (c === false || c === "none") return null;
    if (c) return c;
    return this._hass && this._hass.states["camera.octoprint_camera"] ? "camera.octoprint_camera" : null;
  }

  _stopCam() {
    const img = this.shadowRoot && this.$("cam-img");
    if (img && img.getAttribute("src")) {
      img.removeAttribute("src"); // coupe le flux (économise la bande passante)
      img.dataset.src = "";
    }
    clearInterval(this._camTimer);
    this._camTimer = null;
  }

  _updateCam() {
    if (!this.shadowRoot || !this._hass) return;
    const ent = this._camEntity();
    const block = this.$("cam-block");
    block.hidden = !ent;
    if (!ent) return this._stopCam();
    const hidden = !!this._camHidden;
    this.$("cam").hidden = hidden;
    this.$("cam-toggle").innerHTML = hidden ? '<ha-icon icon="mdi:eye"></ha-icon>Afficher' : '<ha-icon icon="mdi:eye-off"></ha-icon>Masquer';
    const st = this._hass.states[ent];
    const off = this.$("cam-off");
    const img = this.$("cam-img");
    const visible = this.isConnected && this._tab === "print" && !hidden && !document.hidden;
    if (!st || st.state === "unavailable" || !st.attributes.entity_picture) {
      off.hidden = false;
      off.textContent = "Caméra indisponible";
      this.$("cam-tag").hidden = true;
      return this._stopCam();
    }
    if (!visible) return this._stopCam();
    const snapshot = this._config.camera_mode === "snapshot";
    const pic = st.attributes.entity_picture;
    this.$("cam-tag").hidden = false;
    this.$("cam-tag").textContent = snapshot ? "IMAGE" : "EN DIRECT";
    if (snapshot) {
      const refresh = () => {
        const s = this._hass.states[ent];
        if (s && s.attributes.entity_picture) img.src = `${s.attributes.entity_picture}&t=${Date.now()}`;
      };
      if (!this._camTimer) {
        refresh();
        this._camTimer = setInterval(refresh, 2000);
      }
    } else {
      const url = pic.replace("/api/camera_proxy/", "/api/camera_proxy_stream/");
      if (img.dataset.src !== url) {
        img.dataset.src = url;
        img.src = url;
        // un flux MJPEG ne signale pas toujours « load » : on retire le message après 4 s sans erreur
        clearTimeout(this._camOk);
        this._camOk = setTimeout(() => {
          if (img.dataset.src === url && img.naturalWidth) this.$("cam-off").hidden = true;
        }, 4000);
      }
    }
  }

  // ------------------------------------------------------------------ cycle de vie
  _start() {
    if (!this._hass || !this.isConnected || this._timer || !this.shadowRoot) return;
    const every = Math.max(1, Number(this._config.poll_interval) || 2) * 1000;
    this._poll();
    this._timer = setInterval(() => this._poll(), every);
    if (!this._files) this._loadFiles();
    if (!this._ro) {
      this._ro = new ResizeObserver(() => this._draw());
      this._ro.observe(this.$("canvaswrap"));
    }
    this._onVis = () => {
      if (!document.hidden) this._poll();
      this._updateCam();
    };
    document.addEventListener("visibilitychange", this._onVis);
  }

  _stop() {
    clearInterval(this._timer);
    this._timer = null;
    if (this._onVis) document.removeEventListener("visibilitychange", this._onVis);
  }

  $(id) {
    return this.shadowRoot.getElementById(id);
  }

  // ------------------------------------------------------------------ API
  async _api(method, path, body) {
    const init = { method, headers: {} };
    if (body !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    const resp = await this._hass.fetchWithAuth(OCC_API + path, init);
    let data = null;
    try {
      data = await resp.json();
    } catch (_e) {
      data = null;
    }
    if (!resp.ok) throw new Error((data && data.error) || `Erreur HTTP ${resp.status}`);
    return data;
  }

  async _cmd(body, okMsg) {
    try {
      await this._api("POST", "/command", body);
      if (okMsg) this._toast(okMsg);
      setTimeout(() => this._poll(), 400);
      return true;
    } catch (e) {
      this._toast(e.message, true);
      return false;
    }
  }

  async _poll() {
    if (this._polling || document.hidden || !this._hass) return;
    this._polling = true;
    try {
      this._status = await this._api("GET", "/status");
    } catch (e) {
      this._status = { error: e.message };
    } finally {
      this._polling = false;
    }
    const active = this._isActive();
    if (this._wasActive && !active) this._loadFiles(); // fin d'impression : rafraîchir l'historique
    this._wasActive = active;
    this._updateStatus();
    this._followJob();
  }

  // ------------------------------------------------------------------ état
  _flags() {
    return (this._status && this._status.state && this._status.state.flags) || {};
  }

  _isActive() {
    const f = this._flags();
    return !!(f.printing || f.paused || f.pausing || f.cancelling || f.finishing || f.resuming);
  }

  _stateInfo() {
    const s = this._status;
    if (!s) return ["Chargement…", "#8a8f98"];
    if (s.error) return ["Indisponible", "#8a8f98"];
    const f = s.state.flags || {};
    const conn = String(s.connection || "");
    if (f.error) return ["Erreur", "#ff5a5a"];
    if (f.cancelling) return ["Annulation…", "#ff8a3d"];
    if (f.pausing) return ["Mise en pause…", "#ffb84d"];
    if (f.paused) return ["En pause", "#ffb84d"];
    if (f.resuming) return ["Reprise…", "#4fd1ff"];
    if (f.finishing) return ["Finalisation…", "#4fd1ff"];
    if (f.printing) return ["Impression", "#4fd1ff"];
    if (f.ready || f.operational) return ["Prête", "#21c17c"];
    if (/connect|open|detect/i.test(conn)) return ["Connexion…", "#cdbb6a"];
    if (/error/i.test(conn)) return ["Erreur", "#ff5a5a"];
    return ["Déconnectée", "#8a8f98"];
  }

  _jobFile() {
    const f = this._status && this._status.job && this._status.job.file;
    return f && f.path ? f : null;
  }

  // ------------------------------------------------------------------ construction
  _build() {
    const presets = (this._config.presets || [])
      .map((p, i) => `<button class="btn sm" data-preset="${i}">${esc(p.name)} ${esc(p.tool)}°/${esc(p.bed)}°</button>`)
      .join("");
    this.shadowRoot.innerHTML = `
<style>${STYLE}</style>
<ha-card><div class="cardwrap">
  <div class="head">
    <div class="title"><ha-icon icon="mdi:printer-3d-nozzle"></ha-icon><span>${esc(this._config.title || "OctoPrint")}</span></div>
    <span class="badge" id="badge">…</span>
  </div>
  <div id="err" class="err" hidden></div>
  <div class="tabs">
    <button class="tab" data-tab="print"><ha-icon icon="mdi:printer-3d"></ha-icon>Impression</button>
    <button class="tab" data-tab="files"><ha-icon icon="mdi:file-multiple"></ha-icon>Fichiers</button>
    <button class="tab" data-tab="control"><ha-icon icon="mdi:gamepad-variant"></ha-icon>Contrôle</button>
  </div>

  <!-- ===================== IMPRESSION ===================== -->
  <div class="pane" id="pane-print">
    <div class="row"><ha-icon icon="mdi:file-document-outline" class="muted"></ha-icon><div class="file" id="jobfile">Aucun fichier sélectionné</div></div>
    <div class="bar"><div id="barfill" style="width:0%"></div><span id="bartext">0 %</span></div>
    <div class="stats">
      <div class="stat"><small>Couche</small><b id="s-layer">—</b></div>
      <div class="stat"><small>Hauteur</small><b id="s-z">—</b></div>
      <div class="stat"><small>Écoulé</small><b id="s-elapsed">—</b></div>
      <div class="stat"><small>Restant</small><b id="s-left">—</b></div>
      <div class="stat"><small>Fin estimée</small><b id="s-eta">—</b></div>
      <div class="stat"><small>Buse</small><b id="s-tool">—</b></div>
      <div class="stat"><small>Plateau</small><b id="s-bed">—</b></div>
      <div class="stat"><small>Filament</small><b id="s-fil">—</b></div>
    </div>
    <div class="actions">
      <button class="btn ok" id="b-start"><ha-icon icon="mdi:play"></ha-icon>Imprimer</button>
      <button class="btn warn" id="b-pause"><ha-icon icon="mdi:pause"></ha-icon>Pause</button>
      <button class="btn ok" id="b-resume"><ha-icon icon="mdi:play-pause"></ha-icon>Reprendre</button>
      <button class="btn dang" id="b-cancel"><ha-icon icon="mdi:stop"></ha-icon>Annuler</button>
    </div>
    <div id="cam-block" hidden>
      <div class="camhead"><span class="vlabel">Caméra</span><span class="spacer"></span>
        <button class="btn sm" id="cam-toggle"><ha-icon icon="mdi:eye-off"></ha-icon>Masquer</button></div>
      <div class="cam" id="cam"><img id="cam-img" alt=""><div class="camoff" id="cam-off">Connexion à la caméra…</div><span class="camtag" id="cam-tag">EN DIRECT</span></div>
    </div>
    <div class="viewer">
      <div class="row" style="margin-bottom:6px">
        <span class="vlabel" id="v-label">Vue des couches</span>
        <span class="spacer"></span>
        <button class="btn sm" id="v-mode" title="Cadrage">Pièce</button>
        <button class="btn sm" id="v-follow" title="Suivre la couche en cours"><ha-icon icon="mdi:crosshairs-gps"></ha-icon>Suivre</button>
      </div>
      <div class="small muted" id="v-file" style="margin-bottom:6px"></div>
      <div class="canvaswrap" id="canvaswrap"><canvas id="cv"></canvas><div class="overlay" id="v-msg"></div></div>
      <div class="row" style="margin-top:8px">
        <button class="btn sm" id="v-prev"><ha-icon icon="mdi:chevron-left"></ha-icon></button>
        <input type="range" id="v-slider" min="0" max="0" value="0" style="flex:1">
        <button class="btn sm" id="v-next"><ha-icon icon="mdi:chevron-right"></ha-icon></button>
      </div>
      <div class="legend" id="v-legend"></div>
    </div>
    <div class="xgrid" id="x-print"></div>
  </div>
  <div id="xpanes">
  <!-- ===================== FICHIERS ===================== -->
  <div class="pane" id="pane-files">
    <div class="drop" id="drop">
      <div class="row" style="justify-content:center">
        <ha-icon icon="mdi:upload"></ha-icon>
        <span>Glissez un G-code ici ou</span>
        <button class="btn pri" id="u-pick"><ha-icon icon="mdi:folder-open"></ha-icon>Choisir un fichier</button>
      </div>
      <div class="row" style="justify-content:center;margin-top:8px">
        <a class="btn" id="u-ext" target="_blank" rel="noopener" href="#" style="text-decoration:none"><ha-icon icon="mdi:open-in-new"></ha-icon>Envoyer via le navigateur du téléphone</a>
      </div>
      <div class="small muted" id="u-ext-hint" style="margin-top:4px">Si l'appli Home Assistant revient à l'accueil quand vous choisissez un fichier, utilisez ce bouton : l'envoi se fait dans Chrome / Safari.</div>
      <div hidden>
        <input type="file" id="u-input" hidden>
      </div>
      <div>
        <label class="chk"><input type="checkbox" id="u-select">Sélectionner après l'envoi</label>
        <label class="chk"><input type="checkbox" id="u-print">Lancer l'impression après l'envoi</label>
      </div>
      <div id="u-prog" hidden>
        <div class="bar"><div id="u-fill" style="width:0%"></div><span id="u-text">0 %</span></div>
      </div>
    </div>
    <div class="row" style="margin-bottom:10px">
      <input type="search" id="f-search" placeholder="Rechercher…" style="flex:1">
      <select id="f-sort"><option value="date">Plus récents</option><option value="name">Nom</option><option value="size">Taille</option></select>
      <button class="btn sm" id="f-refresh" title="Actualiser"><ha-icon icon="mdi:refresh"></ha-icon></button>
    </div>
    <div class="small muted" id="f-info" style="margin-bottom:8px"></div>
    <div class="files" id="f-list"><div class="muted small">Chargement…</div></div>
  </div>

  <!-- ===================== CONTRÔLE ===================== -->
  <div class="pane" id="pane-control">
    <div class="box">
      <h4><ha-icon icon="mdi:usb-port"></ha-icon>Connexion</h4>
      <div class="row"><span id="c-conn" class="muted">—</span><span class="spacer"></span>
        <button class="btn sm ok" id="c-connect">Connecter</button>
        <button class="btn sm dang" id="c-disconnect">Déconnecter</button></div>
    </div>
    <div class="note" id="c-busy" hidden>Impression en cours : les mouvements manuels sont bloqués (comme dans OctoPrint).</div>
    <div class="box">
      <h4><ha-icon icon="mdi:axis-arrow"></ha-icon>Déplacements</h4>
      <div class="row" style="align-items:flex-start;gap:14px">
        <div class="jog">
          <span></span><button class="btn mv" data-jog="y" data-dir="1" title="Y+"><ha-icon icon="mdi:arrow-up"></ha-icon></button><span></span>
          <button class="btn mv" data-jog="x" data-dir="-1" title="X-"><ha-icon icon="mdi:arrow-left"></ha-icon></button>
          <button class="btn mv" data-home="x,y" title="Origine X/Y"><ha-icon icon="mdi:home"></ha-icon></button>
          <button class="btn mv" data-jog="x" data-dir="1" title="X+"><ha-icon icon="mdi:arrow-right"></ha-icon></button>
          <span></span><button class="btn mv" data-jog="y" data-dir="-1" title="Y-"><ha-icon icon="mdi:arrow-down"></ha-icon></button><span></span>
        </div>
        <div class="jogz">
          <button class="btn mv" data-jog="z" data-dir="1" title="Z+"><ha-icon icon="mdi:arrow-up-bold"></ha-icon></button>
          <button class="btn mv" data-home="z" title="Origine Z"><ha-icon icon="mdi:home-floor-0"></ha-icon></button>
          <button class="btn mv" data-jog="z" data-dir="-1" title="Z-"><ha-icon icon="mdi:arrow-down-bold"></ha-icon></button>
        </div>
        <div style="flex:1;min-width:150px">
          <div class="small muted" style="margin-bottom:6px">Pas (mm)</div>
          <div class="steps" id="c-steps">
            ${[0.1, 1, 10, 100].map((s) => `<button class="btn sm" data-step="${s}">${s}</button>`).join("")}
          </div>
          <div class="row" style="margin-top:10px">
            <button class="btn sm mv" data-home="x,y,z"><ha-icon icon="mdi:home-import-outline"></ha-icon>Origine XYZ</button>
            <button class="btn sm mv" id="c-motors"><ha-icon icon="mdi:engine-off"></ha-icon>Moteurs off</button>
          </div>
        </div>
      </div>
    </div>
    <div class="box">
      <h4><ha-icon icon="mdi:printer-3d-nozzle-outline"></ha-icon>Extrudeur</h4>
      <div class="row">
        <input type="number" id="c-amount" value="5" min="0.1" max="100" step="0.1" style="width:80px"><span class="small muted">mm</span>
        <button class="btn sm mv" id="c-extrude"><ha-icon icon="mdi:arrow-down-circle-outline"></ha-icon>Extruder</button>
        <button class="btn sm mv" id="c-retract"><ha-icon icon="mdi:arrow-up-circle-outline"></ha-icon>Rétracter</button>
      </div>
    </div>
    <div class="box">
      <h4><ha-icon icon="mdi:thermometer"></ha-icon>Températures</h4>
      <div class="row" style="margin-bottom:6px;gap:6px">
        <span style="width:52px">Buse</span><b id="c-tool" style="min-width:96px">—</b><span class="spacer"></span>
        <input type="number" id="c-tool-t" min="0" max="300" step="1" placeholder="°C" style="width:62px">
        <button class="btn sm" id="c-tool-set">Régler</button><button class="btn sm" id="c-tool-off">Arrêt</button>
      </div>
      <div class="row" style="margin-bottom:6px;gap:6px">
        <span style="width:52px">Plateau</span><b id="c-bed" style="min-width:96px">—</b><span class="spacer"></span>
        <input type="number" id="c-bed-t" min="0" max="130" step="1" placeholder="°C" style="width:62px">
        <button class="btn sm" id="c-bed-set">Régler</button><button class="btn sm" id="c-bed-off">Arrêt</button>
      </div>
      <div class="row">${presets}<button class="btn sm" id="c-cool"><ha-icon icon="mdi:snowflake"></ha-icon>Tout couper</button></div>
    </div>
    <div class="box">
      <h4><ha-icon icon="mdi:tune-variant"></ha-icon>Réglages en cours d'impression</h4>
      <div class="slider-row"><span>Ventilateur</span><input type="range" id="c-fan" min="0" max="100" step="5" value="100"><b id="c-fan-v">100 %</b><button class="btn sm" id="c-fan-off">Off</button></div>
      <div class="slider-row"><span>Vitesse</span><input type="range" id="c-feed" min="50" max="200" step="5" value="100"><b id="c-feed-v">100 %</b><button class="btn sm" id="c-feed-r">100 %</button></div>
      <div class="slider-row"><span>Débit</span><input type="range" id="c-flow" min="75" max="125" step="1" value="100"><b id="c-flow-v">100 %</b><button class="btn sm" id="c-flow-r">100 %</button></div>
      <div class="small muted">OctoPrint ne renvoie pas ces valeurs : le curseur montre la dernière valeur envoyée d'ici.</div>
    </div>
    <div class="box">
      <h4><ha-icon icon="mdi:console"></ha-icon>Terminal G-code</h4>
      <div class="row">
        <input type="text" id="c-gcode" placeholder="ex. M114, G28 X, M117 Bonjour" style="flex:1">
        <button class="btn sm pri" id="c-send"><ha-icon icon="mdi:send"></ha-icon>Envoyer</button>
      </div>
      <div class="term" id="c-term"><span class="muted">Commandes envoyées (les réponses de l'imprimante restent visibles dans le terminal d'OctoPrint).</span></div>
    </div>
  </div>
  </div>
  <div id="toast" class="toast" hidden></div>
</div></ha-card>`;
    this._bind();
    this._buildExtras();
    this._setTab(this._tab);
    this._setStep(this._jogStep);
  }

  _bind() {
    const r = this.shadowRoot;
    r.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => this._setTab(b.dataset.tab)));

    // Impression
    this.$("b-start").addEventListener("click", async () => {
      const f = this._jobFile();
      if (f && (await this._confirm(`Lancer l'impression de « ${f.name} » ?`))) this._cmd({ command: "start" }, "Impression lancée");
    });
    this.$("b-pause").addEventListener("click", () => this._cmd({ command: "pause" }, "Mise en pause demandée"));
    this.$("b-resume").addEventListener("click", () => this._cmd({ command: "resume" }, "Reprise demandée"));
    this.$("b-cancel").addEventListener("click", async () => {
      if (await this._confirm("Annuler l'impression en cours ? La pièce sera perdue.", "Annuler l'impression", "dang"))
        this._cmd({ command: "cancel" }, "Annulation demandée");
    });

    // Caméra
    const img = this.$("cam-img");
    img.addEventListener("load", () => (this.$("cam-off").hidden = true));
    img.addEventListener("error", () => {
      if (!img.getAttribute("src")) return;
      this.$("cam-off").hidden = false;
      this.$("cam-off").textContent = "Flux caméra interrompu, nouvel essai…";
      img.dataset.src = "";
      setTimeout(() => this._updateCam(), 3000);
    });
    this.$("cam").addEventListener("click", () => {
      const ent = this._camEntity();
      if (ent) this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: ent }, bubbles: true, composed: true }));
    });
    this.$("cam-toggle").addEventListener("click", () => {
      this._camHidden = !this._camHidden;
      this._updateCam();
    });

    // Vue des couches
    this.$("v-mode").addEventListener("click", () => {
      this._viewMode = this._viewMode === "part" ? "bed" : "part";
      this.$("v-mode").textContent = this._viewMode === "part" ? "Pièce" : "Plateau";
      this._draw();
    });
    this.$("v-follow").addEventListener("click", () => {
      this._preview.follow = true;
      this._preview.path = null; // forcer le rechargement sur le fichier en cours
      this._followJob(true);
    });
    const slider = this.$("v-slider");
    slider.addEventListener("input", () => {
      this._preview.follow = false;
      this._setLayer(Number(slider.value), true);
    });
    this.$("v-prev").addEventListener("click", () => {
      this._preview.follow = false;
      this._setLayer(this._preview.layer - 1);
    });
    this.$("v-next").addEventListener("click", () => {
      this._preview.follow = false;
      this._setLayer(this._preview.layer + 1);
    });

    // Fichiers
    const input = this.$("u-input");
    this.$("u-pick").addEventListener("click", () => input.click());
    input.addEventListener("change", () => {
      if (input.files && input.files[0]) this._upload(input.files[0]);
      input.value = "";
    });
    const drop = this.$("drop");
    ["dragenter", "dragover"].forEach((ev) =>
      drop.addEventListener(ev, (e) => {
        e.preventDefault();
        drop.classList.add("over");
      })
    );
    ["dragleave", "drop"].forEach((ev) =>
      drop.addEventListener(ev, (e) => {
        e.preventDefault();
        drop.classList.remove("over");
      })
    );
    drop.addEventListener("drop", (e) => {
      const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) this._upload(f);
    });
    this.$("u-ext").addEventListener("click", (e) => {
      const href = this.$("u-ext").getAttribute("href");
      const stale = !this._linkAt || Date.now() - this._linkAt > 25 * 60 * 1000;
      if (!href || href === "#" || stale) {
        e.preventDefault();
        this._toast("Lien d'envoi en préparation, appuyez à nouveau dans un instant");
        this._refreshUploadLink(true);
        return;
      }
      setTimeout(() => this._refreshUploadLink(true), 1500);
    });
    // Dans l'appli Home Assistant (Android / iOS), le sélecteur de fichiers fait souvent
    // recharger la page et le fichier est perdu : on passe directement par le navigateur.
    if (inCompanionApp()) {
      this.$("u-pick").hidden = true;
      const ext = this.$("u-ext");
      ext.classList.add("pri");
      ext.innerHTML = '<ha-icon icon="mdi:folder-open"></ha-icon>Choisir et envoyer un fichier';
      this.$("u-ext-hint").textContent =
        "Dans l'appli, l'envoi s'ouvre dans le navigateur du téléphone (Chrome / Safari) : l'appli ne peut plus revenir à l'accueil et perdre le fichier.";
    }
    this.$("u-print").addEventListener("change", (e) => {
      if (e.target.checked) this.$("u-select").checked = true;
    });
    this.$("f-search").addEventListener("input", (e) => {
      this._search = e.target.value.toLowerCase();
      this._renderFiles();
    });
    this.$("f-sort").addEventListener("change", (e) => {
      this._sort = e.target.value;
      this._renderFiles();
    });
    this.$("f-refresh").addEventListener("click", () => this._loadFiles(true));
    this.$("f-list").addEventListener("click", (e) => this._onFileClick(e));

    // Contrôle
    this.$("c-connect").addEventListener("click", () => this._cmd({ command: "connect" }, "Connexion demandée"));
    this.$("c-disconnect").addEventListener("click", async () => {
      if (await this._confirm("Déconnecter l'imprimante d'OctoPrint ?")) this._cmd({ command: "disconnect" }, "Déconnexion demandée");
    });
    r.querySelectorAll("[data-step]").forEach((b) => b.addEventListener("click", () => this._setStep(Number(b.dataset.step))));
    r.querySelectorAll("[data-jog]").forEach((b) =>
      b.addEventListener("click", () => {
        const axis = b.dataset.jog;
        this._cmd({ command: "jog", [axis]: this._jogStep * Number(b.dataset.dir) });
      })
    );
    r.querySelectorAll("[data-home]").forEach((b) =>
      b.addEventListener("click", () => this._cmd({ command: "home", axes: b.dataset.home.split(",") }, "Retour à l'origine"))
    );
    this.$("c-motors").addEventListener("click", () => this._cmd({ command: "motors_off" }, "Moteurs désactivés"));
    const amount = () => Math.abs(Number(this.$("c-amount").value) || 5);
    this.$("c-extrude").addEventListener("click", () => this._cmd({ command: "extrude", amount: amount() }, `Extrusion ${amount()} mm`));
    this.$("c-retract").addEventListener("click", () => this._cmd({ command: "extrude", amount: -amount() }, `Rétraction ${amount()} mm`));
    this.$("c-tool-set").addEventListener("click", () => {
      const v = Number(this.$("c-tool-t").value);
      if (!isNaN(v) && this.$("c-tool-t").value !== "") this._cmd({ command: "tool_target", target: v }, `Buse → ${v}°`);
    });
    this.$("c-bed-set").addEventListener("click", () => {
      const v = Number(this.$("c-bed-t").value);
      if (!isNaN(v) && this.$("c-bed-t").value !== "") this._cmd({ command: "bed_target", target: v }, `Plateau → ${v}°`);
    });
    this.$("c-tool-off").addEventListener("click", () => this._cmd({ command: "tool_target", target: 0 }, "Buse arrêtée"));
    this.$("c-bed-off").addEventListener("click", () => this._cmd({ command: "bed_target", target: 0 }, "Plateau arrêté"));
    this.$("c-cool").addEventListener("click", async () => {
      if (!(await this._confirm("Couper la chauffe de la buse et du plateau ?"))) return;
      await this._cmd({ command: "tool_target", target: 0 });
      this._cmd({ command: "bed_target", target: 0 }, "Chauffe coupée");
    });
    r.querySelectorAll("[data-preset]").forEach((b) =>
      b.addEventListener("click", async () => {
        const p = this._config.presets[Number(b.dataset.preset)];
        await this._cmd({ command: "tool_target", target: p.tool });
        this._cmd({ command: "bed_target", target: p.bed }, `Préchauffe ${p.name}`);
      })
    );
    const bindSlider = (id, cmd, key, resetId, resetVal) => {
      const el = this.$(id);
      const out = this.$(`${id}-v`);
      el.addEventListener("input", () => (out.textContent = `${el.value} %`));
      el.addEventListener("change", () => this._cmd({ command: cmd, [key]: Number(el.value) }, `${out.textContent}`));
      this.$(resetId).addEventListener("click", () => {
        el.value = resetVal;
        out.textContent = `${resetVal} %`;
        this._cmd({ command: cmd, [key]: resetVal }, `${resetVal} %`);
      });
    };
    bindSlider("c-fan", "fan", "speed", "c-fan-off", 0);
    bindSlider("c-feed", "feedrate", "factor", "c-feed-r", 100);
    bindSlider("c-flow", "flowrate", "factor", "c-flow-r", 100);
    const sendG = async () => {
      const box = this.$("c-gcode");
      const cmds = box.value.split(/[;\n]/).map((c) => c.trim()).filter(Boolean);
      if (!cmds.length) return;
      if (await this._cmd({ command: "gcode", commands: cmds })) {
        this._history.unshift(...cmds.map((c) => `${fmtClock(Date.now())}  › ${c}`));
        this._history = this._history.slice(0, 30);
        this.$("c-term").textContent = this._history.join("\n");
        box.value = "";
      }
    };
    this.$("c-send").addEventListener("click", sendG);
    this.$("c-gcode").addEventListener("keydown", (e) => {
      if (e.key === "Enter") sendG();
    });
  }

  _setTab(tab) {
    this._tab = tab;
    this.shadowRoot.querySelectorAll(".tab").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
    this.shadowRoot.querySelectorAll(".pane").forEach((p) => p.classList.toggle("on", p.id === `pane-${tab}`));
    if (tab === "files" && !this._files) this._loadFiles();
    if (tab === "files") this._refreshUploadLink();
    if (tab === "print") requestAnimationFrame(() => this._draw());
    this._updateCam();
  }

  async _buildExtras() {
    const tabs = (this._config.extra_tabs || []).filter((t) => t && Array.isArray(t.cards));
    const printCards = Array.isArray(this._config.print_cards) ? this._config.print_cards : [];
    if (!tabs.length && !printCards.length) return;
    const bar = this.shadowRoot.querySelector(".tabs");
    tabs.forEach((t, i) => {
      const b = document.createElement("button");
      b.className = "tab";
      b.dataset.tab = `x${i}`;
      b.innerHTML = `<ha-icon icon="${esc(t.icon || "mdi:view-grid")}"></ha-icon>${esc(t.name || "Plus")}`;
      b.addEventListener("click", () => this._setTab(b.dataset.tab));
      bar.appendChild(b);
      const pane = document.createElement("div");
      pane.className = "pane";
      pane.id = `pane-x${i}`;
      pane.innerHTML = `<div class="xgrid" id="x-tab${i}" style="margin-top:0"></div>`;
      this.$("xpanes").appendChild(pane);
    });
    this._setTab(this._tab);
    let helpers;
    try {
      helpers = await window.loadCardHelpers();
    } catch (_e) {
      return;
    }
    this._extraEls = [];
    const fill = (container, cards) => {
      for (const cfg of cards) {
        const cols = cfg && cfg.grid_options && cfg.grid_options.columns;
        const span = cols === "full" || !cols ? 12 : Math.max(1, Math.min(12, Number(cols) || 12));
        const wrap = document.createElement("div");
        wrap.style.gridColumn = `span ${span}`;
        let el;
        try {
          el = helpers.createCardElement(cfg);
        } catch (e) {
          el = document.createElement("div");
          el.textContent = `Carte invalide : ${e.message}`;
        }
        if (this._hass) el.hass = this._hass;
        this._extraEls.push(el);
        wrap.appendChild(el);
        container.appendChild(wrap);
      }
    };
    fill(this.$("x-print"), printCards);
    tabs.forEach((t, i) => fill(this.$(`x-tab${i}`), t.cards));
  }

  async _refreshUploadLink(force = false) {
    const a = this.$("u-ext");
    if (!a || !this._hass) return;
    if (!force && this._linkAt && Date.now() - this._linkAt < 10 * 60 * 1000) return;
    try {
      const d = await this._api("POST", "/upload_link", {});
      a.href = d.url;
      this._linkAt = Date.now();
      a.removeAttribute("aria-disabled");
      a.style.opacity = "";
    } catch (e) {
      a.removeAttribute("href");
      a.style.opacity = "0.35";
      a.title = e.message;
    }
  }

  _setStep(step) {
    this._jogStep = step;
    this.shadowRoot.querySelectorAll("[data-step]").forEach((b) => b.classList.toggle("sel", Number(b.dataset.step) === step));
  }

  // ------------------------------------------------------------------ affichage état
  _updateStatus() {
    const s = this._status;
    const [label, color] = this._stateInfo();
    const badge = this.$("badge");
    badge.textContent = label;
    badge.style.color = color;
    badge.style.background = `${color}22`;

    const err = this.$("err");
    if (s && s.error) {
      err.hidden = false;
      err.textContent = s.error;
    } else if (s && s.state && s.state.flags && s.state.flags.error) {
      err.hidden = false;
      err.textContent = `Erreur imprimante : ${s.state.text || ""}`;
    } else err.hidden = true;

    const f = this._flags();
    const active = this._isActive();
    const file = this._jobFile();
    const prog = (s && s.progress) || {};
    const pct = Math.max(0, Math.min(100, Number(prog.completion) || 0));
    this.$("jobfile").textContent = file ? file.name : "Aucun fichier sélectionné";
    this.$("barfill").style.width = `${active || pct >= 100 ? pct : 0}%`;
    this.$("bartext").textContent = `${(active || pct >= 100 ? pct : 0).toFixed(1)} %`;

    // couche
    let layerTxt = "—";
    let zTxt = "—";
    const lp = s && s.layer_plugin;
    const idx = file ? this._indexes.get(`${file.path}|${file.date}`) : null;
    if (active && lp && lp.total) {
      layerTxt = `${(lp.current ?? 0) + 1} / ${lp.total + 1}`;
      if (lp.height != null) zTxt = `${lp.height.toFixed(2)} mm`;
    } else if (active && idx && idx.total) {
      const n = this._layerAt(idx, prog.filepos);
      layerTxt = `${n + 1} / ${idx.total}`;
      zTxt = `${idx.z[n].toFixed(2)} mm`;
    } else if (idx && idx.total) {
      layerTxt = `${idx.total} couches`;
      zTxt = `${idx.z[idx.total - 1].toFixed(2)} mm`;
    }
    this.$("s-layer").textContent = layerTxt;
    this.$("s-z").textContent = zTxt;
    this.$("s-elapsed").textContent = active ? fmtDur(prog.printTime) : "—";
    this.$("s-left").textContent = active ? fmtDur(prog.printTimeLeft) : file && s.job.estimated ? `≈ ${fmtDur(s.job.estimated)}` : "—";
    this.$("s-eta").textContent = active && prog.printTimeLeft != null ? fmtClock(Date.now() + prog.printTimeLeft * 1000) : "—";
    const t = (s && s.temps) || {};
    this.$("s-tool").textContent = t.tool0 ? `${fmtTemp(t.tool0)} → ${fmtTarget(t.tool0)}` : "—";
    this.$("s-bed").textContent = t.bed ? `${fmtTemp(t.bed)} → ${fmtTarget(t.bed)}` : "—";
    this.$("s-fil").textContent = s && s.job ? fmtLen(s.job.filament_mm) : "—";

    // boutons
    const ready = !!(f.ready || f.operational) && !active;
    this.$("b-start").disabled = !(ready && file);
    this.$("b-pause").disabled = !(f.printing && !f.paused && !f.pausing);
    this.$("b-resume").disabled = !f.paused;
    this.$("b-cancel").disabled = !active || !!f.cancelling;

    // onglet contrôle
    const operational = !!f.operational;
    this.$("c-conn").textContent = (s && s.connection) || "—";
    this.$("c-connect").disabled = operational;
    this.$("c-disconnect").disabled = !operational || active;
    this.$("c-busy").hidden = !(active && !f.paused);
    this.shadowRoot.querySelectorAll(".mv").forEach((b) => (b.disabled = !operational || (active && !f.paused)));
    this.$("c-tool").textContent = t.tool0 ? `${fmtTemp(t.tool0)} / ${fmtTarget(t.tool0)}` : "—";
    this.$("c-bed").textContent = t.bed ? `${fmtTemp(t.bed)} / ${fmtTarget(t.bed)}` : "—";
    ["c-tool-set", "c-bed-set", "c-tool-off", "c-bed-off", "c-cool", "c-send"].forEach((id) => (this.$(id).disabled = !operational));
    this.shadowRoot.querySelectorAll("[data-preset]").forEach((b) => (b.disabled = !operational));

    if (this._tab === "files" && this._files) this._markCurrentFile();
    if (this._tab === "print") this._draw();
  }

  // ------------------------------------------------------------------ vue des couches
  _layerAt(idx, filepos) {
    if (!idx || !idx.total || filepos == null) return 0;
    let lo = 0;
    let hi = idx.total - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (idx.starts[mid] <= filepos) lo = mid;
      else hi = mid - 1;
    }
    return lo;
  }

  async _followJob(force = false) {
    if (!this._preview.follow) return;
    const file = this._jobFile();
    if (!file || (file.origin && file.origin !== "local")) {
      if (force) this._toast("Aucun fichier local en cours", true);
      return;
    }
    if (this._preview.path !== file.path || this._preview.date !== file.date) {
      this._preview = { path: file.path, date: file.date, name: file.name, layer: 0, follow: true };
      this._layers.clear();
      await this._ensureIndex();
    }
    const idx = this._currentIndex();
    if (!idx || !idx.total) return;
    const n = this._isActive() ? this._layerAt(idx, (this._status.progress || {}).filepos) : 0;
    if (n !== this._preview.layer || !this._layers.has(this._layerKey(n))) this._setLayer(n);
    else this._draw();
  }

  _currentIndex() {
    return this._preview.path ? this._indexes.get(`${this._preview.path}|${this._preview.date}`) : null;
  }

  _layerKey(n) {
    return `${this._preview.path}|${this._preview.date}|${n}`;
  }

  async _ensureIndex() {
    const p = this._preview;
    if (!p.path) return null;
    const key = `${p.path}|${p.date}`;
    if (this._indexes.has(key)) return this._indexes.get(key);
    if (this._loadingIndex === key) return null;
    this._loadingIndex = key;
    this._viewMsg = "Analyse du fichier… (une seule fois par fichier, quelques secondes)";
    this._draw();
    try {
      const q = `?path=${encodeURIComponent(p.path)}${p.date ? `&date=${encodeURIComponent(p.date)}` : ""}`;
      const idx = await this._api("GET", `/layers${q}`);
      this._indexes.set(key, idx);
      if (this._indexes.size > 6) this._indexes.delete(this._indexes.keys().next().value);
      this._viewMsg = idx.total ? "" : "Aperçu indisponible : aucune couche détectée (fichier binaire ?)";
      return idx;
    } catch (e) {
      this._viewMsg = `Aperçu indisponible : ${e.message}`;
      return null;
    } finally {
      if (this._loadingIndex === key) this._loadingIndex = null;
      this._updateSlider();
      this._draw();
    }
  }

  _updateSlider() {
    const idx = this._currentIndex();
    const slider = this.$("v-slider");
    slider.max = idx && idx.total ? idx.total - 1 : 0;
    slider.value = this._preview.layer;
    slider.disabled = !(idx && idx.total);
  }

  _setLayer(n, debounce = false) {
    const idx = this._currentIndex();
    if (!idx || !idx.total) return;
    n = Math.max(0, Math.min(idx.total - 1, n));
    this._preview.layer = n;
    this._updateSlider();
    this._draw();
    clearTimeout(this._layerTimer);
    const load = () => this._loadLayer(n);
    if (debounce) this._layerTimer = setTimeout(load, 120);
    else load();
  }

  async _loadLayer(n) {
    const key = this._layerKey(n);
    if (this._layers.has(key)) {
      this._draw();
      return;
    }
    const p = this._preview;
    try {
      const q = `?path=${encodeURIComponent(p.path)}${p.date ? `&date=${encodeURIComponent(p.date)}` : ""}&layer=${n}`;
      const data = await this._api("GET", `/layers${q}`);
      this._layers.set(key, data);
      if (this._layers.size > 40) this._layers.delete(this._layers.keys().next().value);
    } catch (e) {
      this._viewMsg = `Couche ${n + 1} : ${e.message}`;
    }
    if (this._preview.layer === n) this._draw();
  }

  previewFile(file) {
    this._preview = { path: file.path, date: file.date, name: file.name, layer: 0, follow: false };
    this._setTab("print");
    this._ensureIndex().then((idx) => {
      if (idx && idx.total) this._setLayer(0);
    });
  }

  _draw() {
    if (!this.shadowRoot || this._tab !== "print") return;
    const wrap = this.$("canvaswrap");
    const cv = this.$("cv");
    const width = wrap.clientWidth;
    if (!width) return;
    const s = this._status || {};
    const prof = s.profile || { width: 220, depth: 220, origin: "lowerleft", form: "rectangular" };
    const idx = this._currentIndex();
    const p = this._preview;

    // zone affichée (mm)
    let x0 = prof.origin === "center" ? -prof.width / 2 : 0;
    let y0 = prof.origin === "center" ? -prof.depth / 2 : 0;
    let w = prof.width;
    let h = prof.depth;
    if (this._viewMode === "part" && idx && idx.bounds) {
      const [bx0, by0, bx1, by1] = idx.bounds;
      const m = Math.max(4, Math.max(bx1 - bx0, by1 - by0) * 0.06);
      x0 = bx0 - m;
      y0 = by0 - m;
      w = Math.max(10, bx1 - bx0 + 2 * m);
      h = Math.max(10, by1 - by0 + 2 * m);
    }
    const cssH = Math.round(Math.min(560, Math.max(220, width * (h / w))));
    const dpr = window.devicePixelRatio || 1;
    if (cv.width !== Math.round(width * dpr) || cv.height !== Math.round(cssH * dpr)) {
      cv.width = Math.round(width * dpr);
      cv.height = Math.round(cssH * dpr);
      cv.style.height = `${cssH}px`;
    }
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, cssH);
    const pad = 8;
    const sc = Math.min((width - 2 * pad) / w, (cssH - 2 * pad) / h);
    const ox = (width - w * sc) / 2;
    const oy = (cssH - h * sc) / 2;
    const X = (x) => ox + (x - x0) * sc;
    const Y = (y) => oy + (h - (y - y0)) * sc;

    // plateau + grille
    const bx = prof.origin === "center" ? -prof.width / 2 : 0;
    const by = prof.origin === "center" ? -prof.depth / 2 : 0;
    ctx.fillStyle = "rgba(255,255,255,0.03)";
    ctx.strokeStyle = "rgba(255,255,255,0.18)";
    ctx.lineWidth = 1;
    if (prof.form === "circular") {
      ctx.beginPath();
      ctx.arc(X(0), Y(0), (prof.width / 2) * sc, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    } else {
      ctx.fillRect(X(bx), Y(by + prof.depth), prof.width * sc, prof.depth * sc);
      ctx.strokeRect(X(bx), Y(by + prof.depth), prof.width * sc, prof.depth * sc);
    }
    const grid = sc * 10 > 14 ? 10 : sc * 50 > 14 ? 50 : 100;
    ctx.strokeStyle = "rgba(255,255,255,0.05)";
    ctx.beginPath();
    for (let gx = Math.ceil(bx / grid) * grid; gx <= bx + prof.width; gx += grid) {
      ctx.moveTo(X(gx), Y(by));
      ctx.lineTo(X(gx), Y(by + prof.depth));
    }
    for (let gy = Math.ceil(by / grid) * grid; gy <= by + prof.depth; gy += grid) {
      ctx.moveTo(X(bx), Y(gy));
      ctx.lineTo(X(bx + prof.width), Y(gy));
    }
    ctx.stroke();

    // libellés
    const file = this._jobFile();
    const printingThis = !!(file && p.path === file.path && String(p.date) === String(file.date) && this._isActive());
    this.$("v-file").textContent = p.path
      ? `${printingThis ? "En cours" : "Aperçu"} : ${p.name || p.path}${idx && idx.method === "z" ? " · couches déduites des hauteurs Z" : ""}`
      : "Sélectionnez ou lancez un fichier pour voir ses couches.";
    this.$("v-follow").classList.toggle("sel", !!p.follow);
    let msg = this._viewMsg;
    if (!p.path) msg = "Aucun fichier";

    const data = idx && idx.total ? this._layers.get(this._layerKey(p.layer)) : null;
    if (idx && idx.total) {
      this.$("v-label").textContent = `Couche ${p.layer + 1} / ${idx.total} · Z ${idx.z[p.layer].toFixed(2)} mm`;
    } else this.$("v-label").textContent = "Vue des couches";

    let curLayer = -1;
    let filepos = null;
    if (printingThis && idx) {
      filepos = (s.progress || {}).filepos;
      curLayer = this._layerAt(idx, filepos);
    }
    if (data && data.layer === p.layer) {
      if (msg && msg.startsWith("Couche")) msg = "";
      const DONE = "#4fd1ff";
      const TODO = "rgba(255,255,255,0.22)";
      const PREVIEW = "#ffb84d";
      ctx.lineWidth = Math.max(0.6, Math.min(2.2, sc * 0.42));
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
      let nozzle = null;
      const drawSet = (color, filter) => {
        ctx.strokeStyle = color;
        ctx.beginPath();
        for (const poly of data.polylines) {
          if (!filter(poly)) continue;
          const pts = poly.p;
          ctx.moveTo(X(pts[0]), Y(pts[1]));
          for (let k = 2; k < pts.length; k += 2) ctx.lineTo(X(pts[k]), Y(pts[k + 1]));
        }
        ctx.stroke();
      };
      if (!printingThis) drawSet(PREVIEW, () => true);
      else if (p.layer < curLayer) drawSet(DONE, () => true);
      else if (p.layer > curLayer) drawSet(TODO, () => true);
      else {
        drawSet(TODO, (poly) => poly.o >= filepos);
        drawSet(DONE, (poly) => poly.o < filepos);
        for (const poly of data.polylines) if (poly.o < filepos) nozzle = poly.p;
      }
      if (nozzle) {
        const nx = X(nozzle[nozzle.length - 2]);
        const ny = Y(nozzle[nozzle.length - 1]);
        ctx.fillStyle = "#ff5a5a";
        ctx.shadowColor = "#ff5a5a";
        ctx.shadowBlur = 10;
        ctx.beginPath();
        ctx.arc(nx, ny, 4, 0, Math.PI * 2);
        ctx.fill();
        ctx.shadowBlur = 0;
      }
      this.$("v-legend").innerHTML = printingThis
        ? `<span><i style="background:${DONE}"></i>Imprimé</span><span><i style="background:${TODO}"></i>À imprimer</span><span><i style="background:#ff5a5a"></i>Position approx. de la buse</span>`
        : `<span><i style="background:${PREVIEW}"></i>Trajets d'extrusion de la couche</span>`;
    } else if (idx && idx.total && !msg) {
      msg = "Chargement de la couche…";
    }
    this.$("v-msg").textContent = msg || "";
    this.$("v-prev").disabled = !(idx && idx.total && p.layer > 0);
    this.$("v-next").disabled = !(idx && idx.total && p.layer < idx.total - 1);
  }

  // ------------------------------------------------------------------ fichiers
  async _loadFiles(manual = false) {
    try {
      const data = await this._api("GET", "/files");
      this._files = data.files || [];
      this._free = data.free;
      if (manual) this._toast("Liste actualisée");
    } catch (e) {
      this._files = this._files || [];
      this._filesError = e.message;
      if (manual) this._toast(e.message, true);
    }
    this._renderFiles();
  }

  _renderFiles() {
    const list = this.$("f-list");
    if (!this._files) return;
    let files = this._files.slice();
    if (this._search) files = files.filter((f) => (f.path || "").toLowerCase().includes(this._search));
    if (this._sort === "name") files.sort((a, b) => (a.name || "").localeCompare(b.name || "", "fr"));
    else if (this._sort === "size") files.sort((a, b) => (b.size || 0) - (a.size || 0));
    else files.sort((a, b) => (b.date || 0) - (a.date || 0));
    this.$("f-info").textContent = `${this._files.length} fichier(s)${this._free != null ? ` · espace libre ${fmtSize(this._free)}` : ""}${
      this._filesError ? ` · ${this._filesError}` : ""
    }`;
    if (!files.length) {
      list.innerHTML = `<div class="muted small">${this._files.length ? "Aucun résultat" : "Aucun fichier sur OctoPrint"}</div>`;
      return;
    }
    list.innerHTML = files
      .map((f, i) => {
        const last =
          f.last_success === true
            ? `<span style="color:#21c17c">✔ dernière OK</span>`
            : f.last_success === false
            ? `<span style="color:#ff8080">✖ dernière échouée</span>`
            : "";
        return `<div class="fitem" data-path="${esc(f.path)}">
  <div class="thumb" data-thumb="${esc(f.thumbnail || "")}"><ha-icon icon="mdi:file-cad-box"></ha-icon></div>
  <div class="finfo">
    <div class="file" title="${esc(f.path)}">${esc(f.name)}</div>
    <div class="fmeta">
      ${f.folder ? `<span>📁 ${esc(f.folder)}</span>` : ""}
      <span>${fmtSize(f.size)}</span>
      <span>${fmtDate(f.date)}</span>
      ${f.estimated ? `<span>⏱ ${fmtDur(f.estimated)}</span>` : ""}
      ${f.filament_mm ? `<span>🧵 ${fmtLen(f.filament_mm)}</span>` : ""}
      ${f.success || f.failure ? `<span>${f.success} ok / ${f.failure} échec</span>` : ""}
      ${last}
    </div>
    <div class="fbtns">
      <button class="btn sm ok" data-act="print" data-i="${i}"><ha-icon icon="mdi:printer-3d"></ha-icon>Imprimer</button>
      <button class="btn sm" data-act="preview" data-i="${i}"><ha-icon icon="mdi:layers-outline"></ha-icon>Aperçu</button>
      <button class="btn sm" data-act="select" data-i="${i}"><ha-icon icon="mdi:check"></ha-icon>Sélectionner</button>
      <button class="btn sm dang" data-act="delete" data-i="${i}"><ha-icon icon="mdi:delete"></ha-icon></button>
    </div>
  </div>
</div>`;
      })
      .join("");
    this._shown = files;
    this._markCurrentFile();
    list.querySelectorAll("[data-thumb]").forEach((el) => this._loadThumb(el));
  }

  _markCurrentFile() {
    const cur = this._jobFile();
    const active = this._isActive();
    const ready = !!(this._flags().ready || this._flags().operational);
    this.shadowRoot.querySelectorAll(".fitem").forEach((el) => {
      el.classList.toggle("cur", !!cur && el.dataset.path === cur.path);
      el.querySelectorAll("[data-act=print],[data-act=select]").forEach((b) => (b.disabled = active || !ready));
      el.querySelectorAll("[data-act=delete]").forEach((b) => (b.disabled = active && !!cur && el.dataset.path === cur.path));
    });
  }

  async _loadThumb(el) {
    const url = el.dataset.thumb;
    if (!url) return;
    const cached = this._thumbs.get(url);
    const show = (src) => (el.innerHTML = `<img src="${src}" alt="">`);
    if (cached && cached !== "loading" && cached !== "error") return show(cached);
    if (cached) return;
    this._thumbs.set(url, "loading");
    try {
      const resp = await this._hass.fetchWithAuth(`${OCC_API}/thumbnail?url=${encodeURIComponent(url)}`);
      if (!resp.ok) throw new Error();
      const blobUrl = URL.createObjectURL(await resp.blob());
      this._thumbs.set(url, blobUrl);
      this.shadowRoot.querySelectorAll(`[data-thumb="${CSS.escape(url)}"]`).forEach((t) => show(blobUrl));
    } catch (_e) {
      this._thumbs.set(url, "error");
    }
  }

  async _onFileClick(e) {
    const btn = e.target.closest("[data-act]");
    if (!btn || btn.disabled) return;
    const f = this._shown && this._shown[Number(btn.dataset.i)];
    if (!f) return;
    const act = btn.dataset.act;
    if (act === "preview") return this.previewFile(f);
    if (act === "print") {
      if (await this._confirm(`Lancer l'impression de « ${f.name} » ?`, "Imprimer", "ok")) {
        if (await this._cmd({ command: "print", path: f.path }, "Impression lancée")) {
          this._preview.follow = true;
          this._preview.path = null;
          this._setTab("print");
        }
      }
    } else if (act === "select") {
      this._cmd({ command: "select", path: f.path }, "Fichier sélectionné");
    } else if (act === "delete") {
      if (await this._confirm(`Supprimer définitivement « ${f.name} » d'OctoPrint ?`, "Supprimer", "dang")) {
        if (await this._cmd({ command: "delete", path: f.path }, "Fichier supprimé")) this._loadFiles();
      }
    }
  }

  async _upload(file) {
    if (this._uploading) return this._toast("Un envoi est déjà en cours", true);
    if (!/\.(gcode|gco|g|gc|bgcode)$/i.test(file.name)) return this._toast("Choisissez un fichier G-code (.gcode)", true);
    const select = this.$("u-select").checked;
    const start = this.$("u-print").checked;
    if (start && this._isActive()) return this._toast("Une impression est déjà en cours : décochez « Lancer l'impression »", true);
    if (start && !(await this._confirm(`Envoyer « ${file.name} » et lancer l'impression dès la fin de l'envoi ?`, "Envoyer et imprimer", "ok"))) return;

    const fd = new FormData();
    fd.append("select", select || start ? "true" : "false");
    fd.append("print", start ? "true" : "false");
    fd.append("file", file, file.name);

    this._uploading = true;
    const prog = this.$("u-prog");
    const fill = this.$("u-fill");
    const txt = this.$("u-text");
    prog.hidden = false;
    fill.style.width = "0%";
    txt.textContent = `Envoi de ${file.name}… 0 %`;
    try {
      const auth = this._hass.auth;
      if (auth.expired) await auth.refreshAccessToken();
      const token = auth.data.access_token;
      await new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("POST", `${OCC_API}/upload`);
        xhr.setRequestHeader("Authorization", `Bearer ${token}`);
        xhr.upload.onprogress = (ev) => {
          if (!ev.lengthComputable) return;
          const pct = (ev.loaded / ev.total) * 100;
          fill.style.width = `${pct}%`;
          txt.textContent = pct >= 99.9 ? "Transfert vers OctoPrint…" : `Envoi de ${file.name}… ${pct.toFixed(0)} %`;
        };
        xhr.onload = () => {
          let data = {};
          try {
            data = JSON.parse(xhr.responseText);
          } catch (_e) {
            data = {};
          }
          if (xhr.status >= 200 && xhr.status < 300) resolve(data);
          else reject(new Error(data.error || (xhr.status === 413 ? "Fichier trop volumineux pour le serveur" : `Erreur HTTP ${xhr.status}`)));
        };
        xhr.onerror = () => reject(new Error("Erreur réseau pendant l'envoi"));
        xhr.ontimeout = () => reject(new Error("Envoi trop long (délai dépassé)"));
        xhr.send(fd);
      });
      this._toast(start ? `« ${file.name} » envoyé, impression lancée` : `« ${file.name} » envoyé`);
      this._loadFiles();
      if (start) {
        this._preview.follow = true;
        this._preview.path = null;
        setTimeout(() => this._poll(), 800);
      }
    } catch (e) {
      this._toast(e.message, true);
    } finally {
      this._uploading = false;
      setTimeout(() => (prog.hidden = true), 1200);
    }
  }

  // ------------------------------------------------------------------ dialogues
  _confirm(text, okLabel = "Confirmer", kind = "pri") {
    return new Promise((resolve) => {
      const m = document.createElement("div");
      m.className = "modal";
      m.innerHTML = `<div><p>${esc(text)}</p><div class="row"><button class="btn" data-r="0">Retour</button><button class="btn ${kind}" data-r="1">${esc(okLabel)}</button></div></div>`;
      const done = (v) => {
        m.remove();
        resolve(v);
      };
      m.addEventListener("click", (e) => {
        const b = e.target.closest("[data-r]");
        if (b) done(b.dataset.r === "1");
        else if (e.target === m) done(false);
      });
      this.shadowRoot.appendChild(m);
      m.querySelector('[data-r="1"]').focus();
    });
  }

  _toast(text, isErr = false) {
    const t = this.$("toast");
    t.textContent = text;
    t.className = `toast${isErr ? " err" : ""}`;
    t.hidden = false;
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => (t.hidden = true), isErr ? 6000 : 2600);
  }
}

if (!customElements.get("octoprint-control-card")) {
  customElements.define("octoprint-control-card", OctoPrintControlCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "octoprint-control-card",
    name: "OctoPrint Control",
    description: "Pilotage complet d'OctoPrint : fichiers, envoi, impression, couches, déplacements.",
    preview: false,
  });
  console.info(`%c OCTOPRINT-CONTROL-CARD %c ${OCC_VERSION} `, "background:#4fd1ff;color:#000;font-weight:700", "background:#333;color:#fff");
}
