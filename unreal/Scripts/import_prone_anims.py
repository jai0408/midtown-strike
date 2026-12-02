"""Headless import + retarget of the Mixamo prone clips onto the soldier's Manny skeleton (UE 5.8).

Input: <workspace>/anim_downloads/*.fbx (next to midtown-strike/) (Mixamo, "With Skin", 30 fps, mixamorig skeleton).
Steps: import one clip with its mesh (gives the Mixamo skeleton), import the rest onto that skeleton,
auto-build IK rigs for Mixamo and Manny, auto-map an IK retargeter, batch-retarget, then place the
results at the drop-in paths CedarCharacter.cpp loads (Rifle/Prone and Pistol/Prone).
Run: UnrealEditor-Cmd CedarLodge.uproject -run=pythonscript -script=Scripts/import_prone_anims.py
"""

import os

import unreal

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "anim_downloads"))
STAGE = "/Game/CedarLodge/Mixamo"
MANNY_MESH = "/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple"
ANIM_ROOT = "/Game/Characters/Mannequins/Anims"
MESH_SOURCE_CLIP = "Prone Idle"

# Mixamo clip -> short name used for the staged/retargeted asset.
CLIPS = {
    "Prone Idle": "ProneIdle",
    "Prone Forward": "ProneForward",
    "Crawl Backwards In Prone": "ProneBackward",
    "Prone Left Turn": "ProneTurnLeft",
    "Prone Right Turn": "ProneTurnRight",
    "Prone Firing Rifle": "ProneFire",
    "Prone Reloading": "ProneReload",
    "Crouch To Prone": "CrouchToProne",
    "Prone To Crouch Transition": "ProneToCrouch",
}

# Final asset name (under Rifle/Prone and Pistol/Prone, prefixed MF_<Weapon>_Prone_) -> retargeted clip.
DROP_INS = {
    "Idle": "ProneIdle",
    "Crawl_Fwd": "ProneForward",
    "Crawl_Fwd_Left": "ProneForward",
    "Crawl_Fwd_Right": "ProneForward",
    "Crawl_Bwd": "ProneBackward",
    "Crawl_Bwd_Left": "ProneBackward",
    "Crawl_Bwd_Right": "ProneBackward",
    "Crawl_Left": "ProneTurnLeft",
    "Crawl_Right": "ProneTurnRight",
    "Fire": "ProneFire",
    "Reload": "ProneReload",
    "CrouchToProne": "CrouchToProne",
    "ProneToCrouch": "ProneToCrouch",
}

EAL = unreal.EditorAssetLibrary


def log(msg):
    unreal.log_warning("CEDAR_PRONE " + str(msg))


def fail(msg):
    unreal.log_error("CEDAR_PRONE ERROR " + str(msg))
    raise RuntimeError(msg)


def fbx_task(path, dest, name, skeleton=None):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("automated_import_should_detect_type", False)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    ui.set_editor_property("import_animations", True)
    if skeleton is None:
        ui.set_editor_property("import_mesh", True)
        ui.set_editor_property("import_as_skeletal", True)
        ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH)
        ui.set_editor_property("create_physics_asset", False)
    else:
        ui.set_editor_property("import_mesh", False)
        ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_ANIMATION)
        ui.set_editor_property("skeleton", skeleton)
    task = unreal.AssetImportTask()
    task.filename = path
    task.destination_path = dest
    task.destination_name = name
    task.replace_existing = True
    task.automated = True
    task.save = True
    task.options = ui
    return task


def assets_of(folder, cls):
    out = []
    for p in EAL.list_assets(folder, recursive=True, include_folder=False):
        obj = EAL.load_asset(p)
        if isinstance(obj, cls):
            out.append(obj)
    return out


def import_mixamo():
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mesh_dir = f"{STAGE}/Mesh"
    first = os.path.join(SRC_DIR, MESH_SOURCE_CLIP + ".fbx")
    if not os.path.isfile(first):
        fail("missing " + first)
    tools.import_asset_tasks([fbx_task(first, mesh_dir, "SKM_Mixamo")])
    meshes = assets_of(mesh_dir, unreal.SkeletalMesh)
    if not meshes:
        fail("Mixamo skeletal mesh was not imported")
    mesh = meshes[0]
    skeleton = mesh.get_editor_property("skeleton")
    log(f"mixamo mesh={mesh.get_path_name()} skeleton={skeleton.get_path_name()}")

    tasks = []
    for clip, short in CLIPS.items():
        path = os.path.join(SRC_DIR, clip + ".fbx")
        if not os.path.isfile(path):
            fail("missing " + path)
        tasks.append(fbx_task(path, f"{STAGE}/Source", "A_" + short, skeleton))
    tools.import_asset_tasks(tasks)
    anims = {a.get_name(): a for a in assets_of(f"{STAGE}/Source", unreal.AnimSequence)}
    missing = [s for s in CLIPS.values() if "A_" + s not in anims]
    if missing:
        fail(f"clips not imported: {missing} (have {sorted(anims)})")
    log(f"imported {len(anims)} mixamo clips")
    return mesh, anims


def load_or_create(folder, name, cls, factory):
    """Reuse an asset from an earlier run (delete_asset is unreliable in commandlets); otherwise create it."""
    path = f"{folder}/{name}"
    if EAL.does_asset_exist(path):
        obj = EAL.load_asset(path)
        if isinstance(obj, cls):
            return obj
        fail(f"{path} exists but is not a {cls.__name__}")
    obj = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, cls, factory)
    if obj is None:
        fail("could not create " + path)
    return obj


def make_ik_rig(name, mesh):
    rig = load_or_create(f"{STAGE}/Rigs", name, unreal.IKRigDefinition, unreal.IKRigDefinitionFactory())
    ctrl = unreal.IKRigController.get_controller(rig)
    ctrl.set_skeletal_mesh(mesh)
    if not ctrl.apply_auto_generated_retarget_definition():
        fail(f"auto retarget definition failed for {name}")
    log(f"ik rig {name}: {len(ctrl.get_retarget_chains())} chains, root={ctrl.get_retarget_root()}")
    EAL.save_loaded_asset(rig)
    return rig


def make_retargeter(src_rig, dst_rig, src_mesh, dst_mesh):
    rtg = load_or_create(f"{STAGE}/Rigs", "RTG_Mixamo_To_Manny", unreal.IKRetargeter, unreal.IKRetargetFactory())
    ctrl = unreal.IKRetargeterController.get_controller(rtg)
    ctrl.set_ik_rig(unreal.RetargetSourceOrTarget.SOURCE, src_rig)
    ctrl.set_ik_rig(unreal.RetargetSourceOrTarget.TARGET, dst_rig)
    for side, mesh in ((unreal.RetargetSourceOrTarget.SOURCE, src_mesh), (unreal.RetargetSourceOrTarget.TARGET, dst_mesh)):
        try:
            ctrl.set_preview_mesh(side, mesh)
        except Exception as exc:
            log(f"set_preview_mesh skipped: {exc}")
    # The factory (and any earlier run) may already have ops: start from exactly one default stack,
    # otherwise a second Pelvis Motion op re-applies the pelvis and the lying-down rotation is lost.
    ctrl.remove_all_ops()
    ctrl.add_default_ops()
    # Off: "Run IK Rig" (full-body IK pulls hands/feet toward scaled goals and folds a lying pose into a kneel)
    # and "Root Motion" (it moves the lying-down rotation onto the root bone, which the game locks for in-place
    # clips, standing the body back up). With both off the pelvis carries the whole-body pose.
    for i in range(ctrl.get_num_retarget_ops()):
        if str(ctrl.get_op_name(i)).startswith(("Run IK Rig", "Root Motion")):
            ctrl.set_retarget_op_enabled(i, False)
    log("retarget ops: " + ", ".join(f"{ctrl.get_op_name(i)}={'on' if ctrl.get_retarget_op_enabled(i) else 'off'}"
                                      for i in range(ctrl.get_num_retarget_ops())))
    ctrl.assign_ik_rig_to_all_ops(unreal.RetargetSourceOrTarget.SOURCE, src_rig)
    ctrl.assign_ik_rig_to_all_ops(unreal.RetargetSourceOrTarget.TARGET, dst_rig)
    try:
        ctrl.auto_map_chains(unreal.AutoMapChainType.FUZZY, True)
    except Exception as exc:
        log(f"auto_map_chains: {exc}")
    # Mixamo rests in a T-pose, Manny in an A-pose: align the target retarget pose to the source.
    try:
        ctrl.auto_align_all_bones(unreal.RetargetSourceOrTarget.TARGET)
    except Exception as exc:
        log(f"auto_align_all_bones skipped: {exc}")
    EAL.save_loaded_asset(rtg)
    return rtg


def retarget(anims, src_mesh, dst_mesh, rtg):
    out_dir = f"{STAGE}/Retargeted"
    sources = [EAL.find_asset_data(a.get_path_name()) for a in anims.values()]
    results = unreal.IKRetargetBatchOperation.duplicate_and_retarget(
        sources, src_mesh, dst_mesh, rtg, search="A_", replace="MF_", target_path=out_dir,
        use_source_path=False, include_referenced_assets=False, overwrite_existing_files=True)
    log(f"batch retarget returned {len(results)} assets")
    moved = {}
    for data in results:
        obj = data.get_asset()
        if not isinstance(obj, unreal.AnimSequence):
            continue
        src_path = obj.get_path_name().split(".")[0]
        dest = f"{out_dir}/{obj.get_name()}"
        if src_path != dest:
            if EAL.does_asset_exist(dest):
                EAL.delete_asset(dest)
            EAL.rename_asset(src_path, dest)
        moved[obj.get_name()] = EAL.load_asset(dest)
    return moved


def configure_in_place(anim):
    for prop, val in (("enable_root_motion", False), ("force_root_lock", True)):
        try:
            anim.set_editor_property(prop, val)
        except Exception:
            pass


def place_drop_ins(retargeted):
    count = 0
    for weapon in ("Rifle", "Pistol"):
        folder = f"{ANIM_ROOT}/{weapon}/Prone"
        for suffix, short in DROP_INS.items():
            src = retargeted.get("MF_" + short)
            if src is None:
                fail(f"no retargeted clip for {short} (have {sorted(retargeted)})")
            dest = f"{folder}/MF_{weapon}_Prone_{suffix}"
            if EAL.does_asset_exist(dest):
                EAL.delete_asset(dest)
            dup = EAL.duplicate_asset(src.get_path_name().split(".")[0], dest)
            if dup is None:
                fail("duplicate failed for " + dest)
            configure_in_place(dup)
            EAL.save_loaded_asset(dup)
            count += 1
    log(f"placed {count} drop-in prone clips")


def main():
    mixamo_mesh, anims = import_mixamo()
    manny_mesh = EAL.load_asset(MANNY_MESH)
    if manny_mesh is None:
        fail("missing " + MANNY_MESH)
    src_rig = make_ik_rig("IK_Mixamo", mixamo_mesh)
    dst_rig = make_ik_rig("IK_Manny", manny_mesh)
    rtg = make_retargeter(src_rig, dst_rig, mixamo_mesh, manny_mesh)
    retargeted = retarget(anims, mixamo_mesh, manny_mesh, rtg)
    place_drop_ins(retargeted)
    log("PRONE_IMPORT_OK")


main()
