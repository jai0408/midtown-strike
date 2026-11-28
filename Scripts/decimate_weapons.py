"""Prepares the four weapon models for the phone: join, orient, decimate, scale, re-origin, export.

Run: /Applications/Blender.app/Contents/MacOS/Blender -b --python Scripts/decimate_weapons.py
Reads the raw models in the game folder (../ from the repo) and writes SourceAssets/weapons/{rifle,pistol,sniper,knife}.glb
plus weapons_manifest.json. Output axes in Blender: barrel/blade along +X, up +Z, grip at the origin, real size in metres.

Orientation heuristics (the source files use arbitrary axes):
- Length axis = the longest bounding-box axis.
- Muzzle end = the thinner end (barrels and blades are slimmer than stocks and grips).
- Up = the side where the vertex centroid lies (receivers and slides are dense; grips and magazines hang below).
- Grip = a fixed fraction of the length from the rear (GRIP_FROM_REAR per weapon), at mid height.
"""
import json
import os

import bmesh
import bpy
import mathutils

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.dirname(REPO)
OUT_DIR = os.path.join(REPO, "SourceAssets", "weapons")
WEAPONS = {
    # name: (source file, target triangles or None to keep, real length in metres, grip fraction from the rear)
    "rifle": ("assault rifle.glb", 8000, 0.90, 0.36),
    "pistol": ("hand gun.glb", 4500, 0.20, 0.22),
    "sniper": ("sniper.glb", 8000, 1.20, 0.38),
    "knife": ("knife.glb", None, 0.30, 0.18),
}
END_SLICE = 0.15   # share of the length sampled at each end to compare thickness
DECIMATE_PASSES = 4
MIN_PASS_RATIO = 0.20
MAX_TEXTURE_PX = 1024


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _is_shadow_card(obj):
    """True for flat transparent ground-shadow quads (like Material_54 in hand gun.glb) that skew bounds."""
    poly_count = len(obj.data.polygons)
    if poly_count == 0:
        return True
    if poly_count <= 4:
        pts = [obj.matrix_world @ v.co for v in obj.data.vertices]
        mins = [min(p[i] for p in pts) for i in range(3)]
        maxs = [max(p[i] for p in pts) for i in range(3)]
        ext = [maxs[i] - mins[i] for i in range(3)]
        if max(ext) > 0 and min(ext) < 1e-4 * max(ext):
            return True
        if all(m and m.blend_method == "BLEND" for m in obj.data.materials):
            return True
    return False


def _cleanup_mesh(obj):
    """Drop tiny BLEND shadow-card faces, weld split vertices, and remove loose verts/edges."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    blend_slots = {i for i, m in enumerate(obj.data.materials) if m and m.blend_method == "BLEND"}
    if blend_slots:
        faces_by_slot = {}
        for f in bm.faces:
            if f.material_index in blend_slots:
                faces_by_slot.setdefault(f.material_index, []).append(f)
        to_delete = [f for faces in faces_by_slot.values() if len(faces) <= 4 for f in faces]
        if to_delete:
            bmesh.ops.delete(bm, geom=to_delete, context="FACES")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    loose_edges = [e for e in bm.edges if not e.link_faces]
    if loose_edges:
        bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
    loose_verts = [v for v in bm.verts if not v.link_faces and not v.link_edges]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def import_joined(path):
    bpy.ops.import_scene.gltf(filepath=path)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH" and not _is_shadow_card(o)]
    if not meshes:
        meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    world = obj.matrix_world.copy()
    obj.parent = None
    obj.matrix_world = world
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in list(bpy.context.scene.objects):   # drop empties and discarded shadow cards
        if o != obj:
            bpy.data.objects.remove(o, do_unlink=True)
    _cleanup_mesh(obj)
    return obj


def coords(obj):
    return [v.co.copy() for v in obj.data.vertices]


def thickness(points, axis_idx, lo, hi):
    others = [i for i in range(3) if i != axis_idx]
    sel = [p for p in points if lo <= p[axis_idx] <= hi]
    if not sel:
        return 0.0
    return sum(max(p[i] for p in sel) - min(p[i] for p in sel) for i in others)


def orientation_matrix(points):
    """Rotation that maps the length axis to +X (muzzle forward) and the up side to +Z."""
    mins = [min(p[i] for p in points) for i in range(3)]
    maxs = [max(p[i] for p in points) for i in range(3)]
    ext = [maxs[i] - mins[i] for i in range(3)]
    length_axis = max(range(3), key=lambda i: ext[i])
    rest = [i for i in range(3) if i != length_axis]
    up_axis = max(rest, key=lambda i: ext[i])        # guns are taller (grip, magazine) than they are wide
    lo, hi = mins[length_axis], maxs[length_axis]
    span = hi - lo
    fwd_sign = 1.0 if thickness(points, length_axis, hi - span * END_SLICE, hi) < thickness(points, length_axis, lo, lo + span * END_SLICE) else -1.0
    centroid_up = sum(p[up_axis] for p in points) / len(points)
    up_sign = 1.0 if centroid_up > (mins[up_axis] + maxs[up_axis]) * 0.5 else -1.0
    fwd = mathutils.Vector((0.0, 0.0, 0.0)); fwd[length_axis] = fwd_sign
    up = mathutils.Vector((0.0, 0.0, 0.0)); up[up_axis] = up_sign
    side = up.cross(fwd)
    return mathutils.Matrix((fwd, side, up)).to_4x4()   # rows = new axes in old coordinates


def bounds(points):
    mins = mathutils.Vector([min(p[i] for p in points) for i in range(3)])
    maxs = mathutils.Vector([max(p[i] for p in points) for i in range(3)])
    return mins, maxs


def decimate(obj, target_tris):
    """Collapse-decimate by polygon count (not loose-vertex count) so split-UV meshes keep full detail."""
    if not target_tris:
        return
    for _ in range(DECIMATE_PASSES):
        count = len(obj.data.polygons)
        if count <= target_tris:
            return
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = max(MIN_PASS_RATIO, target_tris / count)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
        _cleanup_mesh(obj)
        after = len(obj.data.polygons)
        if after >= count * 0.99:
            return


def shrink_textures():
    """Phones do not need 4K weapon textures: cap every image at MAX_TEXTURE_PX (keeps the APK small)."""
    for img in bpy.data.images:
        w, h = img.size[0], img.size[1]
        if max(w, h) > MAX_TEXTURE_PX:
            scale = MAX_TEXTURE_PX / max(w, h)
            img.scale(max(1, int(w * scale)), max(1, int(h * scale)))


def process(name, src, target_tris, length_m, grip_frac):
    clear_scene()
    obj = import_joined(os.path.join(RAW_DIR, src))
    before = len(obj.data.polygons)
    obj.data.transform(orientation_matrix(coords(obj)))
    mins, maxs = bounds(coords(obj))
    cur_len = maxs.x - mins.x
    obj.data.transform(mathutils.Matrix.Scale(length_m / cur_len if cur_len > 0 else 1.0, 4))
    mins, maxs = bounds(coords(obj))
    grip = mathutils.Vector((mins.x + (maxs.x - mins.x) * grip_frac, (mins.y + maxs.y) * 0.5, (mins.z + maxs.z) * 0.5))
    obj.data.transform(mathutils.Matrix.Translation(-grip))
    decimate(obj, target_tris)
    shrink_textures()
    out = os.path.join(OUT_DIR, f"{name}.glb")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True, export_image_format="JPEG")
    return {
        "tris_before": before, "tris_after": len(obj.data.polygons), "verts_after": len(obj.data.vertices),
        "length_m": round(maxs.x - mins.x, 3),
        "materials": len(obj.data.materials),
        "muzzle_offset_cm": [round((maxs.x - grip.x) * 100, 1), 0.0, round(((maxs.z + mins.z) * 0.5 - grip.z) * 100, 1)],
        "grip_offset_cm": [0.0, 0.0, 0.0],
        "bytes": os.path.getsize(out),
    }


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    manifest = {}
    for name, (src, target, length, grip) in WEAPONS.items():
        manifest[name] = process(name, src, target, length, grip)
        print(f"WEAPON {name} {manifest[name]}")
    with open(os.path.join(OUT_DIR, "weapons_manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print("WEAPONS_OK")


main()
