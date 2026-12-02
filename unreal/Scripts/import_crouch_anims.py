"""Headless import & armed upper/lower-body bake for Manny crouch animations (UE 5.8).

Imports 9 unarmed FBX crouch clips onto SK_Mannequin (animation-only, in-place),
then bakes 9 Rifle and 9 Pistol armed AnimSequences combining crouched lower body
with aiming upper body (with pelvis-tilt compensation on spine_01).
"""

import os
import unreal

FBX_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "anim_downloads", "Animations"))
SKELETON_PATH = "/Game/Characters/Mannequins/Meshes/SK_Mannequin"
PREVIEW_MESH_PATH = "/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple"
UNARMED_DEST_FOLDER = "/Game/Characters/Mannequins/Anims/Unarmed/Crouch"

RIFLE_UPPER_PATH = "/Game/Characters/Mannequins/Anims/Rifle/MF_Rifle_Idle_ADS"
PISTOL_UPPER_PATH = "/Game/Characters/Mannequins/Anims/Pistol/MF_Pistol_Idle_ADS"
RIFLE_OUT_FOLDER = "/Game/Characters/Mannequins/Anims/Rifle/Crouch"
PISTOL_OUT_FOLDER = "/Game/Characters/Mannequins/Anims/Pistol/Crouch"

# Exact suffix mapping matching CedarCharacter.cpp LoadDirectionalAnims() order + Idle.
CLIPS = [
    ("Idle/M_Neutral_Crouch_Idle_Loop.FBX", "Idle"),
    ("Crouch/M_Neutral_Crouch_Loop_F.FBX", "Walk_Fwd"),
    ("Crouch/M_Neutral_Crouch_Loop_FR.FBX", "Walk_Fwd_Right"),
    ("Crouch/M_Neutral_Crouch_Loop_RR.FBX", "Walk_Right"),
    ("Crouch/M_Neutral_Crouch_Loop_BR.FBX", "Walk_Bwd_Right"),
    ("Crouch/M_Neutral_Crouch_Loop_B.FBX", "Walk_Bwd"),
    ("Crouch/M_Neutral_Crouch_Loop_BL.FBX", "Walk_Bwd_Left"),
    ("Crouch/M_Neutral_Crouch_Loop_LL.FBX", "Walk_Left"),
    ("Crouch/M_Neutral_Crouch_Loop_FL.FBX", "Walk_Fwd_Left"),
]

UPPER_PREFIXES = (
    "spine_",
    "neck_",
    "head",
    "clavicle_",
    "upperarm_",
    "lowerarm_",
    "hand_",
    "thumb_",
    "index_",
    "middle_",
    "ring_",
    "pinky_",
    "wrist_",
    "weapon_",
    "ik_hand_",
)

LOWER_PREFIXES = (
    "pelvis",
    "thigh_",
    "calf_",
    "foot_",
    "ball_",
    "ankle_",
    "ik_foot_",
    "interaction",
    "center_of_mass",
)


def log(msg):
    unreal.log("[CEDAR_CROUCH] " + str(msg))


def fail(msg):
    unreal.log_error("[CEDAR_CROUCH] ERROR: " + str(msg))
    raise RuntimeError(msg)


def set_prop_if_exists(obj, prop, value):
    if obj is None:
        return False
    try:
        obj.set_editor_property(prop, value)
        return True
    except Exception:
        return False


def get_prop_if_exists(obj, prop):
    if obj is None:
        return None
    try:
        return obj.get_editor_property(prop)
    except Exception:
        return None


def get_anim_data_model(anim):
    if hasattr(anim, "get_editor_property"):
        try:
            dm = anim.get_editor_property("data_model_interface")
            if dm is not None:
                return dm
        except Exception:
            pass
    return anim.controller.get_model_interface()


def get_pose_at_frame(anim, frame_idx, eval_opts):
    if hasattr(unreal.AnimPoseExtensions, "get_anim_pose_at_frame"):
        return unreal.AnimPoseExtensions.get_anim_pose_at_frame(anim, frame_idx, eval_opts)
    return anim.get_anim_pose_at_frame(frame_idx, eval_opts)


def get_pose_at_time(anim, time_sec, eval_opts):
    if hasattr(unreal.AnimPoseExtensions, "get_anim_pose_at_time"):
        return unreal.AnimPoseExtensions.get_anim_pose_at_time(anim, time_sec, eval_opts)
    return anim.get_anim_pose_at_time(time_sec, eval_opts)


def get_bone_pose(pose, bone_name, space):
    if hasattr(unreal.AnimPoseExtensions, "get_bone_pose"):
        return unreal.AnimPoseExtensions.get_bone_pose(pose, bone_name, space)
    return pose.get_bone_pose(bone_name, space)


def get_bone_names(pose):
    if hasattr(unreal.AnimPoseExtensions, "get_bone_names"):
        return list(unreal.AnimPoseExtensions.get_bone_names(pose))
    return list(pose.get_bone_names())


def is_upper_bone(bone_name_str):
    if bone_name_str.startswith(UPPER_PREFIXES):
        return True
    if bone_name_str.startswith(LOWER_PREFIXES) or bone_name_str == "root":
        return False
    # Default any corrective/accessory torso bone not named as lower leg/root to lower unless clearly arm/spine.
    return any(tok in bone_name_str for tok in ("upperarm", "lowerarm", "clavicle", "spine", "hand", "neck", "head", "wrist", "weapon"))


def configure_inplace_anim(anim):
    set_prop_if_exists(anim, "enable_root_motion", False)
    set_prop_if_exists(anim, "force_root_lock", True)


def import_fbx_interchange(fbx_path, stage_folder, skel):
    pipe = unreal.new_object(unreal.InterchangeGenericAssetsPipeline)
    common_skel = get_prop_if_exists(pipe, "common_skeletal_meshes_and_animations_properties")
    set_prop_if_exists(common_skel, "import_only_animations", True)
    set_prop_if_exists(common_skel, "try_auto_select_skeleton", False)
    set_prop_if_exists(common_skel, "skeleton", skel)

    anim_pipe = get_prop_if_exists(pipe, "animation_pipeline")
    set_prop_if_exists(anim_pipe, "import_animations", True)
    set_prop_if_exists(anim_pipe, "import_bone_tracks", True)

    mesh_pipe = get_prop_if_exists(pipe, "mesh_pipeline")
    set_prop_if_exists(mesh_pipe, "import_static_meshes", False)
    set_prop_if_exists(mesh_pipe, "import_skeletal_meshes", False)

    mat_pipe = get_prop_if_exists(pipe, "material_pipeline")
    set_prop_if_exists(mat_pipe, "import_materials", False)
    tex_pipe = get_prop_if_exists(mat_pipe, "texture_pipeline")
    set_prop_if_exists(tex_pipe, "import_textures", False)

    mgr = unreal.InterchangeManager.get_interchange_manager_scripted()
    src_data = unreal.InterchangeManager.create_source_data(fbx_path)
    params = unreal.ImportAssetParameters()
    params.is_automated = True
    params.replace_existing = True
    params.override_pipelines = [unreal.SoftObjectPath(pipe.get_path_name())]

    mgr.import_asset(stage_folder, src_data, params)
    mgr.wait_until_all_tasks_done(False)

    assets = unreal.EditorAssetLibrary.list_assets(stage_folder, recursive=True, include_folder=False)
    for asset_path in assets:
        obj = unreal.EditorAssetLibrary.load_asset(asset_path)
        if isinstance(obj, unreal.AnimSequence):
            return obj, asset_path
    return None, None


def import_fbx_legacy(fbx_path, stage_folder, dest_name, skel):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", False)
    ui.set_editor_property("import_animations", True)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    ui.set_editor_property("automated_import_should_detect_type", False)
    ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_ANIMATION)
    ui.set_editor_property("skeleton", skel)

    anim_data = ui.get_editor_property("anim_sequence_import_data")
    set_prop_if_exists(anim_data, "import_bone_tracks", True)
    set_prop_if_exists(anim_data, "remove_redundant_keys", False)

    task = unreal.AssetImportTask()
    task.filename = fbx_path
    task.destination_path = stage_folder
    task.destination_name = dest_name
    task.replace_existing = True
    task.automated = True
    task.save = False
    task.options = ui

    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    assets = unreal.EditorAssetLibrary.list_assets(stage_folder, recursive=True, include_folder=False)
    for asset_path in assets:
        obj = unreal.EditorAssetLibrary.load_asset(asset_path)
        if isinstance(obj, unreal.AnimSequence):
            return obj, asset_path
    return None, None


def import_single_crouch_fbx(rel_fbx, suffix, skel):
    fbx_path = os.path.join(FBX_ROOT, rel_fbx)
    if not os.path.isfile(fbx_path):
        fail("Missing FBX: " + fbx_path)

    target_name = "MF_Unarmed_Crouch_" + suffix
    target_path = f"{UNARMED_DEST_FOLDER}/{target_name}"
    stage_folder = f"{UNARMED_DEST_FOLDER}/_stage_{suffix}"

    if unreal.EditorAssetLibrary.does_directory_exist(stage_folder):
        unreal.EditorAssetLibrary.delete_directory(stage_folder)
    if unreal.EditorAssetLibrary.does_asset_exist(target_path):
        unreal.EditorAssetLibrary.delete_asset(target_path)

    anim, imported_path = import_fbx_interchange(fbx_path, stage_folder, skel)
    method = "Interchange"
    if anim is None:
        if unreal.EditorAssetLibrary.does_directory_exist(stage_folder):
            unreal.EditorAssetLibrary.delete_directory(stage_folder)
        anim, imported_path = import_fbx_legacy(fbx_path, stage_folder, target_name, skel)
        method = "FbxImportUI"

    if anim is None:
        fail(f"Both Interchange and FbxImportUI failed to import {fbx_path}")

    # Remove any non-AnimSequence helper assets if the importer spawned extras, then move anim cleanly.
    for asset_path in unreal.EditorAssetLibrary.list_assets(stage_folder, recursive=True, include_folder=False):
        if asset_path != imported_path:
            unreal.EditorAssetLibrary.delete_asset(asset_path)

    if not unreal.EditorAssetLibrary.rename_asset(imported_path, target_path):
        fail(f"Failed to move {imported_path} -> {target_path}")
    if unreal.EditorAssetLibrary.does_directory_exist(stage_folder):
        unreal.EditorAssetLibrary.delete_directory(stage_folder)

    anim = unreal.EditorAssetLibrary.load_asset(target_path)
    configure_inplace_anim(anim)
    unreal.EditorAssetLibrary.save_asset(target_path, only_if_is_dirty=False)
    log(f"Imported ({method}) {rel_fbx} -> {target_path} (len={anim.get_play_length():.3f}s)")
    return anim


def ensure_continuous_quat(q, prev_q):
    if prev_q is None:
        return q
    dot = q.x * prev_q.x + q.y * prev_q.y + q.z * prev_q.z + q.w * prev_q.w
    if dot < 0.0:
        return unreal.Quat(-q.x, -q.y, -q.z, -q.w)
    return q


def normalize_quat(q):
    n = q.get_normalized() if hasattr(q, "get_normalized") else q
    return n


def verify_relative_transform_convention(pose):
    # Verify whether MathLibrary.make_relative_transform(A, RelativeTo) computes B * A^-1 matching pose LOCAL space.
    pelvis_w = get_bone_pose(pose, "pelvis", unreal.AnimPoseSpaces.WORLD)
    thigh_w = get_bone_pose(pose, "thigh_l", unreal.AnimPoseSpaces.WORLD)
    thigh_l = get_bone_pose(pose, "thigh_l", unreal.AnimPoseSpaces.LOCAL)
    rel = unreal.MathLibrary.make_relative_transform(thigh_w, pelvis_w)
    dot = abs(
        rel.rotation.x * thigh_l.rotation.x
        + rel.rotation.y * thigh_l.rotation.y
        + rel.rotation.z * thigh_l.rotation.z
        + rel.rotation.w * thigh_l.rotation.w
    )
    if dot < 0.999:
        fail(f"Transform convention check failed: make_relative_transform dot={dot:.6f}")


def create_eval_options(preview_mesh):
    opts = unreal.AnimPoseEvaluationOptions()
    set_prop_if_exists(opts, "optional_skeletal_mesh", preview_mesh)
    set_prop_if_exists(opts, "evaluation_type", unreal.AnimDataEvalType.RAW)
    set_prop_if_exists(opts, "should_retarget", False)
    set_prop_if_exists(opts, "extract_root_motion", True)
    set_prop_if_exists(opts, "incorporate_root_motion_into_pose", False)
    return opts


def bake_armed_crouch(crouch_anim, upper_anim, out_folder, out_name, skel, preview_mesh, eval_opts, first_check=False):
    out_path = f"{out_folder}/{out_name}"
    if unreal.EditorAssetLibrary.does_asset_exist(out_path):
        unreal.EditorAssetLibrary.delete_asset(out_path)

    crouch_model = get_anim_data_model(crouch_anim)
    frame_rate = crouch_model.get_frame_rate()
    num_frames = int(crouch_model.get_number_of_frames())
    num_keys = int(crouch_model.get_number_of_keys())
    fps = float(frame_rate.numerator) / float(frame_rate.denominator)

    upper_play_len = float(upper_anim.get_play_length())

    crouch_p0 = get_pose_at_frame(crouch_anim, 0, eval_opts)
    if first_check:
        verify_relative_transform_convention(crouch_p0)

    # Use the intersection of skeleton pose bones and authored tracks so all valid bones are baked cleanly.
    pose_bones = [str(b) for b in get_bone_names(crouch_p0)]
    upper_tracks = set(str(b) for b in get_anim_data_model(upper_anim).get_bone_track_names())
    crouch_tracks = set(str(b) for b in crouch_model.get_bone_track_names())
    target_bones = [b for b in pose_bones if (b in crouch_tracks or b in upper_tracks or b == "root")]

    pos_map = {b: [] for b in target_bones}
    rot_map = {b: [] for b in target_bones}
    scale_map = {b: [] for b in target_bones}
    prev_quat = {b: None for b in target_bones}

    pelvis_xy_min = [1e9, 1e9]
    pelvis_xy_max = [-1e9, -1e9]

    identity_pos = unreal.Vector(0.0, 0.0, 0.0)
    identity_rot = unreal.Quat(0.0, 0.0, 0.0, 1.0)
    identity_scale = unreal.Vector(1.0, 1.0, 1.0)

    for k in range(num_keys):
        crouch_pose = get_pose_at_frame(crouch_anim, k, eval_opts)
        t_sec = min(float(k) / fps, crouch_anim.get_play_length())
        upper_t = (t_sec % upper_play_len) if upper_play_len > 1e-4 else 0.0
        upper_pose = get_pose_at_time(upper_anim, upper_t, eval_opts)

        # Compute crouch pelvis relative to root, and upper spine_01 relative to root,
        # then solve spine_01 local rotation so upper body keeps the standing ADS world orientation.
        crouch_root_w = get_bone_pose(crouch_pose, "root", unreal.AnimPoseSpaces.WORLD)
        crouch_pelvis_w = get_bone_pose(crouch_pose, "pelvis", unreal.AnimPoseSpaces.WORLD)
        crouch_pelvis_rel_root = unreal.MathLibrary.make_relative_transform(crouch_pelvis_w, crouch_root_w)

        upper_root_w = get_bone_pose(upper_pose, "root", unreal.AnimPoseSpaces.WORLD)
        upper_spine01_w = get_bone_pose(upper_pose, "spine_01", unreal.AnimPoseSpaces.WORLD)
        upper_spine01_rel_root = unreal.MathLibrary.make_relative_transform(upper_spine01_w, upper_root_w)

        spine01_compensated_local = unreal.MathLibrary.make_relative_transform(upper_spine01_rel_root, crouch_pelvis_rel_root)
        spine01_crouch_local = get_bone_pose(crouch_pose, "spine_01", unreal.AnimPoseSpaces.LOCAL)

        for b in target_bones:
            if b == "root":
                pos = identity_pos
                rot = identity_rot
                scale = identity_scale
            elif b == "spine_01":
                pos = spine01_crouch_local.translation
                rot = normalize_quat(spine01_compensated_local.rotation)
                scale = spine01_crouch_local.scale3d
            elif is_upper_bone(b):
                t_bone = get_bone_pose(upper_pose, b, unreal.AnimPoseSpaces.LOCAL)
                pos = t_bone.translation
                rot = normalize_quat(t_bone.rotation)
                scale = t_bone.scale3d
            else:
                t_bone = get_bone_pose(crouch_pose, b, unreal.AnimPoseSpaces.LOCAL)
                pos = t_bone.translation
                rot = normalize_quat(t_bone.rotation)
                scale = t_bone.scale3d
                if b == "pelvis":
                    pelvis_xy_min[0] = min(pelvis_xy_min[0], pos.x)
                    pelvis_xy_min[1] = min(pelvis_xy_min[1], pos.y)
                    pelvis_xy_max[0] = max(pelvis_xy_max[0], pos.x)
                    pelvis_xy_max[1] = max(pelvis_xy_max[1], pos.y)

            rot = ensure_continuous_quat(rot, prev_quat[b])
            prev_quat[b] = rot
            pos_map[b].append(pos)
            rot_map[b].append(rot)
            scale_map[b].append(scale)

    pelvis_dx = pelvis_xy_max[0] - pelvis_xy_min[0]
    pelvis_dy = pelvis_xy_max[1] - pelvis_xy_min[1]
    if pelvis_dx > 25.0 or pelvis_dy > 25.0:
        log(f"WARNING: {out_name} pelvis XY drift dx={pelvis_dx:.1f}cm dy={pelvis_dy:.1f}cm")

    factory = unreal.AnimSequenceFactory()
    factory.set_editor_property("target_skeleton", skel)
    factory.set_editor_property("preview_skeletal_mesh", preview_mesh)
    out_anim = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        out_name, out_folder, unreal.AnimSequence, factory
    )
    if out_anim is None:
        fail(f"Failed to create AnimSequence {out_path}")

    ctrl = out_anim.controller
    ctrl.open_bracket(unreal.Text("BakeArmedCrouch"), False)
    ctrl.remove_all_bone_tracks(False)
    ctrl.set_frame_rate(frame_rate, False)
    ctrl.set_number_of_frames(unreal.FrameNumber(num_frames), False)

    for b in target_bones:
        ctrl.add_bone_curve(b, False)
        ctrl.set_bone_track_keys(b, pos_map[b], rot_map[b], scale_map[b], False)

    ctrl.close_bracket(False)

    configure_inplace_anim(out_anim)
    unreal.EditorAssetLibrary.save_asset(out_path, only_if_is_dirty=False)
    return out_anim, pelvis_dx, pelvis_dy


def log_pose_sanity(label, anim, eval_opts):
    num_frames = int(get_anim_data_model(anim).get_number_of_frames())
    for f in (0, max(0, num_frames // 2)):
        pose = get_pose_at_frame(anim, f, eval_opts)
        foot_l = get_bone_pose(pose, "foot_l", unreal.AnimPoseSpaces.WORLD).translation
        foot_r = get_bone_pose(pose, "foot_r", unreal.AnimPoseSpaces.WORLD).translation
        pelvis = get_bone_pose(pose, "pelvis", unreal.AnimPoseSpaces.WORLD).translation
        head = get_bone_pose(pose, "head", unreal.AnimPoseSpaces.WORLD).translation
        hand_r = get_bone_pose(pose, "hand_r", unreal.AnimPoseSpaces.WORLD).translation
        hand_l = get_bone_pose(pose, "hand_l", unreal.AnimPoseSpaces.WORLD).translation
        hand_dist = (hand_r - hand_l).length()
        log(
            f"SANITY {label} frame={f}/{num_frames} len={anim.get_play_length():.3f}s "
            f"footL.z={foot_l.z:.1f} footR.z={foot_r.z:.1f} pelvis.z={pelvis.z:.1f} "
            f"head.z={head.z:.1f} handDist={hand_dist:.1f}"
        )


def main():
    skel = unreal.EditorAssetLibrary.load_asset(SKELETON_PATH)
    preview_mesh = unreal.EditorAssetLibrary.load_asset(PREVIEW_MESH_PATH)
    rifle_upper = unreal.EditorAssetLibrary.load_asset(RIFLE_UPPER_PATH)
    pistol_upper = unreal.EditorAssetLibrary.load_asset(PISTOL_UPPER_PATH)
    if not all([skel, preview_mesh, rifle_upper, pistol_upper]):
        fail("Missing SK_Mannequin, SKM_Manny_Simple, or upper ADS AnimSequence")

    eval_opts = create_eval_options(preview_mesh)

    unarmed = {}
    for rel_fbx, suffix in CLIPS:
        unarmed[suffix] = import_single_crouch_fbx(rel_fbx, suffix, skel)

    baked_count = 0
    first = True
    for _, suffix in CLIPS:
        crouch_anim = unarmed[suffix]

        rifle_name = "MF_Rifle_Crouch_" + suffix
        rifle_anim, dx, dy = bake_armed_crouch(
            crouch_anim, rifle_upper, RIFLE_OUT_FOLDER, rifle_name, skel, preview_mesh, eval_opts, first_check=first
        )
        first = False
        baked_count += 1
        log(f"Baked {RIFLE_OUT_FOLDER}/{rifle_name} pelvisDrift=({dx:.1f},{dy:.1f})")
        if suffix in ("Idle", "Walk_Fwd", "Walk_Right"):
            log_pose_sanity(rifle_name, rifle_anim, eval_opts)

        pistol_name = "MF_Pistol_Crouch_" + suffix
        pistol_anim, dx_p, dy_p = bake_armed_crouch(
            crouch_anim, pistol_upper, PISTOL_OUT_FOLDER, pistol_name, skel, preview_mesh, eval_opts, first_check=False
        )
        baked_count += 1
        log(f"Baked {PISTOL_OUT_FOLDER}/{pistol_name} pelvisDrift=({dx_p:.1f},{dy_p:.1f})")
        if suffix == "Idle":
            log_pose_sanity(pistol_name, pistol_anim, eval_opts)

    log(f"CROUCH_BAKE_OK count={baked_count}")


if __name__ == "__main__":
    main()
