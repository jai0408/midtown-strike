"""Water, atmosphere, bounded interior lighting/exposure, and far-shore trees for Cedar Lodge."""
import math
import unreal
import ue_common as uc

# Outdoor look (2026-11-27 "look better" pass): lift the near-black shade under the conifers, mild grade.
SKY_LIGHT_INTENSITY = 3.6                      # was 2.6, then 3.2 before the lower sun
SKY_LOWER_HEMISPHERE = (0.38, 0.42, 0.32)      # was (0.28, 0.32, 0.22): ground bounce under the canopy
GRADE_SATURATION = (1.06, 1.06, 1.06, 1.0)
GRADE_HIGHLIGHT_GAIN = (1.03, 1.00, 0.96, 1.0)  # warm sunlit highlights
GRADE_SHADOW_GAIN = (0.99, 1.00, 1.01, 1.0)     # near-neutral shade: the lower sun's sky fill is already blue
BLOOM_INTENSITY = 0.35
VIGNETTE_INTENSITY = 0.18
# /Engine/BasicShapes/Sphere is 100 cm across -> 1.6 km radius. It must stay just beyond the mountains (farthest
# corner ~1.15 km): at 30 km the sky atmosphere's aerial perspective hid the clouds completely.
CLOUD_DOME_SCALE = 3200.0
# Late-afternoon light (2026-11-28 bundle). UE-only: the three.js game keeps lodge_data's sun. 29 deg clears the
# south-west ridge (it peaks at ~24 deg along the sun azimuth). At 29 deg the conifers' long shadows still covered the
# yard and forest (captures 'bundle1' read gloomy blue); 36 deg still left most of the yard in cool shade ('bundle2').
# 40 deg keeps the warm colour and longer shadows than the original 46 deg without darkening the play spaces.
SUN_ELEVATION_DEG = 40.0
SUN_COLOR = (1.0, 0.88, 0.72)
OUTDOOR_EXPOSURE_MIN_EV = 7.8               # was 8.2: lets auto exposure lift the longer late-afternoon shade
MOBILE_CSM = {"distance_cm": 8000.0, "cascades": 3, "distribution": 3.5, "transition": 0.1, "bias": 0.35}
SHAFT_BLOOM = {"scale": 0.15, "threshold": 2.5, "max_brightness": 2.5, "tint": (255, 224, 180)}
FOG_START_CM, FOG_MAX_OPACITY = 3000.0, 0.45
FOG_SUN_GLOW = {"exponent": 8.0, "start_cm": 3000.0, "color": (1.0, 0.82, 0.60)}
# Second fog layer = low mist hugging the lake (water at -120 cm); steep falloff keeps it off the yard.
VALLEY_MIST = {"density": 0.010, "falloff": 1.8, "offset_cm": -140.0}


def late_afternoon_dir(sun_dir):
    """Same azimuth as the game's sun (game coords, y up), lowered to SUN_ELEVATION_DEG."""
    hx, hz = sun_dir[0], sun_dir[2]
    hl = math.hypot(hx, hz) or 1.0
    el = math.radians(SUN_ELEVATION_DEG)
    return [hx / hl * math.cos(el), math.sin(el), hz / hl * math.cos(el)]


def spawn_water(actor_sub, water_cfg, water_mi):
    plane_mesh = unreal.EditorAssetLibrary.load_asset("/Engine/BasicShapes/Plane")
    wy = float(water_cfg["y"])
    x0 = float(water_cfg["x0"])
    x1 = float(water_cfg["x1"])
    z0 = min(float(water_cfg["z0"]), -215.0)
    z1 = float(water_cfg["z1"])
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


def _spawn_lodge_interior(actor_sub):
    tb = actor_sub.spawn_actor_from_class(unreal.TriggerBox, uc.game_to_ue_pos(0.0, 4.2, 0.0), unreal.Rotator(0, 0, 0))
    tb.set_actor_label("PPV_LodgeInterior")
    tb.set_folder_path("Lighting/Interior")
    bc = tb.collision_component
    bc.set_box_extent(unreal.Vector(980.0, 580.0, 440.0), True)
    bc.set_collision_profile_name("NoCollision")
    bc.set_hidden_in_game(True)

    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    handles = sds.k2_gather_subobject_data_for_instance(tb)
    params = unreal.AddNewSubobjectParams()
    params.set_editor_property("parent_handle", handles[0])
    params.set_editor_property("new_class", unreal.PostProcessComponent)
    sub_h, fail_r = sds.add_new_subobject(params)
    data = unreal.SubobjectDataBlueprintFunctionLibrary.get_data(sub_h)
    ppc = unreal.SubobjectDataBlueprintFunctionLibrary.get_associated_object(data)
    if ppc is None:
        raise RuntimeError(f"PostProcessComponent attach failed: {fail_r}")
    ppc.set_editor_property("unbound", False)
    ppc.set_editor_property("priority", 5.0)
    ppc.set_editor_property("blend_radius", 120.0)
    ppc.set_editor_property("enabled", True)
    s = ppc.get_editor_property("settings")
    s.set_editor_property("override_auto_exposure_method", True)
    s.set_editor_property("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM)
    s.set_editor_property("override_auto_exposure_min_brightness", True)
    s.set_editor_property("auto_exposure_min_brightness", 4.6)
    s.set_editor_property("override_auto_exposure_max_brightness", True)
    s.set_editor_property("auto_exposure_max_brightness", 10.0)
    s.set_editor_property("override_auto_exposure_bias", True)
    s.set_editor_property("auto_exposure_bias", 0.35)
    ppc.set_editor_property("settings", s)

    warm = (1.0, 0.78, 0.52)
    amber = (1.0, 0.76, 0.48)
    fire = (1.0, 0.46, 0.14)
    sky_fill = (0.76, 0.88, 1.0)
    lights = [
        ("Chandelier", 0.0, 4.4, 0.5, 14000.0, 1300.0, 55.0, 1.6, (1.0, 0.78, 0.50)),
        ("LoungeWest", -5.2, 2.5, 0.0, 9500.0, 1050.0, 40.0, 1.5, amber),
        ("FireplaceHearth", -7.6, 0.75, 0.0, 16000.0, 800.0, 30.0, 2.2, fire),
        ("DiningEast", 5.2, 2.5, -0.5, 9500.0, 1050.0, 40.0, 1.5, warm),
        ("NorthGallery", -1.0, 2.5, -3.5, 8000.0, 950.0, 35.0, 1.4, warm),
        ("UpperLoftNorth", 0.0, 5.4, -3.6, 7500.0, 950.0, 35.0, 1.4, warm),
        ("UpperLoftEast", 6.5, 5.0, 1.0, 7500.0, 950.0, 35.0, 1.4, warm),
        ("SouthWindowFill", 0.0, 2.4, 4.2, 5000.0, 950.0, 100.0, 1.3, sky_fill),
    ]
    for nm, x, y, z, inten, rad, srad, ind, col in lights:
        pl = actor_sub.spawn_actor_from_class(unreal.PointLight, uc.game_to_ue_pos(x, y, z), unreal.Rotator(0, 0, 0))
        pl.set_actor_label(f"LodgeInterior_{nm}")
        pl.set_folder_path("Lighting/Interior")
        plc = pl.light_component
        plc.set_intensity_units(unreal.LightUnits.LUMENS)
        plc.set_intensity(inten)
        plc.set_attenuation_radius(rad)
        plc.set_source_radius(srad)
        plc.set_indirect_lighting_intensity(ind)
        plc.set_light_color(unreal.LinearColor(col[0], col[1], col[2], 1.0))
        plc.set_cast_shadows(False)


def spawn_atmosphere_and_interior(actor_sub, sun_dir):
    sun_rot = uc.game_to_ue_look_rotator(late_afternoon_dir(sun_dir), [0.0, 0.0, 0.0])
    sun = actor_sub.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 2000), sun_rot)
    sun.set_actor_label("SunLight")
    sun.set_folder_path("Lighting")
    dl = sun.light_component
    dl.set_mobility(unreal.ComponentMobility.MOVABLE)
    dl.set_intensity(4500.0)
    dl.set_indirect_lighting_intensity(2.5)
    dl.set_light_color(unreal.LinearColor(*SUN_COLOR, 1.0))
    dl.set_atmosphere_sun_light(True)
    # Mobile CSM only (the Mac uses virtual shadow maps, which ignore these): 3 cascades packed near the player
    # over 80 m instead of the 200 m default, so tree and vehicle shadows stay sharp on the phone.
    dl.set_dynamic_shadow_distance_movable_light(MOBILE_CSM["distance_cm"])
    dl.set_dynamic_shadow_cascades(MOBILE_CSM["cascades"])
    dl.set_cascade_distribution_exponent(MOBILE_CSM["distribution"])
    dl.set_cascade_transition_fraction(MOBILE_CSM["transition"])
    dl.set_shadow_bias(MOBILE_CSM["bias"])
    dl.set_shadow_slope_bias(MOBILE_CSM["bias"])
    dl.set_enable_light_shaft_bloom(True)
    dl.set_bloom_scale(SHAFT_BLOOM["scale"])
    dl.set_bloom_threshold(SHAFT_BLOOM["threshold"])
    dl.set_bloom_max_brightness(SHAFT_BLOOM["max_brightness"])
    tr, tg, tb = SHAFT_BLOOM["tint"]
    dl.set_bloom_tint(unreal.Color(r=tr, g=tg, b=tb, a=255))   # keywords: unreal.Color is (b, g, r, a) positionally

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
    slc.set_lower_hemisphere_color(unreal.LinearColor(*SKY_LOWER_HEMISPHERE, 1.0))
    slc.set_intensity(SKY_LIGHT_INTENSITY)
    slc.recapture_sky()

    fog = actor_sub.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    fog.set_folder_path("Lighting")
    fc = fog.component
    fc.set_editor_property("enable_volumetric_fog", False)
    fc.set_fog_density(0.0024)
    fc.set_fog_height_falloff(0.07)
    fc.set_start_distance(FOG_START_CM)
    fc.set_fog_max_opacity(FOG_MAX_OPACITY)
    fc.set_directional_inscattering_exponent(FOG_SUN_GLOW["exponent"])
    fc.set_directional_inscattering_start_distance(FOG_SUN_GLOW["start_cm"])
    fc.set_second_fog_density(VALLEY_MIST["density"])
    fc.set_second_fog_height_falloff(VALLEY_MIST["falloff"])
    fc.set_second_fog_height_offset(VALLEY_MIST["offset_cm"])
    fc.set_fog_inscattering_color(unreal.LinearColor(0.46, 0.62, 0.86, 1.0))
    fc.set_directional_inscattering_color(unreal.LinearColor(*FOG_SUN_GLOW["color"], 1.0))

    ppv = actor_sub.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    ppv.set_actor_label("PPV_CedarLodge")
    ppv.set_folder_path("Lighting")
    ppv.set_editor_property("unbound", True)
    s = ppv.settings
    s.set_editor_property("override_auto_exposure_method", True)
    s.set_editor_property("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM)
    s.set_editor_property("override_auto_exposure_min_brightness", True)
    s.set_editor_property("auto_exposure_min_brightness", OUTDOOR_EXPOSURE_MIN_EV)
    s.set_editor_property("override_auto_exposure_max_brightness", True)
    s.set_editor_property("auto_exposure_max_brightness", 11.5)
    s.set_editor_property("override_auto_exposure_bias", True)
    s.set_editor_property("auto_exposure_bias", 0.35)
    _apply_grade(s)
    ppv.set_editor_property("settings", s)

    _spawn_lodge_interior(actor_sub)


def _apply_grade(s):
    for prop, val in (("color_saturation", GRADE_SATURATION), ("color_gain_highlights", GRADE_HIGHLIGHT_GAIN), ("color_gain_shadows", GRADE_SHADOW_GAIN)):
        s.set_editor_property(f"override_{prop}", True)
        s.set_editor_property(prop, unreal.Vector4(*val))
    s.set_editor_property("override_bloom_intensity", True)
    s.set_editor_property("bloom_intensity", BLOOM_INTENSITY)
    s.set_editor_property("override_vignette_intensity", True)
    s.set_editor_property("vignette_intensity", VIGNETTE_INTENSITY)


def spawn_sky_clouds(actor_sub, cloud_mi):
    """Huge inward-facing dome with the cheap projected-cloud material (see ue_env_materials.build_cloud_master)."""
    sphere = unreal.EditorAssetLibrary.load_asset("/Engine/BasicShapes/Sphere")
    act = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    act.set_actor_label("SkyCloudDome")
    act.set_folder_path("Lighting")
    act.set_actor_scale3d(unreal.Vector(CLOUD_DOME_SCALE, CLOUD_DOME_SCALE, CLOUD_DOME_SCALE))
    smc = act.static_mesh_component
    smc.set_mobility(unreal.ComponentMobility.STATIC)
    smc.set_static_mesh(sphere)
    smc.set_material(0, cloud_mi)
    smc.set_cast_shadow(False)
    smc.set_collision_profile_name("NoCollision")
    smc.set_editor_property("visible_in_real_time_sky_captures", False)   # keep the sky light's ambient unchanged


def _hash01(ix, iz, seed):
    h = ((ix * 374761393) ^ (iz * 668265263) ^ (seed * 1013904223)) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFFFFFF) / 4294967296.0


def add_far_shore_trees(world, hism_map, unpack_hit_fn):
    models = [m for m in ("spruce0", "pine0", "pine1") if m in hism_map]
    if not models:
        unreal.log_warning("CEDAR: far_shore_trees skipped (no conifer HISMs)")
        return 0
    added = 0
    for row_i, gz_base in enumerate((-166.0, -176.0, -187.0, -198.0, -208.0)):
        for col_i in range(44):
            gx = -104.0 + col_i * 4.8 + (_hash01(col_i, row_i, 1) - 0.5) * 3.8
            if _hash01(col_i, row_i, 7) < 0.34:
                continue
            if -10.0 <= gx <= 14.0 and _hash01(col_i, row_i, 8) < 0.55:
                continue
            gz = gz_base + (_hash01(col_i, row_i, 2) - 0.5) * 6.5
            start = uc.game_to_ue_pos(gx, 32.0, gz)
            end = uc.game_to_ue_pos(gx, -5.0, gz)
            hit = unreal.SystemLibrary.line_trace_single(
                world, start, end, unreal.TraceTypeQuery.ECC_VISIBILITY, False, [], unreal.DrawDebugTrace.NONE, True
            )
            if hit is None:
                continue
            blocking, _, pt = unpack_hit_fn(hit)
            if not blocking or not (-135.0 <= pt.z <= 2200.0):
                continue
            mname = models[int(_hash01(col_i, row_i, 3) * len(models)) % len(models)]
            sc = 1.05 + (_hash01(col_i, row_i, 4) ** 1.4) * 2.15
            rot = unreal.Rotator(roll=0.0, pitch=0.0, yaw=_hash01(col_i, row_i, 5) * 360.0)
            scl = uc.game_to_ue_scale(sc, sc, sc)
            hism_map[mname].add_instance(unreal.Transform(unreal.Vector(pt.x, pt.y, pt.z - 25.0), rot, scl), True)
            added += 1
    unreal.log_warning(f"CEDAR: far_shore_trees added={added}")
    return added
