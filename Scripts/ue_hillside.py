"""Lake hillsides: scanned forest floor + cliff rock on the outer 'ground' mesh, and conifers on the bare banks.

The 'ground' mesh (320 m, heights -5..97 m) used the flat game grass texture through M_LodgeOpaque and read as
green felt. M_LodgeHillside blends Megascans Mossy Forest Floor (top projection) on gentle slopes with Rock Cliff
(wall projection, so 45-60 deg banks do not stretch) on steep ones. Mesh vertex colour is not used: the glTF
import drops it. Without the Fab surfaces MI_ground keeps the game texture (see ue_materials.build_all_materials).
"""
import base64
import math
import struct

import unreal
import ue_common as uc
from ue_env_materials import MAT_DIR, MEL, _c1, _c3, _clamp, _connect, _connect_prop, _expr, _get_or_create_mat, _lerp, _mask, _op, _tex, _vec

FLOOR_TILE_CM = 380.0
ROCK_TILE_CM = 1000.0
ROCK_TILE2_CM = 2300.0
MACRO_TILE_CM = 6000.0
ROCK_NZ_FULL, ROCK_NZ_NONE = 0.50, 0.62       # world normal Z: full rock below (~60 deg), no rock above (~52 deg)
ROCK_TINT = (0.52, 0.53, 0.55, 1.0)          # Rock Cliff albedo is pale tan; grey it towards the mountain rock
FLOOR_TINT = (0.85, 0.92, 0.80, 1.0)         # slightly mossier and darker than the playable forest floor
WATERLINE_CM, WATERLINE_FADE_CM = -120.0, 260.0   # lake surface (game y -1.2 m) and the damp band above it
WET_GLOSS_CM, WET_ROUGHNESS = 75.0, 0.30         # only the bottom 75 cm is glossy wet; the rest of the band is just damp

ADD = unreal.MaterialExpressionAdd
SUB = unreal.MaterialExpressionSubtract
MUL = unreal.MaterialExpressionMultiply
DIV = unreal.MaterialExpressionDivide
APPEND = unreal.MaterialExpressionAppendVector


def _uv(mat, u, v, tile_cm, x, y):
    return _op(mat, DIV, (_op(mat, APPEND, u, v, x, y), ""), (_c1(mat, tile_cm, x, y + 60), ""), x + 140, y)


def _ramp(mat, src, lo, hi, x, y):
    """saturate((src - lo) / (hi - lo))"""
    return _clamp(mat, (_op(mat, DIV, (_op(mat, SUB, src, (_c1(mat, lo, x, y + 60), ""), x + 100, y), ""), (_c1(mat, hi - lo, x + 100, y + 60), ""), x + 200, y), ""), 0, 1, x + 300, y)


def build_hillside_master(floor_alb, floor_nrm, rock_alb, rock_nrm):
    mat = _get_or_create_mat("M_LodgeHillside")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    color, normal = unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL

    wpos = _expr(mat, unreal.MaterialExpressionWorldPosition, -2000, 0)
    px, py, pz = (_mask(mat, (wpos, ""), **{c: True}, x=-1800, y=i * 120) for i, c in enumerate("rgb"))
    nrm_z = _mask(mat, (_expr(mat, unreal.MaterialExpressionVertexNormalWS, -2000, 500), ""), b=True, x=-1800, y=500)
    px_p_py = _op(mat, ADD, (px, ""), (py, ""), -1600, 0)
    px_m_py = _op(mat, SUB, (px, ""), (py, ""), -1600, 120)

    uv_top = _uv(mat, (px, ""), (py, ""), FLOOR_TILE_CM, -1400, -400)
    uv_wall = _uv(mat, (px_p_py, ""), (pz, ""), ROCK_TILE_CM, -1400, -200)
    uv_wall2 = _uv(mat, (px_m_py, ""), (pz, ""), ROCK_TILE2_CM, -1400, 0)
    uv_macro = _uv(mat, (px, ""), (py, ""), MACRO_TILE_CM, -1400, 200)

    f_alb = _tex(mat, "FloorTex", floor_alb, color, -1100, -500)
    f_nrm = _tex(mat, "FloorNormal", floor_nrm, normal, -1100, -340)
    r_alb = _tex(mat, "RockTex", rock_alb, color, -1100, -180)
    r_alb2 = _tex(mat, "RockTex2", rock_alb, color, -1100, -20)
    r_nrm = _tex(mat, "RockNormal", rock_nrm, normal, -1100, 140)
    macro = _tex(mat, "MacroTex", rock_alb, color, -1100, 300)
    for uv, tex in ((uv_top, f_alb), (uv_top, f_nrm), (uv_wall, r_alb), (uv_wall2, r_alb2), (uv_wall, r_nrm), (uv_macro, macro)):
        _connect(uv, "", tex, "UVs")

    # Rock where the slope is steep; the rock texture jitters the edge so it follows cracks, not a contour line.
    jitter = _op(mat, MUL, (_op(mat, SUB, (r_alb2, "R"), (_c1(mat, 0.5, -900, 560), ""), -800, 520), ""), (_c1(mat, 0.14, -800, 600), ""), -700, 520)
    nz_j = _op(mat, ADD, (nrm_z, ""), (jitter, ""), -600, 500)
    flat = _ramp(mat, (nz_j, ""), ROCK_NZ_FULL, ROCK_NZ_NONE, -500, 500)
    rock_w = _op(mat, SUB, (_c1(mat, 1.0, -150, 560), ""), (flat, ""), -100, 500)

    rock_col = _op(mat, MUL, (_lerp(mat, (r_alb, "RGB"), (r_alb2, "RGB"), (_c1(mat, 0.5, -800, -60), ""), -700, -120), ""), (_vec(mat, "RockTint", ROCK_TINT, -700, 0), "RGB"), -500, -100)
    floor_col = _op(mat, MUL, (f_alb, "RGB"), (_vec(mat, "FloorTint", FLOOR_TINT, -700, -340), "RGB"), -500, -400)
    surf = _lerp(mat, (floor_col, ""), (rock_col, ""), (rock_w, ""), -200, -250)

    macro_v = _lerp(mat, (_c1(mat, 0.78, -800, 300), ""), (_c1(mat, 1.12, -800, 360), ""), (_ramp(mat, (macro, "G"), 0.25, 0.55, -900, 420), ""), -400, 320)
    damp = _lerp(mat, (_c1(mat, 0.62, -800, 760), ""), (_c1(mat, 1.0, -800, 820), ""), (_ramp(mat, (pz, ""), WATERLINE_CM, WATERLINE_CM + WATERLINE_FADE_CM, -900, 700), ""), -400, 740)
    shade = _op(mat, MUL, (macro_v, ""), (damp, ""), -200, 500)
    _connect_prop(_op(mat, MUL, (surf, ""), (shade, ""), 0, -100), "", unreal.MaterialProperty.MP_BASE_COLOR)

    nrm = _lerp(mat, (f_nrm, "RGB"), (r_nrm, "RGB"), (rock_w, ""), -200, 100)
    _connect_prop(_lerp(mat, (_c3(mat, (0.0, 0.0, 1.0), -200, 220), ""), (nrm, ""), (_c1(mat, 0.85, -200, 280), ""), 0, 150), "", unreal.MaterialProperty.MP_NORMAL)
    base_rgh = _lerp(mat, (_c1(mat, 0.92, -200, 360), ""), (_c1(mat, 0.82, -200, 420), ""), (rock_w, ""), 0, 360)
    dry = _ramp(mat, (pz, ""), WATERLINE_CM, WATERLINE_CM + WET_GLOSS_CM, -400, 900)
    _connect_prop(_lerp(mat, (_c1(mat, WET_ROUGHNESS, 100, 460), ""), (base_rgh, ""), (dry, ""), 200, 400), "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_LodgeHillside", only_if_is_dirty=False)
    return mat


# --- Conifers on the bare lake banks -------------------------------------------------------------------------------
# Game coordinates (metres). The playable area is lodge_data["bounds"]; the lake is lodge_data["water"].
BANK_REGIONS = ((-115.0, -55.0, -158.0, -48.0), (55.0, 115.0, -158.0, -48.0))   # x0, x1, z0, z1 per lake flank
RIDGE_RADIUS_M = (95.0, 150.0)            # outer ring beside and behind the playable area, away from the lake
BANK_TREES, RIDGE_TREES = 56, 34
CELL_M = 5.5                              # candidate grid spacing (jittered)
MAX_SLOPE_DEG = 48.0
MIN_SPACING_M = 6.0
WATER_CLEARANCE_M = 1.0
SINK_CM = 60.0                            # roots the trunk into the slope
SCALE_RANGE = (0.9, 1.4)
CONIFERS = ("spruce0", "pine0", "pine1")
SEED = 4242


def _hash01(ix, iz, salt):
    h = ((ix * 374761393) ^ (iz * 668265263) ^ ((SEED + salt) * 1013904223)) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFFFFFF) / 4294967296.0


class _HeightField:
    """Bilinear sampler over lodge_data["height"], decoded once (ue_common.sample_height decodes per call)."""

    def __init__(self, hd):
        self.n, self.x0, self.z0, self.size = hd["n"], hd["x0"], hd["z0"], hd["size"]
        self.vals = struct.unpack(f"<{self.n * self.n}f", base64.b64decode(hd["data"]))
        self.inv = (self.n - 1) / self.size

    def at(self, x, z):
        n = self.n
        fx = max(0.0, min(n - 1.001, (x - self.x0) * self.inv))
        fz = max(0.0, min(n - 1.001, (z - self.z0) * self.inv))
        i, j = int(fx), int(fz)
        u, v = fx - i, fz - j
        k = j * n + i
        a = self.vals[k] * (1.0 - u) + self.vals[k + 1] * u
        b = self.vals[k + n] * (1.0 - u) + self.vals[k + n + 1] * u
        return a * (1.0 - v) + b * v

    def slope_deg(self, x, z, d=1.5):
        gx = (self.at(x + d, z) - self.at(x - d, z)) / (2 * d)
        gz = (self.at(x, z + d) - self.at(x, z - d)) / (2 * d)
        return math.degrees(math.atan(math.hypot(gx, gz)))


def _in_bounds(x, z, box):
    return box["x0"] <= x <= box["x1"] and box["z0"] <= z <= box["z1"]


def _candidates(x0, x1, z0, z1, salt):
    nx, nz = int((x1 - x0) / CELL_M), int((z1 - z0) / CELL_M)
    for ix in range(nx):
        for iz in range(nz):
            x = x0 + (ix + _hash01(ix, iz, salt)) * CELL_M
            z = z0 + (iz + _hash01(ix, iz, salt + 1)) * CELL_M
            yield _hash01(ix, iz, salt + 2), x, z


def _pick(cands, count, hf, lodge_data, taken):
    """Deterministic: candidates in hash order, keeping those that pass the terrain and spacing filters."""
    min_y = lodge_data["water"]["y"] + WATER_CLEARANCE_M
    picked = []
    for _, x, z in sorted(cands):
        if len(picked) >= count:
            break
        if _in_bounds(x, z, lodge_data["bounds"]) or hf.at(x, z) < min_y or hf.slope_deg(x, z) > MAX_SLOPE_DEG:
            continue
        if any((x - tx) ** 2 + (z - tz) ** 2 < MIN_SPACING_M ** 2 for tx, tz in taken):
            continue
        taken.append((x, z))
        picked.append((x, z))
    return picked


def _surface_ue(world, unpack_hit_fn, hf, x, z):
    """Ground point under (x, z) in UE space: a trace onto the real mesh, falling back to the height field."""
    y = hf.at(x, z)
    hit = unreal.SystemLibrary.line_trace_single(
        world, uc.game_to_ue_pos(x, y + 8.0, z), uc.game_to_ue_pos(x, y - 8.0, z),
        unreal.TraceTypeQuery.ECC_VISIBILITY, False, [], unreal.DrawDebugTrace.NONE, True)
    if hit is not None:
        blocking, _, pt = unpack_hit_fn(hit)
        if blocking:
            return pt
    return uc.game_to_ue_pos(x, y, z)


def add_bank_trees(world, hism_map, unpack_hit_fn, lodge_data):
    """Adds conifers to the existing tree HISMs (no new draw calls), biased onto the two lake flanks."""
    models = [m for m in CONIFERS if m in hism_map]
    if not models:
        unreal.log_warning("CEDAR: bank_trees skipped (no conifer HISMs)")
        return 0
    hf = _HeightField(lodge_data["height"])
    taken = [(t["x"], t["z"]) for t in lodge_data["foliage"]["trees"]]
    spots = []
    per_bank = BANK_TREES // len(BANK_REGIONS)
    for i, (x0, x1, z0, z1) in enumerate(BANK_REGIONS):
        spots += _pick(_candidates(x0, x1, z0, z1, 10 * i), per_bank, hf, lodge_data, taken)
    r0, r1 = RIDGE_RADIUS_M
    ring = [c for c in _candidates(-r1, r1, -48.0, r1, 100) if r0 <= math.hypot(c[1], c[2]) <= r1]
    spots += _pick(ring, RIDGE_TREES + BANK_TREES - len(spots), hf, lodge_data, taken)   # unused bank budget too

    for n, (x, z) in enumerate(spots):
        pt = _surface_ue(world, unpack_hit_fn, hf, x, z)
        sc = SCALE_RANGE[0] + _hash01(n, 7, 20) * (SCALE_RANGE[1] - SCALE_RANGE[0])
        rot = unreal.Rotator(roll=0.0, pitch=0.0, yaw=_hash01(n, 7, 21) * 360.0)
        model = models[int(_hash01(n, 7, 22) * len(models)) % len(models)]
        hism_map[model].add_instance(unreal.Transform(unreal.Vector(pt.x, pt.y, pt.z - SINK_CM), rot, uc.game_to_ue_scale(sc, sc, sc)), True)
    unreal.log_warning(f"CEDAR: bank_trees added={len(spots)} (banks target {BANK_TREES}, ridges target {RIDGE_TREES})")
    return len(spots)
