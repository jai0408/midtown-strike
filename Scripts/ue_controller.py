"""Points the template player controller Blueprint at the C++ ACedarPlayerController.

The template content is copied from UE_5.8/Templates (gitignored), so this runs on every map build.
ACedarPlayerController drops the cursor-warp look delta that pitched the camera at startup (Source/CedarLodge).
"""
import unreal

CONTROLLER_BP_PATH = "/Game/ThirdPerson/Blueprints/BP_ThirdPersonPlayerController"
CEDAR_CONTROLLER_CLASS = "/Script/CedarLodge.CedarPlayerController"


def ensure_cedar_controller():
    """Reparents BP_ThirdPersonPlayerController onto ACedarPlayerController; returns the parent class path."""
    parent = unreal.load_class(None, CEDAR_CONTROLLER_CLASS)
    if parent is None:
        raise RuntimeError(f"{CEDAR_CONTROLLER_CLASS} not found: build the CedarLodgeEditor target first (Scripts/build_cpp.sh).")
    bp = unreal.EditorAssetLibrary.load_asset(CONTROLLER_BP_PATH)
    if bp is None:
        raise RuntimeError(f"Missing {CONTROLLER_BP_PATH}: copy the ThirdPerson template content first.")

    lib = unreal.BlueprintEditorLibrary
    current_parent = lib.get_blueprint_parent_class(bp)
    if current_parent is not None and current_parent.get_path_name() == parent.get_path_name():
        unreal.log_warning(f"CEDAR: {CONTROLLER_BP_PATH} already parented to {CEDAR_CONTROLLER_CLASS}")
    else:
        lib.reparent_blueprint(bp, parent)
        lib.compile_blueprint(bp)
        unreal.log_warning(f"CEDAR: reparented {CONTROLLER_BP_PATH} -> {CEDAR_CONTROLLER_CLASS}")
    if not unreal.EditorAssetLibrary.save_asset(CONTROLLER_BP_PATH, only_if_is_dirty=False):
        raise RuntimeError(f"Could not save {CONTROLLER_BP_PATH}")
    return CEDAR_CONTROLLER_CLASS
