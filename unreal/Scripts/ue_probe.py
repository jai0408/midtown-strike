"""Phase 0 probe: import asymmetric probe_box.gltf and lock game_to_ue() calibration."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import unreal
import ue_common as uc

PROBE_PATH = "/Game/CedarLodge/Probe"
EXPECTED_EXT_CM = (200.0, 400.0, 600.0)
EXPECTED_CTR_CM = (1000.0, 200.0, 3000.0)


def run():
    if unreal.EditorAssetLibrary.does_directory_exist(PROBE_PATH):
        unreal.EditorAssetLibrary.delete_directory(PROBE_PATH)

    gltf_path = os.path.join(uc.SOURCE_DIR, "probe_box.gltf")
    if not os.path.exists(gltf_path):
        raise RuntimeError(f"Missing {gltf_path}; run export_assets.py first.")

    assets = uc.import_gltf(gltf_path, PROBE_PATH, combine_meshes=False, import_materials=False, import_textures=False)
    mesh = None
    for a in assets:
        obj = unreal.EditorAssetLibrary.load_asset(a)
        if isinstance(obj, unreal.StaticMesh):
            mesh = obj
            break
    if mesh is None:
        raise RuntimeError(f"No StaticMesh found under {PROBE_PATH}: {assets}")

    box = mesh.get_bounding_box()
    mn, mx = box.min, box.max
    ctr = [(mn.x + mx.x) * 0.5, (mn.y + mx.y) * 0.5, (mn.z + mx.z) * 0.5]
    ext = [mx.x - mn.x, mx.y - mn.y, mx.z - mn.z]

    matrix = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
    used_game_axes = set()
    max_err = 0.0

    for u_idx in range(3):
        best_g = min((g for g in range(3) if g not in used_game_axes), key=lambda g: abs(ext[u_idx] - EXPECTED_EXT_CM[g]))
        used_game_axes.add(best_g)
        ext_err = abs(ext[u_idx] - EXPECTED_EXT_CM[best_g])
        sgn = 1 if ctr[u_idx] >= 0 else -1
        ctr_err = abs(ctr[u_idx] - sgn * EXPECTED_CTR_CM[best_g])
        max_err = max(max_err, ext_err, ctr_err)
        matrix[u_idx][best_g] = sgn

    det = (
        matrix[0][0] * (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1])
        - matrix[0][1] * (matrix[1][0] * matrix[2][2] - matrix[1][2] * matrix[2][0])
        + matrix[0][2] * (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0])
    )
    if abs(det) != 1 or max_err > 1.0:
        raise RuntimeError(f"Calibration failed: det={det}, max_err={max_err:.3f} cm, ctr={ctr}, ext={ext}")

    cal = {"matrix": matrix, "scale": 100.0, "probed": True, "center_cm": ctr, "extent_cm": ext, "det": det}
    uc.save_calibration(cal)
    unreal.log_warning(f"PROBE_OK matrix={matrix} det={det} center_cm={ctr} extent_cm={ext} max_err={max_err:.4f}")


if __name__ == "__main__":
    run()
