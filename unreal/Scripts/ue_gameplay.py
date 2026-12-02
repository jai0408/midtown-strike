"""Team Deathmatch setup for the generated map: map info actor, weapons, navigation, game mode.

ACedarMapInfo (C++, Source/CedarLodge/CedarMapInfo.h) carries everything the match needs from lodge_data.json
(team spawns, named patrol zones, cover points) plus the soldier and weapon assets; being placed in the level, all
of it is cooked into the phone build. Bots path on a navmesh that the engine builds at runtime inside the
NavMeshBoundsVolume placed here (RecastNavMesh RuntimeGeneration=Dynamic in Config/DefaultEngine.ini).
"""
import json
import os

import unreal
import ue_common as uc

WEAPON_DIR = "/Game/CedarLodge/Weapons"
WEAPON_ORDER = ("rifle", "pistol", "sniper", "knife")     # must match ECedarWeapon
ALPHA_MESH = "/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple"
BRAVO_MESH = "/Game/Characters/Mannequins/Meshes/SKM_Quinn_Simple"
SOLDIER_ANIM_BP = "/Game/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed"
TDM_GAME_MODE = "/Script/CedarLodge.CedarTDMGameMode"
NAV_HEIGHT_M = (-6.0, 30.0)        # covers the lakeshore up to the lodge loft
DEFAULT_BRUSH_CM = 200.0           # a spawned volume's default cube brush is 200 uu across


def _ground(lodge_data, x, z):
    return uc.sample_height(lodge_data["height"], x, z)


def _ue_point(lodge_data, x, z):
    return uc.game_to_ue_pos(x, _ground(lodge_data, x, z), z)


def _zone_centre(zone):
    return (zone["x0"] + zone["x1"]) * 0.5, (zone["z0"] + zone["z1"]) * 0.5


def _patrol_points(lodge_data):
    """Zone centres (named, used for radio callouts) plus hotspots tagged with the nearest zone."""
    points, names = [], []
    zones = lodge_data.get("zones", [])
    for zone in zones:
        cx, cz = _zone_centre(zone)
        points.append(_ue_point(lodge_data, cx, cz))
        names.append(unreal.Name(zone["name"]))
    for hx, hz in lodge_data.get("hotspots", []):
        near = min(zones, key=lambda zn: (_zone_centre(zn)[0] - hx) ** 2 + (_zone_centre(zn)[1] - hz) ** 2) if zones else None
        points.append(_ue_point(lodge_data, hx, hz))
        names.append(unreal.Name(near["name"] if near else "AREA"))
    return points, names


def _cover_points():
    path = os.path.join(uc.SOURCE_DIR, "cover_points.json")
    if not os.path.exists(path):
        unreal.log_warning("CEDAR: cover_points.json missing (run Scripts/make_cover_points.py); bots will fight without cover")
        return []
    with open(path) as f:
        raw = json.load(f)
    raw = raw.get("points", raw) if isinstance(raw, dict) else raw
    out = []
    for p in raw:
        cp = unreal.CedarCoverPoint()
        cp.set_editor_property("location", uc.game_to_ue_pos(p["x"], p["y"], p["z"]))
        cp.set_editor_property("normal", uc.game_to_ue_dir(p["nx"], 0.0, p["nz"]))
        cp.set_editor_property("standing", p.get("height_class", "stand") == "stand")
        cp.set_editor_property("zone", unreal.Name(str(p.get("zone") or "")))
        out.append(cp)
    return out


def _disable_nanite(sm):
    settings = sm.get_editor_property("nanite_settings")
    if settings.get_editor_property("enabled"):
        settings.set_editor_property("enabled", False)
        sm.set_editor_property("nanite_settings", settings)


def import_weapons():
    """Imports SourceAssets/weapons/*.glb (made by Scripts/decimate_weapons.py); returns meshes in ECedarWeapon order."""
    meshes = []
    for name in WEAPON_ORDER:
        src = os.path.join(uc.SOURCE_DIR, "weapons", f"{name}.glb")
        if not os.path.exists(src):
            unreal.log_warning(f"CEDAR: weapon {src} missing; soldiers carry no visible {name}")
            meshes.append(None)
            continue
        folder = f"{WEAPON_DIR}/{name}"
        uc.import_gltf(src, folder, combine_meshes=True, import_materials=True, import_textures=True)
        found = [a for a in unreal.EditorAssetLibrary.list_assets(folder, recursive=True)
                 if str(unreal.EditorAssetLibrary.find_asset_data(a).asset_class_path.asset_name) == "StaticMesh"]
        sm = unreal.EditorAssetLibrary.load_asset(found[0]) if found else None
        if sm is not None:
            _disable_nanite(sm)
            unreal.EditorAssetLibrary.save_asset(sm.get_path_name(), only_if_is_dirty=False)
        meshes.append(sm)
    return meshes


def _spawn_points(lodge_data, team_index):
    return [_ue_point(lodge_data, float(s[0]), float(s[1])) for s in lodge_data["spawns"][team_index]]


def spawn_map_info(actor_sub, lodge_data, weapon_meshes):
    info = actor_sub.spawn_actor_from_class(unreal.CedarMapInfo, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    info.set_actor_label("CedarMapInfo")
    info.set_folder_path("Gameplay")
    patrol, names = _patrol_points(lodge_data)
    cover = _cover_points()
    info.set_editor_property("alpha_spawns", _spawn_points(lodge_data, 0))
    info.set_editor_property("bravo_spawns", _spawn_points(lodge_data, 1))
    info.set_editor_property("patrol_points", patrol)
    info.set_editor_property("patrol_zone_names", names)
    info.set_editor_property("cover_points", cover)
    info.set_editor_property("alpha_mesh", unreal.EditorAssetLibrary.load_asset(ALPHA_MESH))
    info.set_editor_property("bravo_mesh", unreal.EditorAssetLibrary.load_asset(BRAVO_MESH))
    info.set_editor_property("soldier_anim_class", unreal.EditorAssetLibrary.load_blueprint_class(SOLDIER_ANIM_BP))
    info.set_editor_property("weapon_meshes", weapon_meshes)
    unreal.log_warning(f"CEDAR: map_info spawns={len(lodge_data['spawns'][0])}+{len(lodge_data['spawns'][1])} "
                       f"patrol={len(patrol)} cover={len(cover)} weapons={sum(1 for m in weapon_meshes if m)}")
    return info


def spawn_nav_bounds(actor_sub, lodge_data):
    b = lodge_data["bounds"]
    y0, y1 = NAV_HEIGHT_M
    center, half = uc.game_to_ue_box(b["x0"], y0, b["z0"], b["x1"], y1, b["z1"])
    vol = actor_sub.spawn_actor_from_class(unreal.NavMeshBoundsVolume, center, unreal.Rotator(0, 0, 0))
    vol.set_actor_label("NavBounds_Playable")
    vol.set_folder_path("Gameplay")
    vol.set_actor_scale3d(unreal.Vector(half.x * 2 / DEFAULT_BRUSH_CM, half.y * 2 / DEFAULT_BRUSH_CM, half.z * 2 / DEFAULT_BRUSH_CM))
    return vol


def set_tdm_game_mode(world):
    cls = unreal.load_class(None, TDM_GAME_MODE)
    if cls is None:
        raise RuntimeError(f"{TDM_GAME_MODE} not found: compile the C++ module first (Scripts/build_cpp.sh)")
    world.get_world_settings().set_editor_property("default_game_mode", cls)


def setup(actor_sub, world, lodge_data):
    weapons = import_weapons()
    spawn_map_info(actor_sub, lodge_data, weapons)
    spawn_nav_bounds(actor_sub, lodge_data)
    set_tdm_game_mode(world)
