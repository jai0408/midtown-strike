"""Loads free Quixel Megascans surfaces (Fab) for the terrain, mountains and tree bark.

The owner adds them through Window > Fab (Medium quality); they live in /Game/Fab/Megascans/Surfaces, which is
gitignored. Missing surfaces simply keep the game's own textures, and CEDAR_NO_MEGASCANS=1 skips all of them.

Splat-map layers measured from terrain_splat.png: G (soil) is the ground under 509 of 770 trees, B (gravel) is the
yard, roads and trails, A (rock) the steep slopes, R (grass) the lawns where the bushes stand.
"""
import os

import unreal

FAB_SURFACES = "/Game/Fab/Megascans/Surfaces"
SURFACE_FOLDERS = {
    "forest_floor": "Mossy_Forest_Floor_vfylbge",
    "rock": "Rock_Cliff_xccibbi",
    "bark": "Pine_Bark_tfdmafdu",
}
# Texture-name suffix -> role (Megascans naming: T_<id>_2K_B / _N / _ORM).
ROLE_SUFFIXES = {"_B": "albedo", "_N": "normal", "_ORM": "orm"}

# Terrain look for scanned textures: real-world tiling, no colour correction (Megascans albedo is calibrated).
MEGASCANS_TERRAIN_LOOK = {
    "forest_floor": {"soil_tile": 260.0, "soil_tint": (1.0, 1.0, 1.0)},
    "rock": {"rock_tile": 420.0},
}


def _textures_in(folder):
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    found = {}
    for ad in reg.get_assets_by_path(folder, recursive=True):
        if str(ad.asset_class_path.asset_name) != "Texture2D":
            continue
        name = str(ad.asset_name)
        for suffix, role in ROLE_SUFFIXES.items():
            if name.endswith(suffix):
                found[role] = unreal.EditorAssetLibrary.load_asset(f"{ad.package_name}.{ad.asset_name}")
    return found


def load_surfaces():
    """Returns {key: {"albedo": tex, "normal": tex, "orm": tex}} for every complete surface that is present."""
    if os.environ.get("CEDAR_NO_MEGASCANS"):
        unreal.log_warning("CEDAR: CEDAR_NO_MEGASCANS set; keeping the game's terrain and bark textures.")
        return {}
    surfaces = {}
    for key, folder in SURFACE_FOLDERS.items():
        tex = _textures_in(f"{FAB_SURFACES}/{folder}")
        if "albedo" in tex and "normal" in tex:
            surfaces[key] = tex
        else:
            unreal.log_warning(f"CEDAR: Megascans surface '{folder}' not found; keeping the game texture for '{key}'.")
    unreal.log_warning(f"CEDAR: Megascans surfaces loaded: {sorted(surfaces)}")
    return surfaces


def terrain_layers(base_layers, surfaces):
    """Overrides the game's terrain layers with Megascans surfaces where present; returns (layers, look)."""
    layers = dict(base_layers)
    # The yard/road gravel keeps the game's grey stones: both Ground Gravel (reddish clay) and Forest Path (pinkish
    # under the warm macro map) read worse than the original in A/B captures, so only forest floor and rock change.
    mapping = {"soil": "forest_floor", "rock": "rock"}
    for layer, key in mapping.items():
        if key in surfaces:
            layers[layer] = (surfaces[key]["albedo"], surfaces[key]["normal"])
    look = {}
    for key, overrides in MEGASCANS_TERRAIN_LOOK.items():
        if key in surfaces:
            look.update(overrides)
    return layers, look
