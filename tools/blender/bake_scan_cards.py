"""Photographs pieces of the Poly Haven scans (whole branches, leaf clusters, fern fronds, grass) as cutout cards.

  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P tools/blender/bake_scan_cards.py [-- name ...]

Writes <polyhaven_raw>/cards/<name>_{rgba,nor}.png (straight alpha; normals in card space, +Y up) and <job>.json with
each card's size in metres and the branch skeletons. build_foliage.py assembles the plants from them.
"""
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scan_gltf as sg  # noqa: E402

OUT = os.path.join(sg.RAW, "cards")
UP = np.array([0.0, 1.0, 0.0])
SAMPLES = 48
FIR = {"tree": "NurbsPath.004", "tree_b": "NurbsPath.006", "tree_c": "NurbsPath.001"}
MAIN_LIMB_TRIS = 60      # bark islands above this are limbs that leave the trunk; smaller ones are side shoots
TRUNK_TRIS = 1100
LIMB_POINTS = 5          # skeleton points kept per limb
LOG = lambda *a: print("[cards]", *a, flush=True)


def unit(v):
    return v / max(float(np.linalg.norm(v)), 1e-9)


# ---------------------------------------------------------------- rendering
def setup():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = False
    sc.cycles.transparent_max_bounces = 256
    sc.render.film_transparent = True
    sc.render.resolution_percentage = 100
    sc.render.dither_intensity = 0
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.image_settings.color_depth = "16"
    sc.view_settings.look = "None"
    cam = bpy.data.cameras.new("cam")
    cam.type = "ORTHO"
    cam.clip_start, cam.clip_end = 0.001, 100
    co = bpy.data.objects.new("cam", cam)
    bpy.context.collection.objects.link(co)
    sc.camera = co
    return sc, co


def material(name, tex, mode, basis):
    """Unlit material: mode 'color' = albedo darkened in the crevices, 'normal' = normal in the card's axes."""
    m = bpy.data.materials.new(name + mode)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    new, link = nt.nodes.new, nt.links.new
    out, emi = new("ShaderNodeOutputMaterial"), new("ShaderNodeEmission")
    shader = emi.outputs[0]

    def image(path, srgb):
        n = new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(path, check_existing=True)
        n.image.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
        return n

    if mode == "color":
        ao = new("ShaderNodeAmbientOcclusion")
        ao.samples = 8
        ao.inputs["Distance"].default_value = 0.12
        link(image(tex["diff"], True).outputs[0], ao.inputs["Color"])
        ramp = new("ShaderNodeMapRange")
        ramp.inputs["To Min"].default_value = 0.42
        link(ao.outputs["AO"], ramp.inputs["Value"])
        mul = new("ShaderNodeVectorMath")
        mul.operation = "SCALE"
        link(ao.inputs["Color"].links[0].from_socket, mul.inputs[0])
        link(ramp.outputs[0], mul.inputs["Scale"])
        link(mul.outputs[0], emi.inputs[0])
    else:
        nm = new("ShaderNodeNormalMap")
        link(image(tex["nor"], False).outputs[0], nm.inputs["Color"])
        comb = new("ShaderNodeCombineXYZ")
        for i, axis in enumerate(basis):
            d = new("ShaderNodeVectorMath")
            d.operation = "DOT_PRODUCT"
            link(nm.outputs[0], d.inputs[0])
            d.inputs[1].default_value = tuple(axis)
            h = new("ShaderNodeMath")
            h.operation = "MULTIPLY_ADD"
            h.inputs[1].default_value = h.inputs[2].default_value = 0.5
            link(d.outputs["Value"], h.inputs[0])
            link(h.outputs[0], comb.inputs[i])
        link(comb.outputs[0], emi.inputs[0])
    if tex["alpha"]:
        mix, tr = new("ShaderNodeMixShader"), new("ShaderNodeBsdfTransparent")
        link(image(tex["alpha"], False).outputs[0], mix.inputs[0])
        link(tr.outputs[0], mix.inputs[1])
        link(shader, mix.inputs[2])
        shader = mix.outputs[0]
    link(shader, out.inputs[0])
    return m


def make_object(prim):
    me = bpy.data.meshes.new("part")
    me.from_pydata(prim.pos.tolist(), [], prim.tri.tolist())
    uv = me.uv_layers.new()
    uv.data.foreach_set("uv", prim.uv[prim.tri.ravel()].astype(np.float32).ravel())
    me.polygons.foreach_set("use_smooth", np.ones(len(prim.tri), bool))
    me.normals_split_custom_set_from_vertices([tuple(unit(n)) for n in prim.nor])
    ob = bpy.data.objects.new("part", me)
    bpy.context.collection.objects.link(ob)
    return ob


def bake(sc, co, name, prims, mats, origin, right, up, res, margin=0.02):
    """Renders `prims` seen against `right` x `up`; returns {w, h, x0, y0}: the card's extent round `origin`, metres."""
    front = unit(np.cross(right, up))
    P = np.concatenate([p.pos[np.unique(p.tri)] for p in prims]) - origin
    x, y, z = P @ right, P @ up, P @ front
    x0, x1, y0, y1 = x.min() - margin, x.max() + margin, y.min() - margin, y.max() + margin
    w, h = x1 - x0, y1 - y0
    sc.render.resolution_x, sc.render.resolution_y = res
    # the tile is stretched to its box: the card's own w x h undoes it
    sc.render.pixel_aspect_x, sc.render.pixel_aspect_y = 1.0, 1.0
    stretch = np.array([1.0, w * res[1] / (h * res[0]), 1.0])
    centre = origin + right * (x0 + x1) / 2 + up * (y0 + y1) / 2
    axes = np.stack([right, up, front], 1)
    co.data.sensor_fit = "HORIZONTAL"
    co.data.ortho_scale = w
    co.matrix_world = Matrix.Translation((0, 0, float(z.max()) + 1))
    # (baked into the vertices: an object matrix cannot hold a rotation followed by a stretch)
    obs = [make_object(sg.Prim(((p.pos - centre) @ axes) * stretch, p.nor @ axes, p.uv, p.tri, p.mat)) for p in prims]
    for mode, view in (("color", "Standard"), ("normal", "Raw")):
        cache = {}
        for ob, p in zip(obs, prims):
            if p.mat not in cache:
                cache[p.mat] = material(p.mat, mats[p.mat], mode, np.eye(3))
            ob.data.materials.clear()
            ob.data.materials.append(cache[p.mat])
        sc.view_settings.view_transform = view
        sc.render.filepath = os.path.join(OUT, f"{name}_{'rgba' if mode == 'color' else 'nor'}.png")
        bpy.ops.render.render(write_still=True)
        for m in cache.values():
            bpy.data.materials.remove(m)
    for ob in obs:
        me = ob.data
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(me)
    LOG(name, "%.2f x %.2f m" % (w, h), sum(len(p.tri) for p in prims), "triangles")
    return {"w": round(w, 4), "h": round(h, 4), "x0": round(x0, 4), "y0": round(y0, 4)}


# ---------------------------------------------------------------- broadleaf trees
def broadleaf(sc, co, cards, asset, name, clusters, picks):
    """Splits a crown into leaf clusters (k-means), photographs a few from outside, and lists where all of them sit."""
    meshes, mats = sg.load(asset)
    prims = next(iter(meshes.values()))
    leaves = next(p for p in prims if p.mat.endswith("_leaves"))
    shoots = next(p for p in prims if p.mat.endswith("_branches"))
    trunk = next(p for p in prims if p not in (leaves, shoots))
    n, tri, ver = sg.islands(leaves)
    c = np.zeros((n, 3))
    np.add.at(c, ver, leaves.pos)
    c /= np.bincount(ver, minlength=n)[:, None]
    rng = np.random.default_rng(5)
    mid = c[rng.choice(n, clusters, replace=False)]
    for _ in range(12):
        own = np.concatenate([np.argmin(((q[:, None] - mid[None]) ** 2).sum(2), 1) for q in np.array_split(c, 40)])
        mid = np.array([c[own == k].mean(0) if (own == k).any() else mid[k] for k in range(clusters)])
    sn, s_tri, s_ver = sg.islands(shoots)
    sc_ = np.zeros((sn, 3))
    np.add.at(sc_, s_ver, shoots.pos)
    sc_ /= np.bincount(s_ver, minlength=sn)[:, None]
    s_own = np.argmin(((sc_[:, None] - mid[None]) ** 2).sum(2), 1)
    s_len = np.zeros(sn)
    np.maximum.at(s_len, s_ver, 2 * np.linalg.norm(shoots.pos - sc_[s_ver], axis=1))
    crown = c.mean(0)
    count = np.bincount(own, minlength=clusters)
    spread = np.array([np.percentile(np.linalg.norm(c[own == k] - mid[k], axis=1), 90) if count[k] else 0 for k in range(clusters)])
    order = np.argsort(-count)
    for i in range(picks):
        k = order[int((0.1 + 0.5 * i / picks) * clusters)]
        front = unit((mid[k] - crown) * np.array([1, 0.4, 1]))
        right = unit(np.cross(UP, front))
        near = np.linalg.norm(c - mid[k], axis=1) <= spread[k] * 1.1          # no stragglers
        thin = (np.linalg.norm(sc_ - mid[k], axis=1) <= spread[k]) & (s_len < 0.45)   # nor whole boughs
        parts = [leaves.pick(((own == k) & near)[tri]), shoots.pick(((s_own == k) & thin)[s_tri])]
        cards[f"{name}{i}"] = bake(sc, co, f"{name}{i}", [p for p in parts if len(p.tri)], mats, mid[k], right, unit(np.cross(front, right)), (512, 512))
    save_light(trunk, os.path.join(OUT, name + "_trunk.npz"), TRUNK_TRIS)
    lo, hi = trunk.pos.min(0), np.maximum(trunk.pos.max(0), leaves.pos.max(0))
    LOG(asset, clusters, "clusters; leaves each", np.percentile(count, [5, 50, 95]).astype(int).tolist(), "height %.2f" % (hi[1] - lo[1]))
    return {"base": round(float(lo[1]), 3), "top": round(float(hi[1]), 3), "crown": np.round(crown, 3).tolist(),
            "clusters": [[*np.round(mid[k], 3).tolist(), round(float(spread[k]), 3)] for k in range(clusters) if count[k] > 5]}


def save_light(prim, path, tris):
    """The primitive decimated to about `tris` triangles, saved as pos / nor / uv / tri."""
    ob = make_object(prim)
    mod = ob.modifiers.new("d", "DECIMATE")
    mod.ratio = tris / len(prim.tri)
    me = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    me.calc_loop_triangles()
    seen, pos, nor, uv, tri = {}, [], [], [], []
    for t in me.loop_triangles:
        for v, li in zip(t.vertices, t.loops):
            q = me.uv_layers[0].data[li].uv
            key = (v, round(q[0], 4), round(q[1], 4))
            if key not in seen:
                seen[key] = len(pos)
                pos.append(me.vertices[v].co[:])
                nor.append(me.vertices[v].normal[:])
                uv.append(q[:])
            tri.append(seen[key])
    np.savez(path, pos=np.array(pos), nor=np.array(nor), uv=np.array(uv), tri=np.array(tri).reshape(-1, 3))
    LOG(os.path.basename(path), len(tri) // 3, "triangles", len(pos), "vertices")
    bpy.data.objects.remove(ob)


# ---------------------------------------------------------------- undergrowth
def whole(sc, co, cards, asset, name, picks, res, view):
    """Photographs complete small plants of a scan set. view 'side' = as seen standing, 'top' = laid flat."""
    meshes, mats = sg.load(asset)
    for i, (mesh, prims) in enumerate(sorted(meshes.items(), key=lambda kv: -sum(len(p.tri) for p in kv[1]))[:picks]):
        P = np.concatenate([p.pos for p in prims])
        origin = np.array([P[:, 0].mean(), P[:, 1].min(), P[:, 2].mean()])
        flat = P[:, [0, 2]] - P[:, [0, 2]].mean(0)
        a = np.linalg.svd(flat[:: max(1, len(flat) // 4000)], full_matrices=False)[2][0]
        right = unit(np.array([a[0], 0, a[1]]))
        up = UP if view == "side" else unit(np.cross(UP, right))
        cards[f"{name}{i}"] = bake(sc, co, f"{name}{i}", prims, mats, origin, right, up, res)


# clump name: (asset, which of its plants, tallest first, or None for all, plants, width m, depth m, plant scale range)
CLUMPS = {
    "nettle0": ("nettle_plant", slice(0, 4), 26, 0.95, 0.4, (2.3, 3.6)),
    "nettle1": ("nettle_plant", slice(0, 4), 18, 0.8, 0.4, (2.0, 3.2)),
    "shrub0": ("shrub_01", None, 13, 0.9, 0.4, (1.6, 2.2)),
    "shrub1": ("shrub_01", None, 9, 0.8, 0.4, (1.7, 2.4)),
    "sage0": ("shrub_04", None, 14, 0.8, 0.35, (2.4, 3.8)),
    "sage1": ("shrub_04", None, 9, 0.6, 0.3, (2.6, 4.2)),
    "weed0": ("weed_plant_02", None, 12, 0.9, 0.5, (1.3, 2.1)),
    "dandelion0": ("dandelion_01", None, 9, 0.9, 0.4, (1.2, 1.8)),
    "celandine0": ("celandine_01", None, 14, 0.95, 0.4, (1.2, 1.9)),
    "celandine1": ("celandine_01", None, 9, 0.8, 0.4, (1.4, 2.1)),
    "periwinkle0": ("periwinkle_plant", None, 12, 0.9, 0.35, (1.0, 1.7)),
    "sapling0": ("pine_sapling_small", slice(0, 1), 1, 0, 0, (1, 1)),
    "sapling1": ("pine_sapling_small", slice(1, 2), 1, 0, 0, (1, 1)),
    "sapling2": ("pine_sapling_small", slice(2, 3), 1, 0, 0, (1, 1)),
    "fernside0": ("fern_02", None, 5, 0.7, 0.5, (0.9, 1.3)),
    "fernside1": ("fern_02", None, 4, 0.5, 0.4, (1.0, 1.4)),
}


def plants_of(prims):
    """Some scans hold a row of plants in one mesh: split it at the empty gaps along x."""
    x = np.concatenate([p.pos[p.tri][:, :, 0].mean(1) for p in prims])
    edges = np.linspace(x.min(), x.max() + 1e-6, 241)
    full = np.histogram(x, edges)[0] > 0
    cuts = [edges[0]] + [(edges[a] + edges[b]) / 2 for a, b in gaps(full) if b - a >= 4] + [edges[-1]]
    out = []
    for a, b in zip(cuts, cuts[1:]):
        part = [p.pick((p.pos[p.tri][:, :, 0].mean(1) >= a) & (p.pos[p.tri][:, :, 0].mean(1) < b)) for p in prims]
        part = [p for p in part if len(p.tri) > 60]
        if part:
            out.append(part)
    return out


def gaps(full):
    empty = np.flatnonzero(~full)
    return [(r[0], r[-1] + 1) for r in np.split(empty, np.flatnonzero(np.diff(empty) > 1) + 1) if len(r)]


def turned(prim, yaw, k, at):
    c, s = np.cos(yaw), np.sin(yaw)
    m = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return sg.Prim(prim.pos @ m.T * k + at, prim.nor @ m.T, prim.uv, prim.tri, prim.mat)


def clumps(sc, co, cards):
    """Side pictures of small plants standing together: single ones are 10 to 40 cm and vanish in a forest."""
    for name, (asset, parts, count, width, depth, scale) in CLUMPS.items():
        meshes, mats = sg.load(asset)
        rng = np.random.default_rng(sum(map(ord, name)))
        tall = lambda m: -max(np.ptp(p.pos[:, 1]) for p in m)
        pick = sorted((q for m in meshes.values() for q in plants_of(m)) if asset.startswith("shrub") else meshes.values(), key=tall)[parts or slice(None)]
        prims = []
        for i in range(count):
            plant = pick[i % len(pick)]
            P = np.concatenate([p.pos for p in plant])
            foot = np.array([(P[:, 0].min() + P[:, 0].max()) / 2, P[:, 1].min(), (P[:, 2].min() + P[:, 2].max()) / 2])
            # taller towards the middle
            x = (i + 0.5) / count * 2 - 1 if count > 1 else 0
            k = rng.uniform(*scale) * (1 - 0.35 * x * x)
            at = np.array([x * width / 2 + rng.uniform(-0.05, 0.05) * (count > 1), 0, rng.uniform(-0.5, 0.5) * depth])
            for p in plant:
                prims.append(turned(sg.Prim(p.pos - foot, p.nor, p.uv, p.tri, p.mat), rng.uniform(0, 6.283), k, at))
        cards[name] = bake(sc, co, name, prims, mats, np.zeros(3), np.array([1.0, 0, 0]), UP, (512, 512))


# ---------------------------------------------------------------- conifers
def kd(points):
    tree = KDTree(len(points))
    for i, q in enumerate(points):
        tree.insert(Vector(tuple(q)), i)
    tree.balance()
    return tree


def skeleton(prims):
    """Limbs of one fir: [{line, width, twigs}], with every shoot and sprig assigned to its nearest limb."""
    bark = next(p for p in prims if p.mat.endswith("_bark"))
    twig = next(p for p in prims if p.mat.endswith("_twig"))
    trunk = next(p for p in prims if "_trunk" in p.mat)
    n, tri_part, v_part = sg.islands(bark)
    size = np.bincount(tri_part, minlength=n)
    ty = trunk.pos[:, 1]

    def trunk_at(y):
        m = np.abs(ty - y) < 0.25
        return trunk.pos[m].mean(0) if m.any() else trunk.pos[np.argmax(ty)]

    limbs = []
    for i in np.flatnonzero(size >= MAIN_LIMB_TRIS):
        pts = bark.pos[v_part == i]
        axis = trunk_at(pts[:, 1].mean())
        near = pts[np.argmin(np.hypot(pts[:, 0] - axis[0], pts[:, 2] - axis[2]))]
        far = pts[np.argmax(np.linalg.norm(pts - near, axis=1))]
        t = (pts - near) @ unit(far - near)
        edges = np.linspace(t.min(), t.max(), LIMB_POINTS)
        half = (edges[1] - edges[0]) * 0.6
        line = [pts[np.abs(t - e) <= half].mean(0) if (np.abs(t - e) <= half).any() else near + unit(far - near) * e for e in edges]
        limbs.append({"id": int(i), "line": np.array(line)})
    # shoots go to the limb they grow out of (closest approach), sprigs to the closest piece of bark
    root = {L["id"]: j for j, L in enumerate(limbs)}
    main_v = np.flatnonzero(np.isin(v_part, list(root)))
    tree = kd(bark.pos[main_v])
    bark_owner = np.zeros(n, int)
    for i in range(n):
        if i in root:
            bark_owner[i] = root[i]
            continue
        hits = [tree.find(Vector(tuple(q))) for q in bark.pos[v_part == i]]
        bark_owner[i] = root[int(v_part[main_v[min(hits, key=lambda h: h[2])[1]]])]
    tree = kd(bark.pos)
    tn, t_tri, t_v = sg.islands(twig)
    c = np.zeros((tn, 3))
    np.add.at(c, t_v, twig.pos)
    c /= np.bincount(t_v, minlength=tn)[:, None]
    twig_owner = np.array([bark_owner[v_part[tree.find(Vector(tuple(q)))[1]]] for q in c])
    counts = np.bincount(twig_owner, minlength=len(limbs))
    return limbs, bark, bark_owner[tri_part], twig, twig_owner[t_tri], counts, trunk


def limb_frame(line):
    along = unit(line[-1] - line[0])
    right = unit(np.cross(along, UP) if abs(along[1]) < 0.95 else np.array([1.0, 0, 0]))
    return right, along


def conifers(sc, co, cards):
    meshes, mats = sg.load("fir_tree_01")
    trees = {}
    for key, mesh in FIR.items():
        limbs, bark, bark_l, twig, twig_l, counts, trunk = skeleton(meshes[mesh])
        ys = np.linspace(trunk.pos[:, 1].min(), trunk.pos[:, 1].max(), 14)
        spine, radius = [], []
        for y in ys:
            m = np.abs(trunk.pos[:, 1] - y) < 0.3
            c = trunk.pos[m].mean(0)
            spine.append([c[0], y, c[2]])
            radius.append(float(np.median(np.hypot(trunk.pos[m, 0] - c[0], trunk.pos[m, 2] - c[2]))))
        rows = []
        for j, L in enumerate(limbs):
            pts = twig.pos[np.unique(twig.tri[twig_l == j])] if counts[j] else L["line"]
            right, along = limb_frame(L["line"])
            q = pts - L["line"][0]
            rows.append({"line": np.round(L["line"], 3).tolist(), "sprigs": int(counts[j]),
                         "half": round(float(np.percentile(np.abs(q @ right), 95)), 3), "len": round(float(np.percentile(q @ along, 98)), 3)})
        trees[key] = {"spine": np.round(spine, 3).tolist(), "radius": np.round(radius, 3).tolist(), "limbs": rows}
        LOG(mesh, len(rows), "limbs; sprigs per limb", np.percentile(counts, [5, 50, 95]).astype(int).tolist())
        if key != "tree":
            continue
        # four well-filled limbs of different lengths, laid out flat
        full = sorted((r["len"], j) for j, r in enumerate(rows) if r["sprigs"] > np.percentile(counts, 45))
        chosen = [full[int(f * (len(full) - 1))][1] for f in (0.55, 0.75, 0.9, 1.0)]
        for n, j in enumerate(chosen):
            right, along = limb_frame(limbs[j]["line"])
            parts = [bark.pick(bark_l == j), twig.pick(twig_l == j)]
            cards[f"fir{n}"] = bake(sc, co, f"fir{n}", parts, mats, limbs[j]["line"][0], right, along, (512, 1024))
    return trees


JOBS = {
    "fir": lambda sc, co, cards: {**conifers(sc, co, cards)},
    "broad": lambda sc, co, cards: {"broad": broadleaf(sc, co, cards, "tree_small_02", "broad", 110, 4)},
    "laurel": lambda sc, co, cards: {"laurel": broadleaf(sc, co, cards, "island_tree_02", "laurel", 90, 4)},
    "under": lambda sc, co, cards: (whole(sc, co, cards, "fern_02", "fern", 4, (512, 512), "top"),
                                    whole(sc, co, cards, "grass_medium_01", "grass", 6, (512, 512), "side"), {})[2],
}


JOBS["wild"] = lambda sc, co, cards: (clumps(sc, co, cards), {})[1]


def main():
    names = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else list(JOBS)
    os.makedirs(OUT, exist_ok=True)
    sc, co = setup()
    for name in names:   # one result file per job, so the jobs can run side by side
        cards = {}
        trees = JOBS[name](sc, co, cards)
        with open(os.path.join(OUT, name + ".json"), "w") as fh:
            json.dump({"cards": cards, "trees": trees}, fh)


if __name__ == "__main__":
    main()
