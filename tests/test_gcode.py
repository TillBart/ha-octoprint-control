from custom_components.octoprint_control.gcode import build_index, render_layer

from .samples import CURA, NOMARKER, PRUSA


def _write(tmp_path, text, name="f.gcode"):
    p = tmp_path / name
    p.write_bytes(text.encode())
    return str(p)


async def test_prusa_markers(tmp_path):
    path = _write(tmp_path, PRUSA)
    idx = build_index(path)
    assert idx["method"] == "markers"
    assert idx["z"] == [0.2, 0.4, 0.6]  # le dernier repère sans extrusion est ignoré
    lay = render_layer(path, idx, 0)
    # carré + segment après le z-hop = 2 tracés ; la purge du début n'est pas dans la couche
    assert len(lay["polylines"]) == 2
    square = lay["polylines"][0]["p"]
    assert square[:2] == [10, 10] and square[-2:] == [10, 10]
    arc = lay["polylines"][1]["p"]
    assert arc[-2:] == [70, 50] and len(arc) > 6  # arc G2 interpolé
    # le cercle G2 de (60,50) centre (65,50) sens horaire passe par y>50
    assert max(arc[1::2]) > 54
    # positions croissantes dans le fichier
    assert lay["polylines"][0]["o"] < lay["polylines"][1]["o"]
    assert idx["starts"][0] < lay["polylines"][0]["o"] < idx["starts"][1]
    assert idx["bounds"][2] == 70


async def test_cura_markers_absolute_e(tmp_path):
    path = _write(tmp_path, CURA)
    idx = build_index(path)
    assert idx["method"] == "markers"
    assert idx["z"] == [0.2, 0.4]
    lay1 = render_layer(path, idx, 1)
    assert lay1["polylines"] == [{"o": lay1["polylines"][0]["o"], "p": [5, 5, 15, 5, 15, 15]}]


async def test_no_markers_uses_z(tmp_path):
    path = _write(tmp_path, NOMARKER)
    idx = build_index(path)
    assert idx["method"] == "z"
    assert idx["z"] == [0.2, 0.4, 0.6]
    lay1 = render_layer(path, idx, 1)
    # couche 0.4 : un trait absolu puis un trait relatif (G91)
    pts = lay1["polylines"][0]["p"]
    assert pts == [10, 10, 1, 10, 1, 1]
    lay0 = render_layer(path, idx, 0)
    assert lay0["polylines"][0]["p"] == [1, 1, 10, 1, 10, 10]


async def test_binary_or_empty(tmp_path):
    path = _write(tmp_path, "", "vide.gcode")
    idx = build_index(path)
    assert idx["starts"] == [] and idx["bounds"] is None


async def test_big_file_performance(tmp_path):
    import time

    lines = ["M83", "G92 E0"]
    for layer in range(300):
        lines.append(";LAYER_CHANGE")
        lines.append(f"G1 Z{0.2 * (layer + 1):.2f}")
        for k in range(2000):
            lines.append(f"G1 X{(k % 200) * 1.0:.3f} Y{(k // 200) * 10 + 0.5:.3f} E0.05")
    path = _write(tmp_path, "\n".join(lines) + "\n", "gros.gcode")
    t = time.monotonic()
    idx = build_index(path)
    took = time.monotonic() - t
    assert len(idx["starts"]) == 300
    lay = render_layer(path, idx, 150)
    npts = sum(len(p["p"]) for p in lay["polylines"]) // 2
    assert npts <= 40000
    print(f"index 600k lignes : {took:.1f}s, {npts} points couche 150")
