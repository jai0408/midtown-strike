"""Shared paths, axis-calibration transforms, cameras, and UE 5.8 import helpers."""
import json
import math
import os
import struct
import base64

import unreal

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE_DIR = os.path.join(PROJECT_DIR, "SourceAssets")
TEX_DIR = os.path.join(SOURCE_DIR, "textures")
CALIBRATION_PATH = os.path.join(SOURCE_DIR, "axis_calibration.json")
MAP_PATH = "/Game/Maps/L_CedarLodge"
DEFAULT_CAL = {"matrix": [[1, 0, 0], [0, 0, 1], [0, 1, 0]], "scale": 100.0, "probed": False}

_CAL_CACHE = None


def load_calibration(force=False):
    global _CAL_CACHE
    if _CAL_CACHE is not None and not force:
        return _CAL_CACHE
    if os.path.exists(CALIBRATION_PATH):
        with open(CALIBRATION_PATH, "r") as f:
            _CAL_CACHE = json.load(f)
    else:
        unreal.log_warning("CEDAR: axis_calibration.json missing; using default fallback mapping.")
        _CAL_CACHE = dict(DEFAULT_CAL)
    return _CAL_CACHE


def save_calibration(cal):
    global _CAL_CACHE
    with open(CALIBRATION_PATH, "w") as f:
        json.dump(cal, f, indent=2)
    _CAL_CACHE = cal


def game_to_ue_vec(x, y, z, scale=None):
    cal = load_calibration()
    m = cal["matrix"]
    s = cal["scale"] if scale is None else scale
    return (
        (m[0][0] * x + m[0][1] * y + m[0][2] * z) * s,
        (m[1][0] * x + m[1][1] * y + m[1][2] * z) * s,
        (m[2][0] * x + m[2][1] * y + m[2][2] * z) * s,
    )


def game_to_ue_pos(x, y, z):
    ux, uy, uz = game_to_ue_vec(x, y, z)
    return unreal.Vector(ux, uy, uz)


def game_to_ue_dir(dx, dy, dz):
    ux, uy, uz = game_to_ue_vec(dx, dy, dz, 1.0)
    length = math.sqrt(ux * ux + uy * uy + uz * uz) or 1.0
    return unreal.Vector(ux / length, uy / length, uz / length)


def game_to_ue_scale(sx, sy, sz):
    m = load_calibration()["matrix"]
    ux = abs(m[0][0]) * sx + abs(m[0][1]) * sy + abs(m[0][2]) * sz
    uy = abs(m[1][0]) * sx + abs(m[1][1]) * sy + abs(m[1][2]) * sz
    uz = abs(m[2][0]) * sx + abs(m[2][1]) * sy + abs(m[2][2]) * sz
    return unreal.Vector(ux, uy, uz)


def game_to_ue_box(x0, y0, z0, x1, y1, z1):
    p0 = game_to_ue_vec(x0, y0, z0)
    p1 = game_to_ue_vec(x1, y1, z1)
    center = unreal.Vector((p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5, (p0[2] + p1[2]) * 0.5)
    half_ext = unreal.Vector(abs(p1[0] - p0[0]) * 0.5, abs(p1[1] - p0[1]) * 0.5, abs(p1[2] - p0[2]) * 0.5)
    return center, half_ext


def game_to_ue_yaw_deg(rot_y_rad):
    v0 = game_to_ue_vec(1.0, 0.0, 0.0, 1.0)
    v1 = game_to_ue_vec(math.cos(rot_y_rad), 0.0, -math.sin(rot_y_rad), 1.0)
    return math.degrees(math.atan2(v1[1], v1[0]) - math.atan2(v0[1], v0[0]))


def game_to_ue_look_rotator(eye_game, target_game):
    d = game_to_ue_dir(target_game[0] - eye_game[0], target_game[1] - eye_game[1], target_game[2] - eye_game[2])
    yaw = math.degrees(math.atan2(d.y, d.x))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, d.z))))
    return unreal.Rotator(pitch=pitch, yaw=yaw, roll=0.0)


def sample_height(height_dict, x, z):
    n = height_dict["n"]
    raw = base64.b64decode(height_dict["data"])
    vals = struct.unpack(f"<{n * n}f", raw)
    inv = (n - 1) / height_dict["size"]
    fx = max(0.0, min(n - 1.001, (x - height_dict["x0"]) * inv))
    fz = max(0.0, min(n - 1.001, (z - height_dict["z0"]) * inv))
    i = int(fx)
    j = int(fz)
    u = fx - i
    v = fz - j
    k = j * n + i
    a = vals[k] * (1.0 - u) + vals[k + 1] * u
    b = vals[k + n] * (1.0 - u) + vals[k + n + 1] * u
    return a * (1.0 - v) + b * v


PICKUP_GAME_POS = (-8.0, 52.5)  # vehicle(-8, 52.5, 15deg, "pickup") in build_lodge.py
PICKUP_VIEW_ANGLES_DEG = (60.0, 150.0, 240.0, 330.0)
PICKUP_VIEW_DIST_M = 5.0


def get_pickup_cameras():
    """Close-up orbit of the parked pickup, for checking vehicle materials (CAPTURE_SET=pickup)."""
    hfov = 60.0
    px, pz = PICKUP_GAME_POS
    cams = []
    for deg in PICKUP_VIEW_ANGLES_DEG:
        a = math.radians(deg)
        eye = [px + math.cos(a) * PICKUP_VIEW_DIST_M, 2.6, pz + math.sin(a) * PICKUP_VIEW_DIST_M]
        cams.append({"name": f"pickup_{int(deg)}", "eye_game": eye, "target_game": [px, 1.2, pz], "hfov": hfov})
    return cams


PLANT_VIEW_MODELS = ("bush0", "fern0", "fern1")
PLANT_VIEW_DIST_M = 2.2
PLANT_VIEW_EYE_H_M = 1.3


def get_plant_cameras(lodge_data):
    """Close-ups of the bush/fern nearest the first spawn, for checking foliage materials (CAPTURE_SET=plants)."""
    sx, sz = (float(v) for v in lodge_data["spawns"][0][0][:2])
    cams = []
    for model in PLANT_VIEW_MODELS:
        items = [b for b in lodge_data["foliage"]["bushes"] if b["model"] == model]
        if not items:
            continue
        p = min(items, key=lambda b: (b["x"] - sx) ** 2 + (b["z"] - sz) ** 2)
        dx, dz = sx - p["x"], sz - p["z"]
        n = max(1e-3, math.hypot(dx, dz))
        eye = [p["x"] + dx / n * PLANT_VIEW_DIST_M, p["y"] + PLANT_VIEW_EYE_H_M, p["z"] + dz / n * PLANT_VIEW_DIST_M]
        cams.append({"name": f"plant_{model}", "eye_game": eye, "target_game": [p["x"], p["y"] + 0.3, p["z"]], "hfov": 60.0})
    return cams


SKY_VIEW_PITCH_DEG = (12.0, 35.0, 65.0)


def get_sky_cameras(lodge_data):
    """Views from the first spawn tilted up at the sky, for checking clouds (CAPTURE_SET=sky)."""
    sx, sz = (float(v) for v in lodge_data["spawns"][0][0][:2])
    eye_y = sample_height(lodge_data["height"], sx, sz) + 1.7
    cams = []
    for pitch in SKY_VIEW_PITCH_DEG:
        p = math.radians(pitch)
        target = [sx, eye_y + math.sin(p) * 20.0, sz - math.cos(p) * 20.0]
        cams.append({"name": f"sky_{int(pitch)}", "eye_game": [sx, eye_y, sz], "target_game": target, "hfov": 75.0})
    return cams


def get_sun_cameras(lodge_data):
    """Views from the first spawn and the yard centre facing the sun's azimuth through the trees, for checking
    light shafts and the fog's sun glow (CAPTURE_SET=sun)."""
    sd = lodge_data["sun"]["dir"]
    hl = math.hypot(sd[0], sd[2]) or 1.0
    hx, hz = sd[0] / hl, sd[2] / hl
    cams = []
    for name, (x, z) in (("sun_spawn", lodge_data["spawns"][0][0][:2]), ("sun_yard", (0.0, 30.0))):
        x, z = float(x), float(z)
        eye_y = sample_height(lodge_data["height"], x, z) + 1.7
        target = [x + hx * 20.0, eye_y + 6.0, z + hz * 20.0]
        cams.append({"name": name, "eye_game": [x, eye_y, z], "target_game": target, "hfov": 75.0})
    return cams


FLOOR_VIEWS = (   # name, eye (game x, z), look-at (game x, y, z): lake shore at z = -48, west forest floor
    ("shore_east", (12.0, -38.0), (26.0, -1.2, -49.0)),
    ("shore_west", (-18.0, -38.0), (-34.0, -1.2, -49.0)),
    ("forest_floor", (-50.0, 12.0), (-62.0, -0.5, 4.0)),
)


def get_floor_cameras(lodge_data):
    """Close views of the terrain shoreline and the forest floor under trees (CAPTURE_SET=floor)."""
    cams = []
    for name, (x, z), target in FLOOR_VIEWS:
        eye_y = sample_height(lodge_data["height"], x, z) + 1.7
        tgt = [target[0], sample_height(lodge_data["height"], target[0], target[2]) if name == "forest_floor" else target[1], target[2]]
        cams.append({"name": name, "eye_game": [x, eye_y, z], "target_game": tgt, "hfov": 75.0})
    return cams


def get_capture_cameras(lodge_data):
    """Exact 4 reference views from midtown-strike/tools/capture_views.mjs + src/game/player.js."""
    capture_set = os.environ.get("CAPTURE_SET", "").lower()
    if capture_set == "pickup":
        return get_pickup_cameras()
    if capture_set == "plants":
        return get_plant_cameras(lodge_data)
    if capture_set == "sky":
        return get_sky_cameras(lodge_data)
    if capture_set == "sun":
        return get_sun_cameras(lodge_data)
    if capture_set == "floor":
        return get_floor_cameras(lodge_data)
    sp = lodge_data["spawns"][0][0]
    px, pz = float(sp[0]), float(sp[1])
    hdict = lodge_data["height"]
    cam_y = sample_height(hdict, px, pz) + 1.6  # EYES[STAND] = 1.6
    hfov = 2.0 * math.degrees(math.atan(math.tan(math.radians(68.0 * 0.5)) * (16.0 / 9.0)))

    presets = [
        ("lodge_high_yard", "tpp", 0.0, -0.05),
        ("lodge_high_forest", "tpp", 2.2, -0.05),
        ("lodge_high_trail", "tpp", 4.0, -0.05),
        ("lodge_high_fpp", "fpp", 0.0, -0.05),
    ]
    cameras = []
    for name, mode, yaw, pitch in presets:
        cp = math.cos(pitch)
        dx = -math.sin(yaw) * cp
        dy = math.sin(pitch)
        dz = -math.cos(yaw) * cp
        if mode == "fpp":
            fwd = 0.1 + max(0.0, -pitch) * 0.3
            hx, hz = -math.sin(yaw), -math.cos(yaw)
            eye = [px + hx * fwd, cam_y + 0.03 - max(0.0, -pitch) * 0.06, pz + hz * fwd]
        else:
            rx, rz = math.cos(yaw), -math.sin(yaw)
            sx = px + rx * 0.75
            sy = cam_y + 0.1 + 0.45
            sz = pz + rz * 0.75
            eye = [sx - dx * 3.3, sy - dy * 3.3, sz - dz * 3.3]
            floor = sample_height(hdict, eye[0], eye[2]) + 0.22
            if eye[1] < floor:
                eye[1] = floor
        target = [eye[0] + dx * 20.0, eye[1] + dy * 20.0, eye[2] + dz * 20.0]
        cameras.append({"name": name, "eye_game": eye, "target_game": target, "hfov": hfov})
    cameras.append({"name": "lodge_dock_lake", "eye_game": [-19.5, 1.0, -49.0], "target_game": [-8.0, 0.2, -95.0], "hfov": hfov})
    cameras.append({"name": "lodge_interior", "eye_game": [5.5, 1.75, 2.2], "target_game": [-8.1, 1.5, -0.4], "hfov": hfov})
    return cameras


def import_gltf(source_file, dest_path, combine_meshes=False, import_materials=False, import_textures=False):
    im_mgr = unreal.InterchangeManager.get_interchange_manager_scripted()
    src_data = unreal.InterchangeManager.create_source_data(source_file)
    params = unreal.ImportAssetParameters()
    params.is_automated = True
    params.replace_existing = True

    used_override = False
    try:
        pipe = unreal.new_object(unreal.InterchangeGenericAssetsPipeline)
        cmp = pipe.get_editor_property("common_meshes_properties")
        cmp.set_editor_property("vertex_color_import_option", unreal.InterchangeVertexColorImportOption.IVCIO_REPLACE)
        mp = pipe.get_editor_property("mesh_pipeline")
        for prop, val in (
            ("combine_static_meshes", combine_meshes),
            ("build_nanite", False),
            ("collision", True),
            ("fallback_collision_type", unreal.InterchangeMeshCollision.NONE),
        ):
            try:
                mp.set_editor_property(prop, val)
            except Exception:
                pass
        matp = pipe.get_editor_property("material_pipeline")
        try:
            matp.set_editor_property("import_materials", import_materials)
        except Exception:
            pass
        try:
            tp = matp.get_editor_property("texture_pipeline")
            tp.set_editor_property("import_textures", import_textures)
        except Exception:
            pass
        params.override_pipelines = [unreal.SoftObjectPath(pipe.get_path_name())]
        used_override = True
    except Exception as exc:
        unreal.log_warning(f"CEDAR: Interchange pipeline config fallback ({exc})")

    ok = im_mgr.import_asset(dest_path, src_data, params)
    if not ok and used_override:
        unreal.log_warning(f"CEDAR: Interchange override_pipelines failed for {source_file}; retrying default pipeline.")
        plain_params = unreal.ImportAssetParameters()
        plain_params.is_automated = True
        plain_params.replace_existing = True
        ok = im_mgr.import_asset(dest_path, src_data, plain_params)
    im_mgr.wait_until_all_tasks_done(False)
    if not ok:
        unreal.log_warning(f"CEDAR: Interchange import_asset returned False for {source_file}; trying AssetTools.")
        task = unreal.AssetImportTask()
        task.filename = source_file
        task.destination_path = dest_path
        task.automated = True
        task.replace_existing = True
        task.save = True
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    assets = unreal.EditorAssetLibrary.list_assets(dest_path, recursive=True, include_folder=False)
    unreal.log_warning(f"CEDAR: imported {source_file} -> {dest_path} ({len(assets)} assets)")
    return assets


def import_texture(png_path, dest_path, asset_name, is_normal=False, is_linear=False):
    task = unreal.AssetImportTask()
    task.filename = png_path
    task.destination_path = dest_path
    task.destination_name = asset_name
    task.automated = True
    task.replace_existing = True
    task.save = True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    obj_path = f"{dest_path}/{asset_name}"
    tex = unreal.EditorAssetLibrary.load_asset(obj_path)
    if tex is None:
        raise RuntimeError(f"Failed to load imported texture: {obj_path}")
    if is_normal:
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("flip_green_channel", True)
    elif is_linear:
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
    else:
        tex.set_editor_property("srgb", True)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
    tex.modify()
    unreal.EditorAssetLibrary.save_asset(obj_path, only_if_is_dirty=False)
    return tex
