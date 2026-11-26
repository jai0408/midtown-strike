"""Phase 1 NullRHI builder for /Game/Maps/L_CedarLodge."""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import unreal
import ue_common as uc
import ue_materials as um

SCENERY_DIR = "/Game/CedarLodge/Scenery"
FOLIAGE_DIR = "/Game/CedarLodge/Foliage"


def _index_static_meshes(root_path):
    out = {}
    for apath in unreal.EditorAssetLibrary.list_assets(root_path, recursive=True, include_folder=False):
        obj = unreal.EditorAssetLibrary.load_asset(apath)
        if isinstance(obj, unreal.StaticMesh):
            name = obj.get_name()
            out[name] = obj
            if name.startswith("SM_"):
                out[name[3:]] = obj
    return out


def _find_mesh(mesh_map, name):
    if name in mesh_map:
        return mesh_map[name]
    low = name.lower()
    for k, v in mesh_map.items():
        if k.lower() == low or k.lower().endswith("_" + low):
            return v
    return None


def _setup_scenery_meshes(scenery_manifest, mat_insts):
    mesh_map = _index_static_meshes(SCENERY_DIR)
    sm_sub = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    sm_lib = sm_sub if sm_sub is not None else unreal.EditorStaticMeshLibrary

    def _has_vc(mesh):
        # The editor subsystem is not available in -run=pythonscript commandlets; fall back to the static library.
        if sm_sub is not None:
            return sm_sub.has_vertex_colors(mesh)
        try:
            return unreal.EditorStaticMeshLibrary.has_vertex_colors(mesh)
        except Exception as exc:
            unreal.log_warning(f"CEDAR: vertex colour check unavailable ({exc}); assuming present")
            return True

    resolved = {}
    vc_count = 0
    car_vc = False
    col_ok = 0
    solid_total = 0
    for entry in scenery_manifest["meshes"]:
        sm = _find_mesh(mesh_map, entry["name"])
        if sm is None:
            raise RuntimeError(f"Missing imported scenery StaticMesh for chunk '{entry['name']}'")
        if _has_vc(sm):
            vc_count += 1
        if entry["name"] == "carpaint_parking":
            car_vc = _has_vc(sm)
        mi = mat_insts[entry["material"]]
        sm.set_material(0, mi)
        if entry["material"] not in ("litter", "glow"):
            solid_total += 1
            bs = sm.get_editor_property("body_setup")
            if bs is not None:
                bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
                bs.set_editor_property("double_sided_geometry", True)
                bs.set_editor_property("never_needs_cooked_collision_data", False)
                bs.modify()
            n_sec = max(1, sm.get_num_sections(0))
            for sec in range(n_sec):
                sm_lib.enable_section_collision(sm, True, 0, sec)
            sm_lib.set_allow_cpu_access(sm, True)
            cflag = sm_lib.get_collision_complexity(sm)
            if cflag == unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE:
                col_ok += 1
            else:
                unreal.log_warning(f"CEDAR: collision complexity mismatch on {entry['name']}: {cflag}")
        sm.modify()
        unreal.EditorAssetLibrary.save_loaded_asset(sm, only_if_is_dirty=False)
        resolved[entry["name"]] = sm
    unreal.log_warning(f"CEDAR: vertex_colors_check with_vc={vc_count}/{len(resolved)} carpaint_parking={car_vc}")
    unreal.log_warning(f"CEDAR: collision_setup ok={col_ok}/{solid_total}")
    return resolved


def _setup_foliage_meshes(fol_manifest, mat_insts):
    mesh_map = _index_static_meshes(FOLIAGE_DIR)
    resolved = {}
    for mname, info in fol_manifest.items():
        sm = _find_mesh(mesh_map, mname)
        if sm is None:
            raise RuntimeError(f"Missing imported foliage StaticMesh for '{mname}'")
        for idx, slot_mat in enumerate(info["slots"]):
            sm.set_material(idx, mat_insts[slot_mat])
        sm.modify()
        unreal.EditorAssetLibrary.save_asset(sm.get_path_name(), only_if_is_dirty=False)
        resolved[mname] = sm
    return resolved


def _spawn_scenery(actor_sub, scenery_manifest, scenery_meshes):
    for entry in scenery_manifest["meshes"]:
        sm = scenery_meshes[entry["name"]]
        cx, cy, cz = entry["center_game"]
        act = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, uc.game_to_ue_pos(cx, cy, cz), unreal.Rotator(0.0, 0.0, 0.0))
        act.set_actor_label(entry["name"])
        act.set_folder_path(f"Scenery/{entry['zone']}")
        smc = act.static_mesh_component
        smc.set_mobility(unreal.ComponentMobility.STATIC)
        smc.set_static_mesh(sm)
        smc.set_cast_shadow(bool(entry["castShadow"]))
        if entry["material"] in ("litter", "glow"):
            smc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            smc.set_collision_profile_name("NoCollision")
        else:
            smc.set_collision_enabled(unreal.CollisionEnabled.QUERY_AND_PHYSICS)
            smc.set_collision_profile_name("BlockAll")
        if entry["material"] == "litter":
            smc.set_editor_property("ld_max_draw_distance", 6000.0)
    return len(scenery_manifest["meshes"])


def _spawn_foliage(actor_sub, lodge_data, fol_meshes):
    grouped = {}
    for item in lodge_data["foliage"]["trees"] + lodge_data["foliage"]["bushes"]:
        grouped.setdefault(item["model"], []).append(item)
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    total = 0
    for mname, items in sorted(grouped.items()):
        sm = fol_meshes.get(mname)
        if sm is None:
            continue
        cls = items[0]["cls"]
        act = actor_sub.spawn_actor_from_class(unreal.Actor, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
        act.set_actor_label(f"HISM_{mname}")
        act.set_folder_path("Foliage")
        if act.root_component is None:
            # Prime DefaultSceneRoot with a Movable SceneComponent first so we can mark it STATIC before attaching HISM.
            h0 = sds.k2_gather_subobject_data_for_instance(act)
            sp_params = unreal.AddNewSubobjectParams()
            sp_params.set_editor_property("parent_handle", h0[0])
            sp_params.set_editor_property("new_class", unreal.SceneComponent)
            sds.add_new_subobject(sp_params)
        if act.root_component is not None:
            act.root_component.set_mobility(unreal.ComponentMobility.STATIC)
        handles = sds.k2_gather_subobject_data_for_instance(act)
        params = unreal.AddNewSubobjectParams()
        params.set_editor_property("parent_handle", handles[0])
        params.set_editor_property("new_class", unreal.HierarchicalInstancedStaticMeshComponent)
        sub_handle, fail_reason = sds.add_new_subobject(params)
        data = unreal.SubobjectDataBlueprintFunctionLibrary.get_data(sub_handle)
        hism = unreal.SubobjectDataBlueprintFunctionLibrary.get_associated_object(data)
        if hism is None:
            raise RuntimeError(f"HISM attach failed for {mname}: {fail_reason}")
        parent = hism.get_attach_parent()
        if parent is not None:
            parent.set_mobility(unreal.ComponentMobility.STATIC)
        hism.set_mobility(unreal.ComponentMobility.STATIC)
        hism.set_static_mesh(sm)
        hism.set_cast_shadow(cls == "tree")
        hism.set_editor_property("cast_contact_shadow", False)
        hism.set_editor_property("cast_shadow_as_two_sided", False)
        if cls == "tree":
            hism.set_cull_distances(14000, 19000)
        else:
            hism.set_cull_distances(3200, 4800)
        for it in items:
            pos = uc.game_to_ue_pos(it["x"], it["y"], it["z"])
            rot = unreal.Rotator(pitch=0.0, yaw=uc.game_to_ue_yaw_deg(it["rotY"]), roll=0.0)
            scl = uc.game_to_ue_scale(it["sx"], it["sy"], it["sz"])
            hism.add_instance(unreal.Transform(pos, rot, scl), True)
        total += len(items)
    return len(grouped), total


def _spawn_water(actor_sub, water_cfg, water_mi):
    plane_mesh = unreal.EditorAssetLibrary.load_asset("/Engine/BasicShapes/Plane")
    wy = float(water_cfg["y"])
    x0, z0 = float(water_cfg["x0"]), float(water_cfg["z0"])
    x1, z1 = float(water_cfg["x1"]), float(water_cfg["z1"])
    cx, cz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
    act = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, uc.game_to_ue_pos(cx, wy, cz), unreal.Rotator(0, 0, 0))
    act.set_actor_label("LakeWater")
    act.set_folder_path("Environment")
    act.set_actor_scale3d(uc.game_to_ue_scale(abs(x1 - x0), 1.0, abs(z1 - z0)))
    smc = act.static_mesh_component
    smc.set_mobility(unreal.ComponentMobility.STATIC)
    smc.set_static_mesh(plane_mesh)
    smc.set_material(0, water_mi)
    smc.set_cast_shadow(False)
    smc.set_collision_profile_name("NoCollision")


def _spawn_atmosphere(actor_sub, sun_dir):
    sun_rot = uc.game_to_ue_look_rotator(sun_dir, [0.0, 0.0, 0.0])
    sun = actor_sub.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 2000), sun_rot)
    sun.set_actor_label("SunLight")
    sun.set_folder_path("Lighting")
    dl = sun.light_component
    dl.set_mobility(unreal.ComponentMobility.MOVABLE)
    dl.set_intensity(4500.0)
    dl.set_indirect_lighting_intensity(2.5)
    dl.set_light_color(unreal.LinearColor(1.0, 0.93, 0.82, 1.0))
    dl.set_atmosphere_sun_light(True)

    sky_atm = actor_sub.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    sky_atm.set_folder_path("Lighting")
    sac = sky_atm.sky_atmosphere_component
    sac.set_editor_property("mie_scattering_scale", 0.009)
    sac.set_editor_property("rayleigh_scattering_scale", 0.0331)
    sac.set_editor_property("sky_luminance_factor", unreal.LinearColor(1.2, 1.3, 1.45, 1.0))

    sky_light = actor_sub.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 1500), unreal.Rotator(0, 0, 0))
    sky_light.set_folder_path("Lighting")
    slc = sky_light.light_component
    slc.set_mobility(unreal.ComponentMobility.MOVABLE)
    slc.set_editor_property("real_time_capture", True)
    slc.set_editor_property("lower_hemisphere_is_black", False)
    slc.set_lower_hemisphere_color(unreal.LinearColor(0.28, 0.32, 0.22, 1.0))
    slc.set_intensity(2.6)
    slc.recapture_sky()

    fog = actor_sub.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    fog.set_folder_path("Lighting")
    fc = fog.component
    fc.set_editor_property("enable_volumetric_fog", False)
    fc.set_fog_density(0.0055)
    fc.set_fog_height_falloff(0.07)
    fc.set_start_distance(2800.0)
    fc.set_fog_max_opacity(0.55)
    fc.set_fog_inscattering_color(unreal.LinearColor(0.46, 0.62, 0.86, 1.0))
    fc.set_directional_inscattering_color(unreal.LinearColor(0.95, 0.88, 0.74, 1.0))

    ppv = actor_sub.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    ppv.set_actor_label("PPV_CedarLodge")
    ppv.set_folder_path("Lighting")
    ppv.set_editor_property("unbound", True)
    s = ppv.settings
    s.set_editor_property("override_auto_exposure_method", True)
    s.set_editor_property("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM)
    s.set_editor_property("override_auto_exposure_min_brightness", True)
    s.set_editor_property("auto_exposure_min_brightness", 8.2)
    s.set_editor_property("override_auto_exposure_max_brightness", True)
    s.set_editor_property("auto_exposure_max_brightness", 11.5)
    s.set_editor_property("override_auto_exposure_bias", True)
    s.set_editor_property("auto_exposure_bias", 0.35)
    ppv.set_editor_property("settings", s)

    pts = [(0.0, 2.6, 0.0, 5500.0), (-6.0, 2.6, 0.0, 4500.0), (6.0, 2.6, -2.0, 4500.0), (0.0, 5.2, -3.5, 4000.0), (8.0, 4.6, 0.0, 3000.0)]
    for idx, (x, y, z, inten) in enumerate(pts):
        pl = actor_sub.spawn_actor_from_class(unreal.PointLight, uc.game_to_ue_pos(x, y, z), unreal.Rotator(0, 0, 0))
        pl.set_actor_label(f"LodgeInteriorLight_{idx}")
        pl.set_folder_path("Lighting/Interior")
        plc = pl.light_component
        plc.set_intensity_units(unreal.LightUnits.LUMENS)
        plc.set_intensity(inten)
        plc.set_attenuation_radius(900.0)
        plc.set_light_color(unreal.LinearColor(1.0, 0.80, 0.54, 1.0))
        plc.set_cast_shadows(False)


def _spawn_gameplay_and_colliders(actor_sub, lodge_data):
    ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    world = ue_sub.get_editor_world() if ue_sub is not None else unreal.EditorLevelLibrary.get_editor_world()
    ws = world.get_world_settings()
    gm_cls = unreal.EditorAssetLibrary.load_blueprint_class("/Game/ThirdPerson/Blueprints/BP_ThirdPersonGameMode")
    if gm_cls is None:
        raise RuntimeError("Missing /Game/ThirdPerson/Blueprints/BP_ThirdPersonGameMode")
    ws.set_editor_property("default_game_mode", gm_cls)
    ws.set_editor_property("kill_z", -2500.0)

    sp = lodge_data["spawns"][0][0]
    px, pz = float(sp[0]), float(sp[1])
    gy = uc.sample_height(lodge_data["height"], px, pz)
    py = gy + 1.05
    clear = not any(
        c[0] <= px + 0.35 and c[3] >= px - 0.35 and c[2] <= pz + 0.35 and c[5] >= pz - 0.35 and c[1] <= py + 0.9 and c[4] >= py - 0.9
        for c in lodge_data["colliders"]
    )
    ps_pos = uc.game_to_ue_pos(px, py, pz)
    look_rot = uc.game_to_ue_look_rotator([px, py, pz], [0.0, py, 0.0])
    ps_rot = unreal.Rotator(pitch=-10.0, yaw=look_rot.yaw, roll=0.0)
    ps = actor_sub.spawn_actor_from_class(unreal.PlayerStart, ps_pos, ps_rot)
    ps.set_actor_label("TeamA_PlayerStart")
    ps.set_folder_path("Gameplay")
    unreal.log_warning(f"CEDAR: player_start pos_ue=({ps_pos.x:.1f},{ps_pos.y:.1f},{ps_pos.z:.1f}) rot_ue=({ps_rot.pitch:.1f},{ps_rot.yaw:.1f}) collider_clear={clear}")

    b_count = 0
    for idx, c in enumerate(lodge_data["colliders"]):
        x0, y0, z0, x1, y1, z1 = [float(v) for v in c[:6]]
        is_outer = (x1 <= -54.5 or x0 >= 54.5 or z1 <= -64.5 or z0 >= 64.5)
        is_shore = (abs((z0 + z1) * 0.5 + 49.9) < 1.2 and y0 < -5.0)
        if not (is_outer or is_shore):
            continue
        ctr, ext = uc.game_to_ue_box(x0, y0, z0, x1, y1, z1)
        tb = actor_sub.spawn_actor_from_class(unreal.TriggerBox, ctr, unreal.Rotator(0, 0, 0))
        tb.set_actor_label(f"BoundaryCol_{b_count}")
        tb.set_folder_path("Collisions")
        bc = tb.collision_component
        bc.set_box_extent(ext, True)
        bc.set_collision_profile_name("BlockAll")
        bc.set_hidden_in_game(True)
        b_count += 1
    return b_count


def _unpack_hit(hit):
    d = hit.to_dict() if hasattr(hit, "to_dict") else None
    if isinstance(d, dict) and "impact_point" in d:
        return bool(d.get("blocking_hit", True)), d.get("hit_actor"), d["impact_point"]
    t = hit.to_tuple()
    return bool(t[0]), t[9], t[5]

def _verify_ground_traces(world, lodge_data):
    sp = lodge_data["spawns"][0][0]
    px, pz = float(sp[0]), float(sp[1])
    hd = lodge_data["height"]
    spots = [
        ("spawn", px, uc.sample_height(hd, px, pz) + 3.0, pz),
        ("yard", 0.0, uc.sample_height(hd, 0.0, 25.0) + 3.0, 25.0),
        ("lodge_porch", 0.0, uc.sample_height(hd, 0.0, 7.5) + 2.2, 7.5),
        ("dock", -20.0, 2.0, -54.0),
    ]
    spawn_hit = False
    for name, gx, gy_top, gz in spots:
        start = uc.game_to_ue_pos(gx, gy_top, gz)
        end = uc.game_to_ue_pos(gx, -20.0, gz)
        hit = unreal.SystemLibrary.line_trace_single(
            world, start, end, unreal.TraceTypeQuery.ECC_VISIBILITY, False, [], unreal.DrawDebugTrace.NONE, True
        )
        if hit is None:
            unreal.log_warning(f"CEDAR: ground_trace {name} hit=NONE z=nan")
            continue
        blocking, actor, pt = _unpack_hit(hit)
        label = actor.get_actor_label() if actor is not None else "NONE"
        unreal.log_warning(f"CEDAR: ground_trace {name} hit={label} z={pt.z:.1f} blocking={blocking}")
        if name == "spawn" and blocking:
            spawn_hit = True
    if not spawn_hit:
        raise RuntimeError("Ground trace at spawn missed — scenery collision is missing or disabled")


def run():
    cal = uc.load_calibration(force=True)
    if not cal.get("probed"):
        unreal.log_warning("CEDAR: axis_calibration.json not yet probed; run ue_probe.py first for verified coordinates.")

    with open(os.path.join(uc.SOURCE_DIR, "lodge_data.json")) as f:
        lodge_data = json.load(f)
    with open(os.path.join(uc.SOURCE_DIR, "scenery_manifest.json")) as f:
        scenery_manifest = json.load(f)
    with open(os.path.join(uc.SOURCE_DIR, "foliage_manifest.json")) as f:
        fol_manifest = json.load(f)

    mat_insts = um.build_all_materials(scenery_manifest)

    for folder in (SCENERY_DIR, FOLIAGE_DIR):
        if unreal.EditorAssetLibrary.does_directory_exist(folder):
            unreal.EditorAssetLibrary.delete_directory(folder)

    uc.import_gltf(os.path.join(uc.SOURCE_DIR, "lodge_scenery.gltf"), SCENERY_DIR, combine_meshes=False)
    uc.import_gltf(os.path.join(uc.SOURCE_DIR, "lodge_foliage.gltf"), FOLIAGE_DIR, combine_meshes=False)

    scenery_meshes = _setup_scenery_meshes(scenery_manifest, mat_insts)
    fol_meshes = _setup_foliage_meshes(fol_manifest, mat_insts)

    lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if not lvl_sub.new_level(uc.MAP_PATH):
        lvl_sub.load_level("/Game/ThirdPerson/Lvl_ThirdPerson")
        if unreal.EditorAssetLibrary.does_asset_exist(uc.MAP_PATH):
            unreal.EditorAssetLibrary.delete_asset(uc.MAP_PATH)
        if not lvl_sub.new_level(uc.MAP_PATH):
            raise RuntimeError(f"Failed to create level {uc.MAP_PATH}")

    n_scenery = _spawn_scenery(actor_sub, scenery_manifest, scenery_meshes)
    n_hism, n_inst = _spawn_foliage(actor_sub, lodge_data, fol_meshes)
    _spawn_water(actor_sub, lodge_data["water"], mat_insts["water"])
    _spawn_atmosphere(actor_sub, lodge_data["sun"]["dir"])
    n_cols = _spawn_gameplay_and_colliders(actor_sub, lodge_data)

    ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    world = ue_sub.get_editor_world() if ue_sub is not None else unreal.EditorLevelLibrary.get_editor_world()
    _verify_ground_traces(world, lodge_data)

    unreal.EditorAssetLibrary.save_directory("/Game/CedarLodge", only_if_is_dirty=False, recursive=True)
    lvl_sub.save_current_level()
    unreal.log_warning(f"BUILD_OK map={uc.MAP_PATH} scenery={n_scenery} hisms={n_hism} instances={n_inst} boundary_cols={n_cols}")


if __name__ == "__main__":
    run()
