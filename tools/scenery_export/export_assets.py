"""Export Cedar Lodge glTF 2.0 assets, PNG textures and JSON manifests (first written for UE 5.8, now read by Godot
through tools/godot_sync_assets.sh).

Run from the repo root: /Applications/Blender.app/Contents/MacOS/Blender -b --python tools/scenery_export/export_assets.py
"""
import base64, json, math, os, re, shutil, struct, sys, tempfile, zlib
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from export_env import export_environment_maps

GAME_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))  # midtown-strike repo root
LODGE_JS = os.path.join(GAME_ROOT, "src", "maps", "lodge_asset.js")
FOLIAGE_JS = os.path.join(GAME_ROOT, "src", "world", "foliage_asset.js")
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")  # gitignored
TEX_DIR = os.path.join(OUT_DIR, "textures")

ZONES = [
    ("lodge", -13.0, -10.0, 13.0, 13.0), ("dock", -24.0, -64.0, -14.0, -42.0),
    ("boathouse", 10.0, -61.0, 26.0, -44.0), ("cabin", -44.0, 18.0, -32.0, 30.0),
    ("greenhouse", 31.0, -15.0, 45.0, -5.0), ("garden", 28.0, 1.0, 50.0, 21.0),
    ("toolshed", 41.0, -32.0, 51.0, -24.0), ("woodshed", 31.0, 46.0, 41.0, 54.0),
    ("parking", -25.0, 37.0, 31.0, 66.0), ("creek", -56.0, -49.0, -30.0, 51.0),
]
INTACT_MESHES = {"terrain", "ground", "mountain", "litter"}
CAR_PALETTE_MATS = {"carpaint", "cartrim", "carchrome"}
CTYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
TCOUNTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def save_png(path, arr_u8):
    h, w, c = arr_u8.shape
    raw = np.empty((h, w * c + 1), dtype=np.uint8)
    raw[:, 0] = 0
    raw[:, 1:] = arr_u8.reshape(h, w * c)
    comp = zlib.compress(raw.tobytes(), 6)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6 if c == 4 else 2, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


def decode_image_bytes(raw_bytes, tmp_dir, tag="img"):
    ext = ".webp" if raw_bytes[:4] == b"RIFF" else ".png" if raw_bytes[:4] == b"\x89PNG" else ".jpg"
    p = os.path.join(tmp_dir, f"{tag}{ext}")
    with open(p, "wb") as f:
        f.write(raw_bytes)
    im = bpy.data.images.load(p)
    im.colorspace_settings.name = "Non-Color"
    w, h = im.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(buf)
    bpy.data.images.remove(im)
    return np.clip(np.round(buf.reshape(h, w, 4)[::-1] * 255.0), 0, 255).astype(np.uint8)


def decode_data_uri(uri, tmp_dir, tag):
    return decode_image_bytes(base64.b64decode(uri.split(",", 1)[1]), tmp_dir, tag)


def unpack_accessor(j, bin_data, idx):
    acc = j["accessors"][idx]
    bv = j["bufferViews"][acc["bufferView"]]
    dt = np.dtype(CTYPES[acc["componentType"]]).newbyteorder("<")
    nc, cnt = TCOUNTS[acc["type"]], acc["count"]
    off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride") or (dt.itemsize * nc)
    eb = dt.itemsize * nc
    if stride == eb:
        arr = np.frombuffer(bin_data, dtype=dt, count=cnt * nc, offset=off).reshape(cnt, nc).copy()
    else:
        raw = np.frombuffer(bin_data, dtype=np.uint8, count=cnt * stride, offset=off).reshape(cnt, stride)
        arr = np.frombuffer(raw[:, :eb].tobytes(), dtype=dt).reshape(cnt, nc).copy()
    if acc.get("normalized"):
        arr = np.clip(arr.astype(np.float32) / 127.0, -1.0, 1.0) if acc["componentType"] == 5120 else arr.astype(np.float32) / 255.0
    return arr.squeeze(-1) if nc == 1 else arr


def normalize_vecs(v):
    lens = np.linalg.norm(v, axis=-1, keepdims=True)
    return np.where(lens > 1e-6, v / np.maximum(lens, 1e-6), np.array([0.0, 1.0, 0.0], dtype=np.float32)).astype(np.float32)


class GltfBuilder:
    def __init__(self):
        self.buf, self.views, self.accs, self.mats, self.mat_map, self.meshes, self.nodes = bytearray(), [], [], [], {}, [], []

    def add_acc(self, arr, ctype, atype, target=34962, normalized=False, minmax=False):
        a = np.ascontiguousarray(arr)
        self.buf.extend(b"\x00" * ((-len(self.buf)) % 4))
        off, raw = len(self.buf), a.tobytes()
        self.buf.extend(raw)
        self.views.append({"buffer": 0, "byteOffset": off, "byteLength": len(raw), "target": target})
        d = {"bufferView": len(self.views) - 1, "componentType": ctype, "count": int(a.shape[0]), "type": atype}
        if normalized:
            d["normalized"] = True
        if minmax and len(a) > 0:
            d["min"], d["max"] = [float(x) for x in a.min(0)], [float(x) for x in a.max(0)]
        self.accs.append(d)
        return len(self.accs) - 1

    def get_material(self, name, factor=None, alpha_mode=None, emissive=None):
        if name in self.mat_map:
            return self.mat_map[name]
        mj = {"name": name, "pbrMetallicRoughness": {"baseColorFactor": factor or [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.8}}
        if alpha_mode:
            mj["alphaMode"] = alpha_mode
            if alpha_mode == "MASK":
                mj["alphaCutoff"] = 0.45
        if emissive:
            mj["emissiveFactor"] = emissive
        self.mats.append(mj)
        self.mat_map[name] = len(self.mats) - 1
        return self.mat_map[name]

    def add_mesh_node(self, name, prims, extras=None):
        m = {"name": name, "primitives": prims}
        if extras:
            m["extras"] = extras
        self.meshes.append(m)
        node = {"name": name, "mesh": len(self.meshes) - 1}
        if extras:
            node["extras"] = extras
        self.nodes.append(node)

    def write(self, gltf_path, bin_name):
        bin_bytes = bytes(self.buf)
        with open(os.path.join(os.path.dirname(gltf_path), bin_name), "wb") as f:
            f.write(bin_bytes)
        root = {
            "asset": {"version": "2.0", "generator": "cedar-lodge-ue export_assets.py"},
            "scene": 0, "scenes": [{"nodes": list(range(len(self.nodes)))}],
            "nodes": self.nodes, "meshes": self.meshes, "materials": self.mats,
            "buffers": [{"uri": bin_name, "byteLength": len(bin_bytes)}],
            "bufferViews": self.views, "accessors": self.accs,
        }
        with open(gltf_path, "w") as f:
            json.dump(root, f, separators=(",", ":"))


def tex_image_index(j, tex_ref):
    if not tex_ref:
        return None
    t = j["textures"][tex_ref["index"]]
    return t["source"] if "source" in t else t.get("extensions", {}).get("EXT_texture_webp", {}).get("source")


def classify_zone(cx, cz):
    for name, x0, z0, x1, z1 in ZONES:
        if x0 <= cx <= x1 and z0 <= cz <= z1:
            return name
    return f"tile_{math.floor(cx / 40.0)}_{math.floor(cz / 40.0)}"


def _lin_to_srgb_u8(lin_rgb):
    c = np.clip(lin_rgb, 0.0, 1.0)
    srgb = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1.0 / 2.4) - 0.055)
    return tuple(int(v) for v in np.clip(np.round(srgb * 255.0), 0, 255))


def _palette_slot(lin_rgb, pal_map, pal_colors):
    """Palette index for a linear vertex colour (quantised to 5 bits per channel), registering new colours."""
    key = tuple(v & 0xF8 for v in _lin_to_srgb_u8(lin_rgb))
    if key not in pal_map:
        pal_map[key] = len(pal_colors)
        pal_colors.append(key)
    return pal_map[key]


def split_mixed_palette_tris(tris, vslot):
    """Give every triangle a single palette slot so UV interpolation never sweeps across other palette cells.

    A triangle whose corners point at different cells (e.g. slot 8 and slot 12) interpolates through the cells
    between them (slot 10 was light grey: a white band on the pickup's black roll bar). Each triangle takes its
    majority slot; vertices shared by triangles with different slots are duplicated.
    Returns (source vertex index per new vertex, new triangles, slot per new vertex).
    """
    s0, s1, s2 = vslot[tris[:, 0]], vslot[tris[:, 1]], vslot[tris[:, 2]]
    tri_slot = np.where((s0 == s1) | (s0 == s2), s0, np.where(s1 == s2, s1, s0))
    stride = int(vslot.max()) + 1
    keys = tris.astype(np.int64) * stride + tri_slot[:, None]
    ukeys, inv = np.unique(keys.ravel(), return_inverse=True)
    return ukeys // stride, inv.reshape(-1, 3), ukeys % stride


def export_scenery(lodge_glb_b64, tmp_dir):
    raw = base64.b64decode(lodge_glb_b64)
    jl = struct.unpack("<I", raw[12:16])[0]
    j = json.loads(raw[20:20 + jl])
    bl = struct.unpack("<I", raw[20 + jl:24 + jl])[0]
    bin_data = raw[28 + jl:28 + jl + bl]
    views, images, mats_meta, exported_tex = j["bufferViews"], j.get("images", []), {}, {}

    for m in j["materials"]:
        mname = m["name"]
        pbr = m.get("pbrMetallicRoughness", {})
        meta = {
            "baseColorFactor": pbr.get("baseColorFactor", [1, 1, 1, 1]),
            "metallicFactor": pbr.get("metallicFactor", 0.0), "roughnessFactor": pbr.get("roughnessFactor", 1.0),
            "alphaMode": m.get("alphaMode"), "emissiveFactor": m.get("emissiveFactor"), "textures": {},
        }
        for role, tref, keep_a in (("albedo", pbr.get("baseColorTexture"), mname == "litter"), ("normal", m.get("normalTexture"), False), ("orm", pbr.get("metallicRoughnessTexture"), False)):
            ii = tex_image_index(j, tref)
            if ii is None:
                continue
            fname = f"{mname}_{role}.png"
            if fname not in exported_tex:
                bv = views[images[ii]["bufferView"]]
                rgba = decode_image_bytes(bin_data[bv["byteOffset"]:bv["byteOffset"] + bv["byteLength"]], tmp_dir, f"glb_{ii}_{fname}")
                save_png(os.path.join(TEX_DIR, fname), rgba if keep_a else rgba[..., :3])
                exported_tex[fname] = True
            meta["textures"][role] = f"textures/{fname}"
        if mname in CAR_PALETTE_MATS:
            meta["palette"] = "textures/car_palette_albedo.png"
        mats_meta[mname] = meta

    gb, manifest_meshes = GltfBuilder(), []
    pal_colors, pal_map, pal_w = [], {}, 64
    for mesh in j["meshes"]:
        mname, extras = mesh["name"], mesh.get("extras", {})
        ps, ns, uvs, cs, tris, voff, has_color = [], [], [], [], [], 0, False
        for prim in mesh["primitives"]:
            attrs = prim["attributes"]
            p = unpack_accessor(j, bin_data, attrs["POSITION"]).astype(np.float32)
            n = normalize_vecs(unpack_accessor(j, bin_data, attrs["NORMAL"]).astype(np.float32))
            uv = unpack_accessor(j, bin_data, attrs["TEXCOORD_0"]).astype(np.float32)
            if "COLOR_0" in attrs:
                c = unpack_accessor(j, bin_data, attrs["COLOR_0"]).astype(np.float32)
                if c.shape[1] == 3:
                    c = np.concatenate([c, np.ones((len(c), 1), dtype=np.float32)], axis=1)
                has_color = True
            else:
                c = np.ones((len(p), 4), dtype=np.float32)
            ps.append(p); ns.append(n); uvs.append(uv); cs.append(c)
            tris.append(unpack_accessor(j, bin_data, prim["indices"]).astype(np.uint32).reshape(-1, 3) + voff)
            voff += len(p)

        P, N, UV, C, I = np.concatenate(ps), np.concatenate(ns), np.concatenate(uvs), np.concatenate(cs), np.concatenate(tris)
        if mname in INTACT_MESHES:
            buckets = [("all", np.arange(len(I)))]
        else:
            zg = {}
            for ti, (cx, _, cz) in enumerate(P[I].mean(axis=1)):
                zg.setdefault(classify_zone(float(cx), float(cz)), []).append(ti)
            buckets = [(zn, np.array(tis, dtype=np.int64)) for zn, tis in sorted(zg.items())]

        mmeta = mats_meta[mname]
        mi = gb.get_material(mname, mmeta["baseColorFactor"], mmeta["alphaMode"], mmeta["emissiveFactor"])
        for zname, tri_ids in buckets:
            uverts, inv = np.unique(I[tri_ids].ravel(), return_inverse=True)
            local_tris = inv.reshape(-1, 3)
            vslot = None
            if mname in CAR_PALETTE_MATS:
                vslot = np.array([_palette_slot(rgb, pal_map, pal_colors) for rgb in C[uverts][:, :3]], dtype=np.int64)
                src, local_tris, vslot = split_mixed_palette_tris(local_tris, vslot)
                uverts = uverts[src]
            sp = P[uverts]
            pmin, pmax = sp.min(axis=0), sp.max(axis=0)
            center = ((pmin + pmax) * 0.5).astype(np.float32)
            sp_local = (sp - center).astype(np.float32)
            sc_f32 = C[uverts].astype(np.float32)
            suv = UV[uverts].copy()
            if vslot is not None:
                suv[:, 0] = (vslot % pal_w + 0.5) / pal_w
                suv[:, 1] = (vslot // pal_w + 0.5) / pal_w
            si = local_tris.ravel().astype(np.uint16 if len(sp_local) < 65535 else np.uint32)
            chunk_name = mname if zname == "all" else f"{mname}_{zname}"
            aout = {"POSITION": gb.add_acc(sp_local, 5126, "VEC3", minmax=True), "NORMAL": gb.add_acc(N[uverts], 5126, "VEC3"), "TEXCOORD_0": gb.add_acc(suv, 5126, "VEC2")}
            if has_color:
                aout["COLOR_0"] = gb.add_acc(sc_f32, 5126, "VEC4", normalized=False)
            ia = gb.add_acc(si, 5123 if len(sp_local) < 65535 else 5125, "SCALAR", target=34963)
            cex = {"material": mname, "zone": zname, "castShadow": bool(extras.get("castShadow", True)), "glass": bool(extras.get("glass", False)), "hasVertexColor": has_color}
            gb.add_mesh_node(chunk_name, [{"attributes": aout, "indices": ia, "material": mi, "mode": 4}], cex)
            manifest_meshes.append({"name": chunk_name, **cex, "center_game": [float(v) for v in center], "bounds_min": [float(v) for v in (pmin - center)], "bounds_max": [float(v) for v in (pmax - center)], "tris": int(len(tri_ids)), "verts": int(len(sp_local))})

    assert len(pal_colors) <= pal_w * pal_w, f"Car palette overflow: {len(pal_colors)} > {pal_w * pal_w}"
    pal_blk = 4
    pal_img = np.full((pal_w * pal_blk, pal_w * pal_blk, 3), 255, dtype=np.uint8)
    for pi, rgb in enumerate(pal_colors[:pal_w * pal_w]):
        pr, pc = pi // pal_w, pi % pal_w
        pal_img[pr * pal_blk:(pr + 1) * pal_blk, pc * pal_blk:(pc + 1) * pal_blk] = rgb
    save_png(os.path.join(TEX_DIR, "car_palette_albedo.png"), pal_img)

    gb.write(os.path.join(OUT_DIR, "lodge_scenery.gltf"), "lodge_scenery.bin")
    with open(os.path.join(OUT_DIR, "scenery_manifest.json"), "w") as f:
        json.dump({"meshes": manifest_meshes, "materials": mats_meta}, f, indent=2)
    return len(manifest_meshes), len(exported_tex) + 1, len(pal_colors)


def decode_foliage_mesh(m):
    raw = base64.b64decode(m["d"])
    nv, nt, scale = m["v"], m["t"], float(m["s"])
    o = 0
    pos = np.frombuffer(raw, dtype="<i2", count=nv * 3, offset=o).reshape(nv, 3).astype(np.float32) * scale; o += nv * 6
    uv = np.frombuffer(raw, dtype="<u2", count=nv * 2, offset=o).reshape(nv, 2).astype(np.float32) / 65535.0; uv[:, 1] = 1.0 - uv[:, 1]; o += nv * 4
    idx = np.frombuffer(raw, dtype="<u2", count=nt * 3, offset=o).copy(); o += nt * 6
    nor = normalize_vecs(np.frombuffer(raw, dtype=np.int8, count=nv * 3, offset=o).reshape(nv, 3).astype(np.float32) / 127.0); o += nv * 3
    ao = np.frombuffer(raw, dtype=np.uint8, count=nv, offset=o).astype(np.float32) / 255.0
    col = np.ones((nv, 4), dtype=np.float32); col[:, :3] = ao[:, None]
    return pos, nor, uv, col, idx


def export_foliage(fol_tex, fol_models, tmp_dir):
    bark = decode_data_uri(fol_tex["bark"], tmp_dir, "fol_bark"); bark_n = decode_data_uri(fol_tex["barkN"], tmp_dir, "fol_barkN")
    leaf = decode_data_uri(fol_tex["leaf"], tmp_dir, "fol_leaf"); leaf[..., 3] = decode_data_uri(fol_tex["leafA"], tmp_dir, "fol_leafA")[..., 0]
    leaf_n = decode_data_uri(fol_tex["leafN"], tmp_dir, "fol_leafN")
    pl = decode_data_uri(fol_tex["pl"], tmp_dir, "fol_pl"); pl[..., 3] = decode_data_uri(fol_tex["plA"], tmp_dir, "fol_plA")[..., 0]
    pl_n = decode_data_uri(fol_tex["plN"], tmp_dir, "fol_plN")
    for fn, arr in (("fol_bark_albedo.png", bark[..., :3]), ("fol_bark_normal.png", bark_n[..., :3]), ("fol_leaf_albedo.png", leaf), ("fol_leaf_normal.png", leaf_n[..., :3]), ("fol_pl_albedo.png", pl), ("fol_pl_normal.png", pl_n[..., :3])):
        save_png(os.path.join(TEX_DIR, fn), arr)

    gb, manifest = GltfBuilder(), {}
    for name, entry in fol_models.items():
        lod0, prims, slots = entry["lod"][0], [], []
        for part in ("bark", "leaf"):
            blob = lod0.get(part)
            if not blob or blob.get("v", 0) == 0 or blob.get("t", 0) == 0:
                continue
            pos, nor, uv, col, idx = decode_foliage_mesh(blob)
            if part == "leaf" and entry["cls"] in ("bush", "tree") and len(pos) > 0:
                pmin_y, pmax_y = float(pos[:, 1].min()), float(pos[:, 1].max())
                h = max(pmax_y - pmin_y, 0.1)
                ctr = np.array([0.0, pmin_y + 0.35 * h, 0.0], dtype=np.float32)
                sph = normalize_vecs((pos - ctr) + np.array([0.0, 0.35 * h, 0.0], dtype=np.float32))
                w = 0.75 if entry["cls"] == "bush" else 0.45
                nor = normalize_vecs(sph * w + nor * (1.0 - w))
            mat_name = "fol_bark" if part == "bark" else ("fol_rock" if entry["cls"] == "rock" else ("fol_pl" if entry["atlas"] == "pl" else "fol_leaf"))
            mi = gb.get_material(mat_name, alpha_mode="MASK" if mat_name in ("fol_leaf", "fol_pl") else None)
            attrs = {"POSITION": gb.add_acc(pos, 5126, "VEC3", minmax=True), "NORMAL": gb.add_acc(nor, 5126, "VEC3"), "TEXCOORD_0": gb.add_acc(uv, 5126, "VEC2"), "COLOR_0": gb.add_acc(col, 5126, "VEC4", normalized=False)}
            prims.append({"attributes": attrs, "indices": gb.add_acc(idx, 5123, "SCALAR", target=34963), "material": mi, "mode": 4})
            slots.append(mat_name)
        gb.add_mesh_node(name, prims, {"cls": entry["cls"], "atlas": entry["atlas"]})
        manifest[name] = {"cls": entry["cls"], "atlas": entry["atlas"], "h": entry["h"], "r": entry["r"], "trunk": entry["trunk"], "slots": slots}

    gb.write(os.path.join(OUT_DIR, "lodge_foliage.gltf"), "lodge_foliage.bin")
    with open(os.path.join(OUT_DIR, "foliage_manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    return len(manifest)


def js_hash(i, j, s):
    i32 = lambda v: (v & 0xFFFFFFFF) - 0x100000000 if (v & 0x80000000) else (v & 0xFFFFFFFF)
    imul = lambda a, b: i32(a * b)
    h = (imul(i32(i), 374761393) ^ imul(i32(j), 668265263) ^ imul(i32(s) + 1, 1013904223)) & 0xFFFFFFFF
    h = imul(i32(h ^ (h >> 13)), 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFFFFFF) / 4294967296.0


def model_for(kind, x, z, is_tree):
    h = js_hash(round(x * 4), round(z * 4), 3)
    if is_tree:
        if kind == "spruce": return "spruce0"
        if kind == "birch": return "birch0" if h < 0.5 else "birch1"
        if kind in ("maple", "alder"): return "maple0"
        return "pine0" if h < 0.5 else "pine1"
    return {"fern": "fern0" if h < 0.5 else "fern1", "fern2": "fern1", "hedge": "bush1", "blueberry": "blueberry0", "clover": "clover0", "lupine": "lupine0", "fireweed": "fireweed0", "reed": "reed0", "cattail": "cattail0", "rock": "rock0" if h < 0.5 else "rock1"}.get(kind, "bush0" if h < 0.5 else "bush1")


def export_lodge_data(data, fol_models):
    def resolve(items, is_tree):
        out = []
        for a in items:
            x, y, z = float(a[0]), float(a[1]), float(a[2])
            s = min(3.0, max(0.2, float(a[3]) if a[3] else 1.0))
            kind = str(a[5]) if len(a) > 5 else ("pine" if is_tree else "bush")
            model = model_for(kind, x, z, is_tree)
            out.append({"x": x, "y": y, "z": z, "sx": s * 1.7 if kind == "hedge" else s, "sy": s * 0.85 if kind == "hedge" else s, "sz": s, "rotY": float(a[4]) if len(a) > 4 and a[4] else 0.0, "kind": kind, "model": model, "cls": fol_models[model]["cls"]})
        return out

    out = {k: data[k] for k in ("name", "half", "bounds", "sun", "water", "spawns", "hotspots", "zones", "colliders", "height")}
    out["foliage"] = {"trees": resolve(data["foliage"].get("trees", []), True), "bushes": resolve(data["foliage"].get("bushes", []), False), "grass": data["foliage"].get("grass")}
    with open(os.path.join(OUT_DIR, "lodge_data.json"), "w") as f:
        json.dump(out, f, separators=(",", ":"))
    return len(out["foliage"]["trees"]), len(out["foliage"]["bushes"])


def main():
    os.makedirs(TEX_DIR, exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix="ue_export_")
    try:
        lodge_txt = open(LODGE_JS, "r").read()
        lodge_data = json.loads(re.search(r"LODGE_DATA\s*=\s*(\{.*\});", lodge_txt, re.S).group(1))
        fol_txt = open(FOLIAGE_JS, "r").read()
        fol_tex = json.loads(re.search(r"FOLIAGE_TEX\s*=\s*(\{.*?\});\n", fol_txt, re.S).group(1))
        fol_models = json.loads(re.search(r"FOLIAGE_MODELS\s*=\s*(\{.*\});", fol_txt, re.S).group(1))
        sc_cnt, tex_cnt, pal_cnt = export_scenery(re.search(r"LODGE_GLB\s*=\s*'([^']+)'", lodge_txt).group(1), tmp_dir)
        fol_cnt = export_foliage(fol_tex, fol_models, tmp_dir)
        env_cnt = export_environment_maps(lodge_data, decode_image_bytes, save_png, TEX_DIR, tmp_dir)
        ntrees, nbushes = export_lodge_data(lodge_data, fol_models)
        print(f"EXPORT_OK scenery_chunks={sc_cnt} scenery_pngs={tex_cnt} car_palette_colors={pal_cnt} env_pngs={env_cnt} foliage_models={fol_cnt} trees={ntrees} bushes={nbushes}", flush=True)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
