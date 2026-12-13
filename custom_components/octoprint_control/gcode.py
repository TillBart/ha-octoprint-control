"""Analyse G-code : découpage en couches et rendu 2D d'une couche.

Fonctions synchrones (fichiers sur disque) : à appeler via l'exécuteur de HA.

Le découpage utilise les repères des trancheurs (PrusaSlicer/Orca « ;LAYER_CHANGE »,
Cura « ;LAYER:n », Bambu « ; CHANGE_LAYER », Simplify3D « ; layer n, ») et, à défaut,
les changements de hauteur Z accompagnés d'extrusion.

Chaque couche garde sa position en octets dans le fichier : comparée à la position
de lecture d'OctoPrint (progress.filepos), elle donne la couche et la partie déjà
imprimée, même sans plugin.
"""

from __future__ import annotations

import math
import re
from typing import Any

_WORD = re.compile(rb"([GMXYZEIJ])\s*([-+]?(?:\d+\.?\d*|\.\d+))", re.IGNORECASE)
_MARKER = re.compile(
    rb";\s*(?:LAYER_CHANGE|CHANGE_LAYER|LAYER:\s*-?\d+|layer\s+\d+\s*,)",
    re.IGNORECASE,
)

_MIN_LAYER_STEP = 0.049  # mm : en dessous, ce n'est pas une nouvelle couche (mode Z)
_DECIMATE = 0.1  # mm : points plus proches fusionnés pour alléger l'affichage
MAX_POINTS = 40000


class _State:
    """Position et modes de la machine (absolu/relatif)."""

    __slots__ = ("x", "y", "z", "e", "abs", "abs_e")

    def __init__(self, snap: tuple | list | None = None) -> None:
        if snap is None:
            self.x = self.y = self.z = self.e = 0.0
            self.abs = True
            self.abs_e = True
        else:
            self.x, self.y, self.z, self.e, self.abs, self.abs_e = snap

    def snap(self) -> tuple:
        return (self.x, self.y, self.z, self.e, self.abs, self.abs_e)


def _split(line: bytes) -> tuple[bytes, bytes]:
    i = line.find(b";")
    if i >= 0:
        return line[:i].strip(), line[i:]
    return line.strip(), b""


def _words(code: bytes) -> dict[bytes, float]:
    out: dict[bytes, float] = {}
    for key, val in _WORD.findall(code):
        key = key.upper()
        if key not in out:
            try:
                out[key] = float(val)
            except ValueError:
                continue
    return out


def _step(st: _State, w: dict[bytes, float]):
    """Applique une ligne à l'état. Renvoie le mouvement (g, x0, y0, x1, y1, z_change, extrude) ou None."""
    g = w.get(b"G")
    if g is not None:
        g = int(g)
        if g in (0, 1, 2, 3):
            x0, y0, z0 = st.x, st.y, st.z
            if st.abs:
                nx = w.get(b"X", st.x)
                ny = w.get(b"Y", st.y)
                nz = w.get(b"Z", st.z)
            else:
                nx = st.x + w.get(b"X", 0.0)
                ny = st.y + w.get(b"Y", 0.0)
                nz = st.z + w.get(b"Z", 0.0)
            de = 0.0
            if b"E" in w:
                if st.abs_e:
                    de = w[b"E"] - st.e
                    st.e = w[b"E"]
                else:
                    de = w[b"E"]
                    st.e += de
            st.x, st.y, st.z = nx, ny, nz
            return (g, x0, y0, nx, ny, nz != z0, de > 1e-6)
        if g == 90:
            st.abs = True
            st.abs_e = True
        elif g == 91:
            st.abs = False
            st.abs_e = False
        elif g == 92:
            if b"X" in w:
                st.x = w[b"X"]
            if b"Y" in w:
                st.y = w[b"Y"]
            if b"Z" in w:
                st.z = w[b"Z"]
            if b"E" in w:
                st.e = w[b"E"]
        elif g == 28:
            axes = [a for a in (b"X", b"Y", b"Z") if a in w] or [b"X", b"Y", b"Z"]
            for axis in axes:
                setattr(st, axis.decode().lower(), 0.0)
        return None
    m = w.get(b"M")
    if m is not None:
        m = int(m)
        if m == 82:
            st.abs_e = True
        elif m == 83:
            st.abs_e = False
    return None


def build_index(file_path: str) -> dict[str, Any]:
    """Parcourt le fichier une fois et renvoie l'index des couches."""
    st = _State()
    markers: list[list] = []  # [offset, z (None tant que pas d'extrusion), état]
    zlayers: list[list] = []  # [offset, z, état]
    cur_z: float | None = None
    zchange_off = 0
    zchange_snap = st.snap()
    minx = miny = math.inf
    maxx = maxy = -math.inf
    offset = 0

    with open(file_path, "rb") as fh:
        for line in fh:
            lo = offset
            offset += len(line)
            code, comment = _split(line)
            if comment and _MARKER.match(comment):
                markers.append([lo, None, st.snap()])
            if not code:
                continue
            c0 = code[:1]
            if c0 not in (b"G", b"g", b"M", b"m"):
                continue
            w = _words(code)
            snap_before = st.snap() if b"Z" in w else None
            mv = _step(st, w)
            if mv is None:
                continue
            _, x0, y0, x1, y1, zch, ext = mv
            if zch and snap_before is not None:
                zchange_off = lo
                zchange_snap = snap_before
            if ext and (x0 != x1 or y0 != y1):
                if x0 < minx:
                    minx = x0
                if x1 < minx:
                    minx = x1
                if x0 > maxx:
                    maxx = x0
                if x1 > maxx:
                    maxx = x1
                if y0 < miny:
                    miny = y0
                if y1 < miny:
                    miny = y1
                if y0 > maxy:
                    maxy = y0
                if y1 > maxy:
                    maxy = y1
                if markers and markers[-1][1] is None:
                    markers[-1][1] = st.z
                if cur_z is None or st.z > cur_z + _MIN_LAYER_STEP:
                    zlayers.append([zchange_off, st.z, zchange_snap])
                    cur_z = st.z

    marker_layers = [m for m in markers if m[1] is not None]
    layers = marker_layers if len(marker_layers) >= 2 else zlayers
    bounds = None if minx == math.inf else [minx, miny, maxx, maxy]
    return {
        "size": offset,
        "starts": [layer[0] for layer in layers],
        "z": [round(layer[1], 3) for layer in layers],
        "snaps": [layer[2] for layer in layers],
        "bounds": [round(v, 2) for v in bounds] if bounds else None,
        "method": "markers" if layers is marker_layers else "z",
    }


def _arc_points(x0, y0, x1, y1, w, clockwise):
    i = w.get(b"I")
    j = w.get(b"J")
    if i is None and j is None:
        return [(x1, y1)]  # forme R non gérée : segment droit
    cx = x0 + (i or 0.0)
    cy = y0 + (j or 0.0)
    r = math.hypot(x0 - cx, y0 - cy)
    if r < 1e-6:
        return [(x1, y1)]
    a0 = math.atan2(y0 - cy, x0 - cx)
    a1 = math.atan2(y1 - cy, x1 - cx)
    if clockwise:
        if a1 >= a0:
            a1 -= 2 * math.pi
    elif a1 <= a0:
        a1 += 2 * math.pi
    sweep = a1 - a0
    n = max(2, min(64, int(abs(sweep) * r / 0.8)))
    pts = [
        (cx + r * math.cos(a0 + sweep * k / n), cy + r * math.sin(a0 + sweep * k / n))
        for k in range(1, n)
    ]
    pts.append((x1, y1))
    return pts


def render_layer(file_path: str, index: dict[str, Any], n: int) -> dict[str, Any]:
    """Tracés d'extrusion d'une couche : [{o: position octet, p: [x, y, x, y, ...]}]."""
    starts = index["starts"]
    start = starts[n]
    end = starts[n + 1] if n + 1 < len(starts) else index["size"]
    st = _State(index["snaps"][n])
    with open(file_path, "rb") as fh:
        fh.seek(start)
        data = fh.read(max(0, end - start))

    polys: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    last_end: tuple[float, float] | None = None
    lx = ly = 0.0
    npts = 0
    offset = start
    d2min = _DECIMATE * _DECIMATE

    for line in data.splitlines(keepends=True):
        lo = offset
        offset += len(line)
        code, _ = _split(line)
        if not code or code[:1] not in (b"G", b"g", b"M", b"m"):
            continue
        w = _words(code)
        mv = _step(st, w)
        if mv is None:
            continue
        g, x0, y0, x1, y1, _, ext = mv
        if x0 == x1 and y0 == y1:
            continue
        if not ext:
            cur = None
            continue
        if cur is None or last_end != (x0, y0):
            cur = {"o": lo, "p": [round(x0, 2), round(y0, 2)]}
            polys.append(cur)
            lx, ly = x0, y0
            npts += 1
        pts = _arc_points(x0, y0, x1, y1, w, g == 2) if g in (2, 3) else [(x1, y1)]
        for k, (px, py) in enumerate(pts):
            last = k == len(pts) - 1
            if not last and (px - lx) ** 2 + (py - ly) ** 2 < d2min:
                continue
            cur["p"].append(round(px, 2))
            cur["p"].append(round(py, 2))
            lx, ly = px, py
            npts += 1
        last_end = (x1, y1)

    if npts > MAX_POINTS:
        stride = math.ceil(npts / MAX_POINTS)
        for poly in polys:
            pts = poly["p"]
            if len(pts) <= 4:
                continue
            kept = pts[0:2]
            for k in range(2, len(pts) - 2, 2 * stride):
                kept.extend(pts[k : k + 2])
            kept.extend(pts[-2:])
            poly["p"] = kept

    return {
        "layer": n,
        "total": len(starts),
        "z": index["z"][n],
        "start": start,
        "end": end,
        "polylines": polys,
    }
