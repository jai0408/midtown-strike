"""Swaps Cedar Lodge's bushes and ferns for free Quixel Megascans plants from Fab, and adds forest-floor props.

The Megascans assets are added to the project by the owner through the Fab panel (Window > Fab, Medium quality)
and live in /Game/Fab/Megascans, which is gitignored (the Fab licence forbids redistributing raw assets).
When they are missing the map build keeps the game's original bush and fern meshes.

Placement stays data-driven: every bush/fern position from lodge_data.json picks one Megascans variant by a
deterministic hash, scaled so that variant's own height matches the original model's height.
"""
import math
import os

import unreal
import ue_common as uc

FAB_PLANTS = "/Game/Fab/Megascans/Plants"
FAB_3D = "/Game/Fab/Megascans/3D"

# game model -> Megascans asset folder under FAB_PLANTS
PLANT_SWAPS = {
    "bush0": "Downy_Willow_wknlfiuqx",
    "bush1": "Downy_Willow_wknlfiuqx",
    "fern0": "Lady_Fern_wdvlditia",
    "fern1": "Bracken_Fern_seEoW",
}
GROUND_COVER_FOLDERS = ("Bilberry_wmqlahuqx", "Grass_Clumps_rbdoo", "Wild_Grass_vlkhcbxia")
STUMP_FOLDER = "Nordic_Forest_Tree_Trunk_Spruce_Large_xeticd0ga"

SCALE_MIN, SCALE_MAX = 0.6, 2.6
CLASS_BOOST = {"bush": 1.0, "fern": 1.1}   # airy scanned plants need more volume than the game's solid blobs
# Each original plant becomes a small cluster: (offset as a fraction of the original radius, scale factor, yaw offset)
CLUSTER = {
    "bush": ((0.0, 1.0, 0.0), (0.35, 0.82, 120.0)),
    "fern": ((0.0, 1.0, 0.0), (0.4, 0.85, 140.0)),
}
GROUND_COVER_PER_PLANT = 3
GROUND_COVER_RING = (0.6, 1.4)        # fraction of the original plant radius
GROUND_COVER_HEIGHT_CM = (30.0, 55.0)   # each clump is scaled to a height in this range
GROUND_COVER_SCALE_LIMITS = (0.5, 3.0)
GROUND_COVER_SINK_CM = 1.5
STUMP_COUNT = 20
STUMP_OFFSET_M = 2.6
STUMP_SINK_CM = 15.0
STUMP_HOST_MODEL = "spruce0"
STUMP_COLLIDER_MARGIN_M = 1.5

# Tuned for 60 fps on an M2 (GPU 17.2 ms at bush 6500/8500, fern 3500/5000, bilberry 2800/4000).
CULL_CM = {"bush": (5000, 6500), "fern": (2800, 3800)}
GROUND_COVER_CULL_CM = (1800, 2600)
SHADOW_CLASSES = frozenset({"bush"})  # willow shadows cost ~0.6 ms GPU on an M2; ferns and bilberry stay unshadowed
# Cost is masked-leaf overdraw near the camera, not draw calls (A/B vs a no-Megascans build: +1.6 ms GPU).
# Downy Willow VarA/D/E are 10-20x heavier meshes than the rest, so keep the lightest variants.
MAX_PLANT_VARIANTS = 6
MAX_GROUND_VARIANTS = 3          # per ground-cover species
PLANT_MIN_LOD = 1                 # skip LOD0; never forced onto the last LOD, which is a billboard card
WPO_DISABLE_DISTANCE_CM = 1200    # wind (world position offset) only near the camera
STUMP_CULL_CM = (9000, 12000)


def _hash01(*vals):
    """Deterministic 0..1 hash of a few numbers (stable across builds, unlike Python's hash())."""
    h = 2166136261
    for v in vals:
        for ch in f"{v:.3f}":
            h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h / 0xFFFFFFFF


def _list_meshes(folder):
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    meshes = []
    for ad in reg.get_assets_by_path(folder, recursive=True):
        if str(ad.asset_class_path.asset_name) != "StaticMesh":
            continue
        sm = unreal.EditorAssetLibrary.load_asset(f"{ad.package_name}.{ad.asset_name}")
        if sm is not None:
            meshes.append(sm)
    return sorted(meshes, key=lambda m: m.get_name())


def _mesh_height_cm(sm):
    return max(1.0, sm.get_bounds().box_extent.z * 2.0)


def load_megascans_set():
    """Returns {"plants": {model: [meshes]}, "ground": [meshes], "stump": mesh|None}, or None if Fab content is missing."""
    if os.environ.get("CEDAR_NO_MEGASCANS"):
        unreal.log_warning("CEDAR: CEDAR_NO_MEGASCANS set; keeping original foliage.")
        return None
    plants = {}
    for model, folder in PLANT_SWAPS.items():
        meshes = _list_meshes(f"{FAB_PLANTS}/{folder}")
        if not meshes:
            unreal.log_warning(f"CEDAR: Megascans '{folder}' not found; keeping original foliage (add it via Window > Fab).")
            return None
        plants[model] = _pick_variants(meshes, MAX_PLANT_VARIANTS)
    stumps = _list_meshes(f"{FAB_3D}/{STUMP_FOLDER}")
    stump = stumps[0] if stumps else None
    if stump is not None:
        _disable_nanite(stump)
    ground = [m for folder in GROUND_COVER_FOLDERS for m in _pick_variants(_list_meshes(f"{FAB_PLANTS}/{folder}"), MAX_GROUND_VARIANTS)]
    used = [m for meshes in plants.values() for m in meshes] + ground + ([stump] if stump else [])
    _ensure_instanced_usage(used)
    return {"plants": plants, "ground": ground, "stump": stump}


def _ensure_instanced_usage(meshes):
    """Flags the Megascans parent materials for instanced static meshes.

    Quixel's M_MS_Foliage / M_MS_Billboard ship without this usage flag. The editor patches it on the fly, but a
    cooked game cannot, so every HISM plant rendered with Unreal's grey default material in the packaged build.
    """
    lib = unreal.MaterialEditingLibrary
    usage = unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES
    fixed = []
    for sm in meshes:
        for slot in sm.get_editor_property("static_materials"):
            mi = slot.get_editor_property("material_interface")
            base = mi.get_base_material() if mi is not None else None
            if base is None or lib.has_material_usage(base, usage):
                continue
            lib.set_material_usage(base, usage)
            if not unreal.EditorAssetLibrary.save_asset(base.get_path_name(), only_if_is_dirty=False):
                raise RuntimeError(f"Could not save {base.get_path_name()} after setting its instanced-mesh usage")
            fixed.append(base.get_name())
    if fixed:
        unreal.log_warning(f"CEDAR: set InstancedStaticMeshes usage on {sorted(set(fixed))}")


def _pick_variants(meshes, limit):
    """Keeps the `limit` lightest variants (fewest LOD0 vertices), in name order for stable builds."""
    keep = sorted(meshes, key=lambda m: m.get_num_vertices(0))[:limit]
    return sorted(keep, key=lambda m: m.get_name())


def _tune_plant_hism(hism, sm):
    """Skips LOD0 (but never forces the billboard LOD) and limits wind animation to nearby instances."""
    min_lod = max(0, min(PLANT_MIN_LOD, sm.get_num_lods() - 2))
    if min_lod > 0:
        hism.set_editor_property("override_min_lod", True)
        hism.set_editor_property("min_lod", min_lod)
    hism.set_editor_property("world_position_offset_disable_distance", WPO_DISABLE_DISTANCE_CM)


def _disable_nanite(sm):
    """The project renders with r.Nanite=0; a Nanite-only mesh would draw its coarse fallback, so use the full mesh."""
    settings = sm.get_editor_property("nanite_settings")
    if not settings.get_editor_property("enabled"):
        return
    settings.set_editor_property("enabled", False)
    sm.set_editor_property("nanite_settings", settings)
    unreal.EditorAssetLibrary.save_asset(sm.get_path_name(), only_if_is_dirty=False)


def _instance_transform(x, y, z, yaw_deg, scale, sink_cm=0.0):
    pos = uc.game_to_ue_pos(x, y, z)
    pos = unreal.Vector(pos.x, pos.y, pos.z - sink_cm)
    return unreal.Transform(pos, unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw_deg), unreal.Vector(scale, scale, scale))


def _plant_instances(items, meshes, target_h_m, radius_m, cls, height_dict):
    """Buckets lodge_data plant items by chosen variant -> {mesh_index: [Transform]}.

    Each item becomes a CLUSTER of variants, each scaled so its own height matches the original model's height.
    """
    heights = [_mesh_height_cm(m) for m in meshes]
    boost = CLASS_BOOST.get(cls, 1.0)
    buckets = {}
    for it in items:
        base_yaw = uc.game_to_ue_yaw_deg(it["rotY"])
        for k, (offset_frac, scale_k, yaw_off) in enumerate(CLUSTER.get(cls, ((0.0, 1.0, 0.0),))):
            idx = int(_hash01(it["x"], it["z"], 1 + k) * len(meshes)) % len(meshes)
            ang = _hash01(it["x"], it["z"], 100 + k) * 2.0 * math.pi
            dist = offset_frac * radius_m * it["sx"]
            x, z = it["x"] + math.cos(ang) * dist, it["z"] + math.sin(ang) * dist
            y = it["y"] if dist == 0.0 else uc.sample_height(height_dict, x, z)
            ratio = target_h_m * 100.0 / heights[idx]
            scale = max(SCALE_MIN, min(SCALE_MAX, ratio * it["sy"] * boost * scale_k))
            buckets.setdefault(idx, []).append(_instance_transform(x, y, z, base_yaw + yaw_off, scale))
    return buckets


def _ground_cover_instances(items, fol_manifest, height_dict, meshes):
    n_meshes = len(meshes)
    heights = [_mesh_height_cm(m) for m in meshes]
    buckets = {}
    for it in items:
        radius = fol_manifest[it["model"]]["r"] * it["sx"]
        for k in range(GROUND_COVER_PER_PLANT):
            ang = _hash01(it["x"], it["z"], 10 + k) * 2.0 * math.pi
            dist = radius * (GROUND_COVER_RING[0] + _hash01(it["x"], it["z"], 20 + k) * (GROUND_COVER_RING[1] - GROUND_COVER_RING[0]))
            gx, gz = it["x"] + math.cos(ang) * dist, it["z"] + math.sin(ang) * dist
            gy = uc.sample_height(height_dict, gx, gz)
            idx = int(_hash01(gx, gz, 40) * n_meshes) % n_meshes
            target_cm = GROUND_COVER_HEIGHT_CM[0] + _hash01(gx, gz, 30) * (GROUND_COVER_HEIGHT_CM[1] - GROUND_COVER_HEIGHT_CM[0])
            scale = max(GROUND_COVER_SCALE_LIMITS[0], min(GROUND_COVER_SCALE_LIMITS[1], target_cm / heights[idx]))
            buckets.setdefault(idx, []).append(_instance_transform(gx, gy, gz, _hash01(gx, gz, 50) * 360.0, scale, GROUND_COVER_SINK_CM))
    return buckets


def _near_collider(x, z, colliders, margin):
    """True if (x, z) is within `margin` metres of any collider box [x0, y0, z0, x1, y1, z1, ...]."""
    return any(c[0] - margin <= x <= c[3] + margin and c[2] - margin <= z <= c[5] + margin for c in colliders)


def _stump_instances(trees, height_dict, colliders):
    hosts = sorted((t for t in trees if t["model"] == STUMP_HOST_MODEL), key=lambda t: _hash01(t["x"], t["z"], 60))
    out = []
    for t in hosts:
        if len(out) >= STUMP_COUNT:
            break
        ang = _hash01(t["x"], t["z"], 70) * 2.0 * math.pi
        sx, sz = t["x"] + math.cos(ang) * STUMP_OFFSET_M, t["z"] + math.sin(ang) * STUMP_OFFSET_M
        if _near_collider(sx, sz, colliders, STUMP_COLLIDER_MARGIN_M):
            continue
        sy = uc.sample_height(height_dict, sx, sz)
        scale = 0.8 + _hash01(sx, sz, 80) * 0.4
        out.append(_instance_transform(sx, sy, sz, _hash01(sx, sz, 90) * 360.0, scale, STUMP_SINK_CM))
    return out


def spawn_megascans(lodge_data, fol_manifest, mega, new_hism):
    """Spawns Megascans HISMs. new_hism(label, mesh, cast_shadow, cull_cm, collide) -> HISM component.

    Returns (hism_count, instance_count).
    """
    bushes = lodge_data["foliage"]["bushes"]
    n_hism = n_inst = 0
    for model, meshes in mega["plants"].items():
        items = [b for b in bushes if b["model"] == model]
        info = fol_manifest[model]
        cls = info["cls"]
        buckets = _plant_instances(items, meshes, info["h"], info["r"], cls, lodge_data["height"])
        for idx, tfs in sorted(buckets.items()):
            hism = new_hism(f"MS_{model}_{meshes[idx].get_name()}", meshes[idx], cls in SHADOW_CLASSES, CULL_CM.get(cls, CULL_CM["fern"]), False)
            _tune_plant_hism(hism, meshes[idx])
            for tf in tfs:
                hism.add_instance(tf, True)
            n_hism += 1
            n_inst += len(tfs)

    swapped = [b for b in bushes if b["model"] in mega["plants"]]
    if mega["ground"]:
        for idx, tfs in sorted(_ground_cover_instances(swapped, fol_manifest, lodge_data["height"], mega["ground"]).items()):
            hism = new_hism(f"MS_ground_{mega['ground'][idx].get_name()}", mega["ground"][idx], False, GROUND_COVER_CULL_CM, False)
            _tune_plant_hism(hism, mega["ground"][idx])
            for tf in tfs:
                hism.add_instance(tf, True)
            n_hism += 1
            n_inst += len(tfs)

    if mega["stump"] is not None:
        tfs = _stump_instances(lodge_data["foliage"]["trees"], lodge_data["height"], lodge_data["colliders"])
        hism = new_hism("MS_spruce_stumps", mega["stump"], True, STUMP_CULL_CM, True)
        for tf in tfs:
            hism.add_instance(tf, True)
        n_hism += 1
        n_inst += len(tfs)

    unreal.log_warning(f"CEDAR: megascans hisms={n_hism} instances={n_inst} swapped={sorted(mega['plants'])}")
    return n_hism, n_inst
