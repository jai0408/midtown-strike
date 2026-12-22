"""Reads the Poly Haven glTF scans with NumPy (Blender's importer is slow on multi-million triangle trees)."""
import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.environ.get("POLYHAVEN_RAW") or os.path.join(os.path.dirname(ROOT), "polyhaven_raw")
DTYPE = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}
SOLID = {"periwinkle_plant"}      # marked as cut out, but modelled leaf by leaf
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class Prim:
    """One primitive in model space (Y up): pos (n, 3), nor (n, 3), uv (n, 2; v up), tri (t, 3), material name."""

    def __init__(self, pos, nor, uv, tri, mat):
        self.pos, self.nor, self.uv, self.tri, self.mat = pos, nor, uv, tri, mat

    def pick(self, keep):
        """The primitive reduced to the triangles where `keep` is true."""
        tri = self.tri[keep]
        used, inv = np.unique(tri, return_inverse=True)
        return Prim(self.pos[used], self.nor[used], self.uv[used], inv.reshape(-1, 3), self.mat)


def load(asset):
    """{mesh name: [Prim]} plus {material name: {'diff': path, 'nor': path, 'alpha': path or None}}."""
    base = os.path.join(RAW, "models", asset)
    with open(os.path.join(base, asset + ".gltf")) as fh:
        g = json.load(fh)
    blobs = [np.fromfile(os.path.join(base, b["uri"]), np.uint8) for b in g["buffers"]]

    def acc(i):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        dt, w = np.dtype(DTYPE[a["componentType"]]), WIDTH[a["type"]]
        assert v.get("byteStride", w * dt.itemsize) == w * dt.itemsize, "interleaved buffers are not supported"
        o = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return blobs[v["buffer"]][o:o + a["count"] * w * dt.itemsize].view(dt).reshape(-1, w)

    mats = {}
    for m in g["materials"]:
        tex = lambda t: os.path.join(base, g["images"][g["textures"][t["index"]]["source"]]["uri"]) if t else None
        diff = tex(m["pbrMetallicRoughness"].get("baseColorTexture"))
        alpha = None
        if m.get("alphaMode", "OPAQUE") != "OPAQUE" and diff:
            alpha = diff.replace("_diff_1k.jpg", "_alpha_1k.png")
            if asset in SOLID:
                alpha = None
            assert alpha is None or os.path.isfile(alpha), "missing alpha map " + alpha
        mats[m["name"]] = {"diff": diff, "nor": tex(m.get("normalTexture")), "alpha": alpha}
    meshes = {}
    for m in g["meshes"]:
        prims = []
        for p in m["primitives"]:
            at = p["attributes"]
            pos = acc(at["POSITION"]).astype(np.float64)
            uv = acc(at["TEXCOORD_0"]).astype(np.float64) if "TEXCOORD_0" in at else np.zeros((len(pos), 2))
            uv = np.stack([uv[:, 0], 1 - uv[:, 1]], 1)
            prims.append(Prim(pos, acc(at["NORMAL"]).astype(np.float64), uv, acc(p["indices"]).reshape(-1, 3).astype(np.int64), g["materials"][p["material"]]["name"]))
        meshes[m["name"]] = prims
    return meshes, mats


def islands(prim):
    """(number of loose parts, part index per triangle, part index per vertex); vertices are welded by position first."""
    u, w = np.unique(np.round(prim.pos, 5), axis=0, return_inverse=True)
    w = w.ravel()
    t = w[prim.tri]
    lab = np.arange(len(u))
    e = np.concatenate([t[:, :2], t[:, 1:]])
    while True:
        a, b = lab[e[:, 0]], lab[e[:, 1]]
        open_ = a != b
        if not open_.any():
            break
        e, a, b = e[open_], a[open_], b[open_]
        np.minimum.at(lab, np.maximum(a, b), np.minimum(a, b))
        while not np.array_equal(lab[lab], lab):
            lab = lab[lab]
    _, lab = np.unique(lab, return_inverse=True)
    lab = lab.ravel()
    return int(lab.max()) + 1, lab[t[:, 0]], lab[w]
