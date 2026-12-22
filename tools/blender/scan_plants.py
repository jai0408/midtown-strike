"""Plants assembled from the baked Poly Haven scans (bake_scan_cards.py): atlases plus tree, bush and fern builders.

build_foliage.py passes itself in as `h` (its mesh builder, card / tube helpers and constants), so the output format is
the one foliage.js already reads.
"""
import glob
import json
import math
import os

import bpy
import numpy as np

import scan_gltf as sg

CARDS = os.path.join(sg.RAW, "cards")
# leaf atlas, 4 columns x 4 rows of 512 px, row 0 at the bottom: fir limbs are two rows tall
FIR_COL = {"fir0": 0, "fir1": 1, "fir2": 2, "fir3": 3}
SQUARE = {"broad0": 0, "broad1": 1, "broad2": 2, "broad3": 3, "laurel0": 4, "laurel1": 5, "laurel2": 6, "laurel3": 7}
FROND = {"fern": (0.325, 0.455, 0.02, 0.80), "fern_b": (0.09, 0.225, 0.08, 0.93)}   # u0, u1, top, bottom in fern_02's map
GRASS = {"grass_fine": "grass0", "grass_wide": "grass2", "grass_dry": "grass3"}
# skeleton, yaw, girth, height where the green crown starts (the scans grew in a dense stand; yard trees keep low limbs)
FIR_MODELS = {"pine0": ("tree_c", 0.0, 1.3, 0.2), "pine1": ("tree", 0.0, 1.25, 0.26), "spruce0": ("tree_c", 2.2, 1.15, 0.07)}
BROAD_MODELS = {"birch0": (0.4, 0.86), "birch1": (2.7, 1.0), "maple0": (4.4, 1.12)}                          # yaw, girth
UP = np.array([0.0, 1.0, 0.0])


def unit(v):
    return v / max(float(np.linalg.norm(v)), 1e-9)


def read(path, size=None):
    """Image as a bottom-up float array (h, w, 4), values as stored."""
    img = bpy.data.images.load(path)
    img.colorspace_settings.name = "Non-Color"
    img.alpha_mode = "CHANNEL_PACKED"
    if size:
        img.scale(*size)
    px = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(img.size[1], img.size[0], 4)
    bpy.data.images.remove(img)
    return px


def filled(rgb, a):
    """Colour under the cutout replaced by nearby leaf colour (push-pull), so mip levels do not pick up black."""
    levels, w, c = [], a[..., None].copy(), rgb * a[..., None]
    while min(c.shape[:2]) > 1:
        levels.append((c, w))
        s = (c.shape[0] // 2, 2, c.shape[1] // 2, 2, -1)
        c, w = c.reshape(s).mean((1, 3)), w.reshape(s).mean((1, 3))
    out = c / np.maximum(w, 1e-6)
    for c, w in reversed(levels):
        out = out.repeat(2, 0).repeat(2, 1)
        k = np.clip(w, 0, 1)
        out = c + out * (1 - k)
    return np.clip(out, 0, 1)


def card_images(name, w, h_):
    rgba = read(os.path.join(CARDS, name + "_rgba.png"), (w, h_))
    nor = read(os.path.join(CARDS, name + "_nor.png"), (w // 2, h_ // 2))
    a = rgba[..., 3]
    n = nor[..., :3].copy()
    flip = n[..., 2] < 0.5          # leaves seen from behind
    n[flip] = 1 - n[flip]
    na = nor[..., 3:4]
    return filled(rgba[..., :3], a), np.clip((a - 0.5) * 1.35 + 0.5, 0, 1), n * na + np.array([0.5, 0.5, 1.0], np.float32) * (1 - na)


def leaf_atlas(size):
    rgb, alp = np.zeros((size, size, 3), np.float32), np.zeros((size, size), np.float32)
    nor = np.zeros((size // 2, size // 2, 3), np.float32) + np.array([0.5, 0.5, 1.0], np.float32)
    c = size // 4
    slots = [(n, k * c, 2 * c, c, 2 * c) for n, k in FIR_COL.items()] + [(n, k % 4 * c, k // 4 * c, c, c) for n, k in SQUARE.items()]
    for name, x, y, w, hh in slots:
        r, a, n = card_images(name, w, hh)
        rgb[y:y + hh, x:x + w], alp[y:y + hh, x:x + w] = r, a
        nor[y // 2:(y + hh) // 2, x // 2:(x + w) // 2] = n
    return rgb, alp, nor


def patch_plants(rgb, alp, nor, cells):
    """Scanned fern fronds and grass clumps over the painted cells of the plants atlas (4 x 4)."""
    c = rgb.shape[0] // 4
    tex = os.path.join(sg.RAW, "models", "fern_02", "textures", "fern_02_%s_1k.%s")
    diff, alpha, nmap = read(tex % ("diff", "jpg")), read(tex % ("alpha", "png")), read(tex % ("nor_gl", "jpg"))
    jobs = {}
    for name, (u0, u1, t, b) in FROND.items():
        n = diff.shape[0]
        ys = np.linspace((1 - b) * n, (1 - t) * n - 1, c).astype(int)
        xs = np.linspace(u0 * n, u1 * n - 1, c).astype(int)
        a = alpha[ys][:, xs, 0]
        jobs[name] = (filled(diff[ys][:, xs, :3], a), a, nmap[ys][:, xs, :3][::2, ::2])
    for name, src in GRASS.items():
        jobs[name] = card_images(src, c, c)
    for name, (r, a, n) in jobs.items():
        k = cells[name]
        x, y = k % 4 * c, k // 4 * c
        rgb[y:y + c, x:x + c], alp[y:y + c, x:x + c] = r, a
        nor[y // 2:(y + c) // 2, x // 2:(x + c) // 2] = n
    return rgb, alp, nor


def bark_atlas():
    """Left half: pine bark (tiles). Right half: the broadleaf trunk's own unwrap."""
    pine = os.path.join(sg.RAW, "textures", "pine_bark", "pine_bark_%s_2k.jpg")
    own = os.path.join(sg.RAW, "models", "tree_small_02", "textures", "tree_small_02_%s_1k.jpg")
    out = []
    for kind in ("diff", "nor_gl"):
        out.append(np.concatenate([read(pine % kind, (512, 1024))[..., :3], read(own % kind, (512, 1024))[..., :3]], 1))
    return out


def job(name):
    with open(os.path.join(CARDS, name + ".json")) as fh:
        return json.load(fh)


# ---------------------------------------------------------------- builders
def fir(h, name, lod):
    if lod == 1:
        return h.impostor_cards(name)
    data = job("fir")
    key, yaw, girth, low = FIR_MODELS[name]
    tree, cards = data["trees"][key], data["cards"]
    H, R = h.META[name][:2]
    rng = np.random.default_rng(len(name) * 7 + int(yaw * 10))
    spine = np.array(tree["spine"])
    s = H / (spine[-1, 1] + 0.55)
    c, sn = math.cos(yaw), math.sin(yaw)
    turn = np.array([[c * girth, 0, sn * girth], [0, 1, 0], [-sn * girth, 0, c * girth]]) * s
    spine = spine @ turn.T
    spine[:, 1] -= 0.12
    bark, leaf = h.MB(), h.MB()
    axis = lambda y: np.array([np.interp(y, spine[:, 1], spine[:, 0]), y, np.interp(y, spine[:, 1], spine[:, 2])])

    def ao(p):
        q = p - axis(p[1])
        return 0.42 + 0.58 * float(h.smooth(math.hypot(q[0], q[2]), 0.15, R * 0.62 * (1.15 - 0.8 * p[1] / H)))

    def nf(p):
        q = (p - axis(p[1])) * np.array([1.0, 0, 1.0])
        return unit(unit(q + 1e-6) * 0.75 + UP * 0.62)

    sway = lambda p, tip: min(1.0, 0.08 + 0.45 * p[1] / H + 0.42 * tip)
    radius = np.array(tree["radius"]) * s * 1.05
    radius[0] = min(radius[0], radius[1] * 1.3)
    foot = min(np.array(l["line"])[0, 1] for l in tree["limbs"] if l["sprigs"] >= 400) * s / H
    for i in range(len(spine) - 1):
        r = radius[i:i + 2]
        h.tube(bark, spine[i:i + 2], r, 8, h.CONIFER_RECT, [0.0, 1.0], ao, lambda p, t: 0.4 * p[1] / H)
    names = list(cards)
    for limb in tree["limbs"]:
        if limb["sprigs"] < 400:
            continue
        line = np.array(limb["line"]) @ turn.T
        t = line[0, 1] / H
        drop = np.array([0, (low + (t - foot) * (1 - low) / (1 - foot) - t) * H, 0])
        line = line + drop + (axis(line[0, 1] + drop[1]) - axis(line[0, 1])) * np.array([1, 0, 1])
        grow = 1 + 0.45 * max(0.0, 1 - (line[0, 1] / H) / 0.55)        # low limbs reach further out
        line = line[0] + (line - line[0]) * grow
        length = float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum())
        kind = min(names, key=lambda n: abs(cards[n]["h"] / cards[n]["w"] - limb["len"] / max(2 * limb["half"], 0.4)) + 0.35 * rng.random())
        cd = cards[kind]
        k = max(limb["len"] * s * grow * math.sqrt(girth), length) / (cd["h"] + cd["y0"])
        col = FIR_COL[kind]
        rect = (col / 4 + 0.001, 0.501, (col + 1) / 4 - 0.001, 0.999)
        for roll, scale, fold in ((0.0, 1.0, 0.22), (0.9, 0.9, 0.1), (-0.9, 0.9, 0.1), (0.3, 0.66, 0.3)):
            strip(leaf, line, cd, k * scale, rect, roll + rng.uniform(-0.2, 0.2), fold, bool(rng.random() < 0.5), ao, nf, sway)
    # the leader: two upright sprays close the top
    top = axis(H * 0.86)
    for a in (0.3, 1.87):
        cd = cards["fir3"]
        line = np.array([top + UP * H * 0.15 * t for t in np.linspace(0, 1, 5)])
        strip(leaf, line, cd, H * 0.17 / cd["h"], (0.751, 0.501, 0.999, 0.999), a, 0.0, False, ao, nf, sway)
    bark.fix_winding()
    return bark, leaf


def strip(leaf, line, cd, k, rect, roll, fold, flip, ao, nf, sway, segs=3):
    """A limb photo bent along the limb's own curve: `segs` lengths x 2 halves folded down by `fold`."""
    u0, v0, u1, v1 = rect
    along = unit(line[-1] - line[0])
    side0 = unit(np.cross(along, UP) if abs(along[1]) < 0.95 else np.array([1.0, 0, 0]))
    up0 = unit(np.cross(side0, along))
    side = side0 * math.cos(roll) + up0 * math.sin(roll)
    up = up0 * math.cos(roll) - side0 * math.sin(roll)
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    mid_u = -cd["x0"] / cd["w"]          # where the stem sits across the photo
    rows = []
    for j in range(segs + 1):
        t = j / segs
        d = (cd["y0"] + cd["h"] * t) * k
        q = min(max(d, 0), seg[-1])
        p = np.array([np.interp(q, seg, line[:, a]) for a in range(3)]) + along * (d - q)
        row = []
        for u in (0.0, mid_u, 1.0):
            off = (u - mid_u) * cd["w"] * k * (-1 if flip else 1)
            pt = p + side * off - up * abs(off) * fold
            row.append(leaf.v(pt, nf(pt), (u0 + (u1 - u0) * u, v0 + (v1 - v0) * t), ao(pt), sway(pt, t)))
        rows.append(row)
    for a, b in zip(rows, rows[1:]):
        for i in (0, 1):
            leaf.i += [a[i], a[i + 1], b[i + 1], a[i], b[i + 1], b[i]]


def crown(h, leaf, pts, spreads, cards, prefix, s, centre, ao, nf, sway, per, size, rng):
    """Leaf-cluster photos at the scan's cluster positions, `per` crossed cards each."""
    names = [n for n in cards if n.startswith(prefix)]
    for p, sp in zip(pts, spreads):
        out = unit((p - centre) * np.array([1, 0.7, 1]) + 1e-6)
        for i in range(per):
            n = names[int(rng.integers(len(names)))]
            cd = cards[n]
            k = max(sp * 2.1, 0.45 * s) * size / max(cd["w"], cd["h"]) * rng.uniform(0.9, 1.15)
            a = math.atan2(out[2], out[0]) + (i - (per - 1) / 2) * 1.05 + rng.uniform(-0.25, 0.25)
            face = unit(np.array([math.cos(a), out[1] * 0.8, math.sin(a)]))
            ux = unit(np.cross(UP, face))
            vx = unit(np.cross(face, ux))
            r = rng.uniform(-0.5, 0.5)
            ux, vx = ux * math.cos(r) + vx * math.sin(r), vx * math.cos(r) - ux * math.sin(r)
            h.card(leaf, p, ux, vx, cd["w"] * k, cd["h"] * k, SQUARE[n], ao, nf, sway, flip=bool(rng.random() < 0.5), vb=0.5)


def broad(h, name, lod):
    if lod == 1:
        return h.impostor_cards(name)
    data = job("broad")
    yaw, girth = BROAD_MODELS[name]
    H, R = h.META[name][:2]
    b = data["trees"]["broad"]
    s = H / (b["top"] - b["base"])
    c, sn = math.cos(yaw), math.sin(yaw)
    turn = np.array([[c * girth, 0, sn * girth], [0, 1, 0], [-sn * girth, 0, c * girth]]) * s
    with np.load(os.path.join(CARDS, "broad_trunk.npz")) as z:
        tp, tn, tuv, tt = z["pos"], z["nor"], z["uv"], z["tri"]
    base = np.array([0, b["base"], 0]) + tp[tp[:, 1] < b["base"] + 0.15].mean(0) * np.array([1, 0, 1])
    place = lambda q: (np.asarray(q) - base) @ turn.T - UP * 0.1
    cl = np.array(b["clusters"])
    pts = place(cl[:, :3])
    centre = pts.mean(0)
    reach = np.percentile(np.linalg.norm(pts - centre, axis=1), 90)
    ao = lambda p: 0.4 + 0.6 * float(h.smooth(float(np.linalg.norm(p - centre)), reach * 0.15, reach * 0.95)) * (0.8 + 0.2 * min(1.0, p[1] / H))
    nf = lambda p: unit(unit(p - centre) * 0.8 + UP * 0.45)
    sway = lambda p, tip: min(1.0, 0.1 + 0.6 * p[1] / H + 0.2 * tip)
    rng = np.random.default_rng(int(yaw * 100))
    bark, leaf = h.MB(), h.MB()
    P, N = place(tp), tn @ np.array([[c, 0, sn], [0, 1, 0], [-sn, 0, c]]).T
    for p, n, uv in zip(P, N, tuv):
        bark.v(p, n, (0.5 + 0.5 * uv[0] % 1.0, uv[1] % 1.0), 0.55 + 0.45 * min(1.0, p[1] / 1.5), 0.45 * p[1] / H)
    bark.i = tt.ravel().tolist()
    crown(h, leaf, pts, cl[:, 3] * s, data["cards"], "broad", s, centre, ao, nf, sway, 4, 1.25, rng)
    return bark, leaf


BUSH = {"bush0": (0.3, 46), "bush1": (3.3, 44)}   # yaw, leaf clusters


def bush(h, name, lod):
    """A shrub from the scanned laurel's crown, brought down to the ground."""
    data = job("laurel")
    yaw, n = BUSH[name]
    H, R = h.META[name][:2]
    cl = np.array(data["trees"]["laurel"]["clusters"])
    q = cl[:, :3] - cl[:, :3].mean(0)
    c, sn = math.cos(yaw), math.sin(yaw)
    q = q @ np.array([[c, 0, sn], [0, 1, 0], [-sn, 0, c]]).T
    q = q / np.percentile(np.abs(q), 96, axis=0) * np.array([R * 0.72, H * 0.4, R * 0.72])
    q[:, 1] = np.maximum(q[:, 1] + H * 0.5, 0.16)
    rng = np.random.default_rng(int(yaw * 100))
    q = q[rng.permutation(len(q))[:n if lod == 0 else 12]]
    centre = np.array([0, H * 0.3, 0])
    ao = lambda p: 0.36 + 0.64 * float(h.smooth(float(np.linalg.norm((p - centre) / np.array([R, H * 0.7, R]))), 0.15, 0.95))
    nf = lambda p: unit(unit((p - centre) * np.array([1, 0.8, 1])) * 0.8 + UP * 0.45)
    sway = lambda p, tip: min(1.0, 0.15 + 0.5 * p[1] / H + 0.2 * tip)
    bark, leaf = h.MB(), h.MB()
    crown(h, leaf, q, np.full(len(q), 0.24 if lod == 0 else 0.42), data["cards"], "laurel", 0.5, centre, ao, nf, sway, 2, 1.2, rng)
    return bark, leaf
