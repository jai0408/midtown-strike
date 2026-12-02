"""Sky dome for the mobile renderer.

On Android (mobile renderer) the SkyAtmosphere component does not draw the sky by itself: it needs a mesh whose
material is tagged IsSky and samples the SkyAtmosphere nodes. Without it the S25 Ultra showed a black sky, which
also pushed auto exposure up and washed the scene out. The dome is hidden in the map and only the mobile renderer
shows it (see spawn_sky_dome), so the Mac look is unchanged.
"""
import unreal
from ue_env_materials import MAT_DIR, MEL, _connect, _connect_prop, _expr, _get_or_create_mat

SKY_MESH = "/Engine/BasicShapes/Sphere"   # same mesh as the cloud dome; EngineSky/SM_SkySphere is not in the
                                          # asset registry during the headless build. The material is two-sided.
MOBILE_SKY_TAG = "MobileSkyDome"            # must match MobileSkyDomeTag in CedarPlayerController.cpp
SKY_RADIUS_CM = 300000.0     # 3 km: outside the 1.6 km cloud dome (ue_lighting.CLOUD_DOME_SCALE) and the mountains


def build_sky_material():
    mat = _get_or_create_mat("M_SkyAtmosphereDome")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("is_sky", True)
    view = _expr(mat, unreal.MaterialExpressionSkyAtmosphereViewLuminance, -500, 0)
    disk = _expr(mat, unreal.MaterialExpressionSkyAtmosphereLightDiskLuminance, -500, 160)
    disk.set_editor_property("light_index", 0)
    add = _expr(mat, unreal.MaterialExpressionAdd, -250, 60)
    _connect(view, "", add, "A")
    _connect(disk, "", add, "B")
    _connect_prop(add, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_SkyAtmosphereDome", only_if_is_dirty=False)
    return mat


def spawn_sky_dome(actor_sub):
    mesh = unreal.EditorAssetLibrary.load_asset(SKY_MESH)
    if mesh is None:
        raise RuntimeError(f"Missing engine sky mesh {SKY_MESH}")
    radius = mesh.get_bounds().sphere_radius
    if radius <= 0:
        raise RuntimeError(f"{SKY_MESH} reports a zero bounds radius")
    scale = SKY_RADIUS_CM / radius
    act = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    act.set_actor_label("SkyAtmosphereDome")
    act.set_folder_path("Lighting")
    act.set_actor_scale3d(unreal.Vector(scale, scale, scale))
    smc = act.static_mesh_component
    smc.set_mobility(unreal.ComponentMobility.STATIC)
    smc.set_static_mesh(mesh)
    smc.set_material(0, build_sky_material())
    smc.set_cast_shadow(False)
    smc.set_collision_profile_name("NoCollision")
    smc.set_editor_property("affect_distance_field_lighting", False)
    smc.set_editor_property("affect_dynamic_indirect_lighting", False)
    # Hidden by default and shown at runtime only on the mobile renderer (ACedarPlayerController::ShowMobileSkyDome).
    # On the Mac the opaque 3 km dome writes depth, so Lumen's screen traces hit it instead of the sky and every
    # shadow went near-black (captures "mobile2"/"mobile3": forest brightness 48 -> 15).
    act.set_editor_property("tags", [unreal.Name(MOBILE_SKY_TAG)])
    smc.set_visibility(False)
    smc.set_editor_property("visible_in_real_time_sky_captures", True)   # the phone's sky light samples this sky
    unreal.log_warning(f"CEDAR: sky dome spawned (mesh radius {radius:.0f} cm, scale {scale:.1f})")
