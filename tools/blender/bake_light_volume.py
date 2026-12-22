"""Bakes the bounced light of Cedar Lodge into an irradiance volume (an ambient cube per grid cell).

  node tools/dump_lodge.mjs <dir>
  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P tools/blender/bake_light_volume.py -- <dir> [samples]

Every cell gets six tiny patches facing +X -X +Y -Y +Z -Z; Cycles (CPU) bakes the light arriving on them: the sky (direct and
bounced) plus the sun after at least one bounce. The game adds the direct sun itself. Units match three.js: irradiance
under a sun of SUN lux. Writes src/maps/lodge_light_asset.js (read by src/world/light_volume.js).
"""
import base64
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(os.path.dirname(ROOT), "polyhaven_raw")
OUT = os.path.join(ROOT, "src", "maps", "lodge_light_asset.js")
ARGS = sys.argv[sys.argv.index("--") + 1:]
DIR, SAMPLES = ARGS[0], int(ARGS[1]) if len(ARGS) > 1 else 96
NX, NY, NZ = 120, 12, 136                  # cells of 1 m
X0, Y0, Z0 = -60.0, -1.0, -68.0            # corner of the volume, game axes (Y up)
SUN, SUN_COLOR = 5.6, (1.0, 0.776, 0.509)  # scene.js, linear
SKY = 1.35                                 # irradiance of the open sky on level ground
SKY_CLAMP = 4.0                            # the HDRI's own sun must not light the scene twice
MAX = 4.0                                  # stored range
# linear albedo of the ground layers (splat R G B A) and of the plants
GROUND = ((0.075, 0.105, 0.035), (0.085, 0.055, 0.028), (0.20, 0.165, 0.13), (0.16, 0.15, 0.14))
LEAF, LEAF_OPACITY = (0.05, 0.08, 0.025), 0.6
AXES = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)
TO_BLENDER = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))   # game (Y up) -> Blender (Z up)
LOG = lambda *a: print("[light]", *a, flush=True)


def flat_material(name, color, opacity=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out, dif = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeBsdfDiffuse")
    dif.inputs[0].default_value = (*color, 1)
    if opacity < 1:
        mix, tr = nt.nodes.new("ShaderNodeMixShader"), nt.nodes.new("ShaderNodeBsdfTransparent")
        mix.inputs[0].default_value = opacity
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(dif.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs[0])
    else:
        nt.links.new(dif.outputs[0], out.inputs[0])
    return m


def ground_material(splat):
    """Splat-weighted mean albedo of the scanned ground layers."""
    m = flat_material("ground_splat", (0, 0, 0))
    nt = m.node_tree
    N, L = nt.nodes.new, nt.links.new
    geo, sep, comb = N("ShaderNodeNewGeometry"), N("ShaderNodeSeparateXYZ"), N("ShaderNodeCombineXYZ")
    L(geo.outputs["Position"], sep.inputs[0])

    def affine(sock, k, c):
        n = N("ShaderNodeMath")
        n.operation = "MULTIPLY_ADD"
        L(sock, n.inputs[0])
        n.inputs[1].default_value, n.inputs[2].default_value = k, c
        return n.outputs[0]

    s = splat["size"]
    L(affine(sep.outputs[0], 1 / s, -splat["x0"] / s), comb.inputs[0])
    L(affine(sep.outputs[1], 1 / s, 1 + splat["z0"] / s), comb.inputs[1])      # Blender y = -z, image rows run down
    img = N("ShaderNodeTexImage")
    img.image = bpy.data.images.load(os.path.join(DIR, "splat.png"))
    img.image.colorspace_settings.name = "Non-Color"
    img.image.alpha_mode = "CHANNEL_PACKED"
    img.extension = "EXTEND"
    L(comb.outputs[0], img.inputs[0])
    rgb = N("ShaderNodeSeparateColor")
    L(img.outputs[0], rgb.inputs[0])
    total = None
    for sock, col in zip([*rgb.outputs, img.outputs[1]], GROUND):
        v = N("ShaderNodeVectorMath")
        v.operation = "SCALE"
        v.inputs[0].default_value = col
        L(sock, v.inputs["Scale"])
        if total:
            add = N("ShaderNodeVectorMath")
            L(total, add.inputs[0])
            L(v.outputs[0], add.inputs[1])
            total = add.outputs[0]
        else:
            total = v.outputs[0]
    dif = next(n for n in nt.nodes if n.type == "BSDF_DIFFUSE")
    L(total, dif.inputs[0])
    return m


def build_scene(info):
    bpy.ops.import_scene.gltf(filepath=os.path.join(DIR, "lodge.glb"))
    ground = ground_material(info["splat"])
    for ob in list(bpy.data.objects):
        if ob.type != "MESH":
            continue
        names = " ".join(s.material.name for s in ob.material_slots if s.material)
        if "glass" in names or "mountain" in names:
            bpy.data.objects.remove(ob)
        elif "terrain" in names or "ground" in names:
            ob.data.materials.clear()
            ob.data.materials.append(ground)
    with open(os.path.join(DIR, "foliage.json")) as fh:
        fol = json.load(fh)
    leaf, bark = flat_material("leaf", LEAF, LEAF_OPACITY), flat_material("bark", (0.09, 0.07, 0.055))
    meshes = {}
    for name, lod in fol["models"].items():
        meshes[name] = []
        for key, mat in (("bark", bark), ("leaf", leaf)):
            b = lod[key]
            raw = base64.b64decode(b["d"])
            pos = np.frombuffer(raw, "<i2", b["v"] * 3).reshape(-1, 3) * b["s"]
            tri = np.frombuffer(raw, "<u2", b["t"] * 3, b["v"] * 10).reshape(-1, 3)
            me = bpy.data.meshes.new(name + key)
            me.from_pydata(np.stack([pos[:, 0], -pos[:, 2], pos[:, 1]], 1).tolist(), [], tri.tolist())
            me.materials.append(mat)
            meshes[name].append(me)
    pick = {"spruce": ("spruce0",), "birch": ("birch0", "birch1"), "pine": ("pine0", "pine1")}
    for i, (x, y, z, s, yaw, kind) in enumerate(fol["trees"]):
        options = pick.get(kind, ("maple0",))
        for me in meshes[options[i % len(options)]]:
            ob = bpy.data.objects.new("tree", me)
            ob.location, ob.scale, ob.rotation_euler = (x, -z, y), (s, s, s), (0, 0, yaw)
            bpy.context.collection.objects.link(ob)
    LOG(len(bpy.data.objects), "objects")


def lights(info):
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.data.color, sun.data.angle = SUN, SUN_COLOR, 0.01
    d = info["sun"]
    from mathutils import Vector
    sun.rotation_euler = Vector((d[0], -d[2], d[1])).to_track_quat("Z", "Y").to_euler()
    bpy.context.collection.objects.link(sun)
    img = bpy.data.images.load(os.path.join(RAW, "hdris", "alps_field", "alps_field_2k.hdr"))
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = np.minimum(px.reshape(h, w, 4)[..., :3], SKY_CLAMP)
    el = (np.arange(h) + 0.5) / h * np.pi - np.pi / 2
    weight = np.maximum(np.sin(el), 0) * np.cos(el) * (np.pi / h) * (2 * np.pi / w)
    E = (px * weight[:, None, None]).sum((0, 1))
    LOG("sky irradiance before scaling", E.round(3))
    world = bpy.data.worlds.new("sky")
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    env, bg, out = nt.nodes.new("ShaderNodeTexEnvironment"), nt.nodes.new("ShaderNodeBackground"), nt.nodes.new("ShaderNodeOutputWorld")
    clamp = nt.nodes.new("ShaderNodeVectorMath")
    clamp.operation = "MINIMUM"
    clamp.inputs[1].default_value = (SKY_CLAMP,) * 3
    env.image = img
    nt.links.new(env.outputs[0], clamp.inputs[0])
    nt.links.new(clamp.outputs[0], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])
    bpy.context.scene.world = world
    return sun, bg, SKY / float(E.mean())


def probes():
    """One object holding six 4 mm patches per cell, each patch owning one texel of the bake image."""
    gx, gy, gz = np.meshgrid(np.arange(NX), np.arange(NY), np.arange(NZ), indexing="ij")
    centre = np.stack([gx + X0 + 0.5, gy + Y0 + 0.5, gz + Z0 + 0.5], -1)
    W, H = NX * 6, NY * NZ
    quads, uvs = [], []
    for f, n in enumerate(AXES):
        a = np.array([0, 1, 0]) if n[1] == 0 else np.array([1, 0, 0])
        b = np.cross(n, a)
        ring = np.array([-a - b, a - b, a + b, -a + b]) * 0.002
        if np.dot(np.cross(ring[1] - ring[0], ring[2] - ring[0]), n) < 0:
            ring = ring[::-1]
        quads.append((centre[..., None, :] + ring).reshape(-1, 4, 3))
        u, v = gx + f * NX, gy * NZ + gz
        corner = np.array([[0, 0], [1, 0], [1, 1], [0, 1]])
        uvs.append(np.stack([(u[..., None] + corner[:, 0]) / W, (v[..., None] + corner[:, 1]) / H], -1).reshape(-1, 4, 2))
    P, U = np.concatenate(quads), np.concatenate(uvs)
    n = len(P)
    me = bpy.data.meshes.new("probes")
    me.vertices.add(n * 4)
    me.vertices.foreach_set("co", np.stack([P[..., 0], -P[..., 2], P[..., 1]], -1).astype(np.float32).ravel())
    me.loops.add(n * 4)
    me.loops.foreach_set("vertex_index", np.arange(n * 4, dtype=np.int32))
    me.polygons.add(n)
    me.polygons.foreach_set("loop_start", np.arange(n, dtype=np.int32) * 4)
    me.uv_layers.new().data.foreach_set("uv", U.astype(np.float32).ravel())
    me.update(calc_edges=True)
    ob = bpy.data.objects.new("probes", me)
    bpy.context.collection.objects.link(ob)
    for k in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_shadow", "visible_camera"):
        setattr(ob, k, False)
    mat = flat_material("probe", (1, 1, 1))
    img = bpy.data.images.new("bake", W, H, float_buffer=True, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = img
    mat.node_tree.nodes.active = node
    me.materials.append(mat)
    return ob, img


def bake(ob, img, direct):
    sc = bpy.context.scene
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    sc.render.bake.margin = 0
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"} if direct else {"INDIRECT"}, use_clear=True)
    px = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(px)
    a = px.reshape(NY, NZ, 6, NX, 4)[..., :3]
    return a.transpose(2, 0, 1, 3, 4) * np.pi          # (face, y, z, x, rgb); the pass is radiance of a white surface


def valid_cells(info):
    """False for cells below the terrain or inside a solid collider."""
    h = info["height"]
    n, size = h["n"], h["size"]
    H = np.frombuffer(base64.b64decode(h["data"]), "<f4").reshape(n, n)
    xs, ys, zs = X0 + 0.5 + np.arange(NX), Y0 + 0.5 + np.arange(NY), Z0 + 0.5 + np.arange(NZ)
    ix, iz = np.round((xs - h["x0"]) * (n - 1) / size).astype(int), np.round((zs - h["z0"]) * (n - 1) / size).astype(int)
    ok = ys[:, None, None] > H[iz][:, ix][None] + 0.05
    for c in info["colliders"]:
        x0, y0, z0, x1, y1, z1 = c[:6]
        ok[np.ix_((ys > y0) & (ys < y1), (zs > z0) & (zs < z1), (xs > x0) & (xs < x1))] = False
    return ok


def fill(vol, ok):
    """Solid cells take the mean of their open neighbours (nearest first), so filtering never reads black."""
    ok = ok.copy()
    vol = vol * ok[None, ..., None]
    for _ in range(3):
        s, c = np.zeros_like(vol), np.zeros(ok.shape)
        for ax in range(3):
            for d in (1, -1):
                m = np.roll(ok, d, ax)
                edge = [slice(None)] * 3
                edge[ax] = 0 if d == 1 else -1
                m[tuple(edge)] = False
                s += np.roll(vol, d, ax + 1) * m[None, ..., None]
                c += m
        new = ~ok & (c > 0)
        vol[:, new] = (s / np.maximum(c, 1)[None, ..., None])[:, new]
        ok |= new
    return vol, ok


def main():
    with open(os.path.join(DIR, "lodge.json")) as fh:
        info = json.load(fh)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"   # the GPU spends many minutes compiling its bake kernels
    sc.cycles.samples = SAMPLES
    sc.cycles.use_adaptive_sampling = False
    sc.cycles.max_bounces, sc.cycles.diffuse_bounces, sc.cycles.transparent_max_bounces = 4, 4, 24
    sc.cycles.sample_clamp_indirect = 8
    build_scene(info)
    sun, sky, strength = lights(info)
    ob, img = probes()
    sun.hide_render, sky.inputs[1].default_value = True, strength
    from_sky = bake(ob, img, True)
    LOG("sky pass", from_sky.mean((1, 2, 3)).round(3).tolist())
    sun.hide_render, sky.inputs[1].default_value = False, 0.0
    from_sun = bake(ob, img, False)
    LOG("sun bounce pass", from_sun.mean((1, 2, 3)).round(3).tolist())
    ok = valid_cells(info)
    vol, filled = fill(from_sky + from_sun, ok)
    LOG("open cells %.0f%%" % (100 * ok.mean()), "over range %.2f%%" % (100 * (vol > MAX).mean()))
    np.savez_compressed(os.path.join(DIR, "light.npz"), vol=vol.astype(np.float32), ok=filled)


if __name__ == "__main__":
    main()
