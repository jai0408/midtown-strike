"""Reduces the scanned crates, barrels, tyre and rocks from Poly Haven to game meshes.

  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P tools/blender/build_scan_props.py
  python3 -I tools/pack_props.py            # adds the textures -> src/world/scan_props_asset.js

Writes ../polyhaven_raw/props.json. Every prop stands on y = 0, centred, at the size its `fit` gives.
"""
import base64
import json
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scan_gltf

CRATE = ("old_military_crate_a", "old_military_crate_lid_a", "old_military_crate_latch_a", "old_military_crate_loop_a")
# name: (asset, nodes or None for all, triangles, fit)
PROPS = {
    "crate": ("old_military_crate", CRATE, 700, None),
    "barrel0": ("Barrel_01", None, 900, None),
    "barrel1": ("Barrel_02", None, 900, None),
    "tyre": ("old_tyre", None, 700, None),
    "trunk": ("dead_tree_trunk_02", None, 1500, None),
    "stump": ("tree_stump_01", None, 800, None),
    **{f"rock{i}": ("rock_moss_set_01", (f"rock_moss_set_01_rock0{i + 1}",), 1100, "unit") for i in range(6)},
    **{f"pebble{i}": ("rock_moss_set_01", (f"rock_moss_set_01_rock0{n}",), 60, "unit") for i, n in enumerate((1, 3, 4))},
}
# the square mile: dead wood, boulders and cliff faces; "_far" = the version for a distance
for _i, _n in enumerate("abc"):
    PROPS[f"branch{_i}"] = ("dry_branches_medium_01", ("dry_branches_medium_01_" + _n,), 220, None)
PROPS["stump2"] = ("tree_stump_02", None, 500, None)
for _name, _asset, _near, _far in (("boulder", "namaqualand_boulder_03", 900, 110), ("cliff0", "rock_face_01", 1500, 200), ("cliff1", "rock_face_02", 1500, 200),
                                   ("cliff2", "mountainside", 2600, 340), ("cliff3", "namaqualand_cliff_01", 2200, 300), ("cliff4", "namaqualand_cliff_02", 3000, 420)):
    PROPS[_name] = (_asset, None, _near, "front" if _name != "boulder" else None)
    PROPS[_name + "_far"] = (_asset, None, _far, PROPS[_name][3])


def facing(pos, nor, tri):
    """Turns a cliff scan (an open shell) so that it looks along +z."""
    p = pos[tri]
    a = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]).sum(0)
    t = np.arctan2(a[0], a[2])
    c, s = np.cos(t), np.sin(t)
    m = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
    return pos @ m.T, nor @ m.T


def reduced(asset, nodes, triangles):
    """(pos, nor, uv, tri) in glTF axes after joining `nodes` and collapsing edges down to `triangles`."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.import_scene.gltf(filepath=os.path.join(scan_gltf.RAW, "models", asset, asset + ".gltf"))
    obs = [o for o in bpy.data.objects if o.type == "MESH" and (nodes is None or o.name in nodes)]
    assert obs and (nodes is None or len(obs) == len(nodes)), (asset, [o.name for o in bpy.data.objects])
    for o in bpy.data.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.make_single_user(object=True, obdata=True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if len(obs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-5)      # glTF splits vertices at UV seams; the UVs live on corners here
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.data.calc_loop_triangles()
    mod = ob.modifiers.new("d", "DECIMATE")
    mod.ratio = min(1.0, triangles / len(ob.data.loop_triangles))
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier="d")
    me = ob.data
    n = len(me.loops)
    vi, uv, nor = np.empty(n, np.int32), np.empty(n * 2, np.float32), np.empty(n * 3, np.float32)
    me.loops.foreach_get("vertex_index", vi)
    me.uv_layers.active.data.foreach_get("uv", uv)
    me.corner_normals.foreach_get("vector", nor)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("loops", tri)
    swap = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)
    pos, nor, uv = swap(co.reshape(-1, 3)[vi]), swap(nor.reshape(-1, 3)), uv.reshape(-1, 2)
    uv = np.stack([uv[:, 0], 1 - uv[:, 1]], 1)
    key = np.round(np.concatenate([pos * 1e4, nor * 40, uv * 8192], 1)).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return pos[first], nor[first], uv[first], inv.ravel()[tri].reshape(-1, 3)


def main():
    out = {}
    for name, (asset, nodes, triangles, fit) in PROPS.items():
        pos, nor, uv, tri = reduced(asset, nodes, triangles)
        if name == "tyre":                              # stands upright in the scan: lay it down (turn about x)
            pos, nor = pos[:, [0, 2, 1]] * (1, 1, -1), nor[:, [0, 2, 1]] * (1, 1, -1)
        if fit == "front":
            pos, nor = facing(pos, nor, tri)
        lo, hi = pos.min(0), pos.max(0)
        pos = pos - np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])
        if fit == "unit":                               # rocks: mean horizontal radius 1
            pos = pos / ((hi[0] - lo[0] + hi[2] - lo[2]) / 4)
        uv = uv - np.floor(uv.min(0))
        assert uv.max() <= 1.001 and len(pos) < 65536, (name, uv.max(), len(pos))
        s = float(np.abs(pos).max()) / 32767
        blob = (np.round(pos / s).astype("<i2").tobytes() + np.round(np.clip(uv, 0, 1) * 65535).astype("<u2").tobytes()
                + tri.astype("<u2").tobytes() + np.round(np.clip(nor, -1, 1) * 127).astype(np.int8).tobytes())
        out[name] = dict(asset=asset, v=len(pos), t=len(tri), s=s, size=np.ptp(pos, 0).round(3).tolist(), d=base64.b64encode(blob).decode())
        print("[props]", name, len(tri), "tris", len(pos), "verts, size", out[name]["size"], flush=True)
    with open(os.path.join(scan_gltf.RAW, "props.json"), "w") as fh:
        json.dump(out, fh)


if __name__ == "__main__":
    main()
