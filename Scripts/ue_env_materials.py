"""Environment master materials (Mountain, Terrain Splat, Water) for Cedar Lodge."""
import unreal

MAT_DIR = "/Game/CedarLodge/Materials"
MEL = unreal.MaterialEditingLibrary


def _get_or_create_mat(name):
    path = f"{MAT_DIR}/{name}"
    mat = unreal.EditorAssetLibrary.load_asset(path)
    if mat is None:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    MEL.delete_all_material_expressions(mat)
    return mat


def _expr(mat, cls, x, y):
    return MEL.create_material_expression(mat, cls, x, y)


def _connect(src, out_name, dst, in_name):
    if not MEL.connect_material_expressions(src, out_name, dst, in_name):
        raise RuntimeError(f"Connect failed: {src.get_class().get_name()}.{out_name} -> {dst.get_class().get_name()}.{in_name}")


def _connect_prop(src, out_name, prop):
    if not MEL.connect_material_property(src, out_name, prop):
        raise RuntimeError(f"Prop connect failed: {src.get_class().get_name()}.{out_name} -> {prop}")


def _tex(mat, name, tex, stype, x, y):
    n = _expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("texture", tex)
    n.set_editor_property("sampler_type", stype)
    return n


def _vec(mat, name, rgba, x, y):
    n = _expr(mat, unreal.MaterialExpressionVectorParameter, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("default_value", unreal.LinearColor(*rgba))
    return n


def _c1(mat, v, x, y):
    n = _expr(mat, unreal.MaterialExpressionConstant, x, y)
    n.set_editor_property("r", float(v))
    return n


def _c2(mat, r, g, x, y):
    n = _expr(mat, unreal.MaterialExpressionConstant2Vector, x, y)
    n.set_editor_property("r", float(r))
    n.set_editor_property("g", float(g))
    return n


def _c3(mat, rgb, x, y):
    n = _expr(mat, unreal.MaterialExpressionConstant3Vector, x, y)
    n.set_editor_property("constant", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))
    return n


def _mask(mat, src, r=False, g=False, b=False, x=0, y=0):
    n = _expr(mat, unreal.MaterialExpressionComponentMask, x, y)
    n.set_editor_property("r", r); n.set_editor_property("g", g); n.set_editor_property("b", b); n.set_editor_property("a", False)
    _connect(src[0], src[1], n, "")
    return n


def _op(mat, cls, a, b, x, y):
    n = _expr(mat, cls, x, y)
    _connect(a[0], a[1], n, "A"); _connect(b[0], b[1], n, "B")
    return n


def _lerp(mat, a, b, alpha, x, y):
    n = _expr(mat, unreal.MaterialExpressionLinearInterpolate, x, y)
    _connect(a[0], a[1], n, "A"); _connect(b[0], b[1], n, "B"); _connect(alpha[0], alpha[1], n, "Alpha")
    return n


def _clamp(mat, src, mn=0.0, mx=1.0, x=0, y=0):
    n = _expr(mat, unreal.MaterialExpressionClamp, x, y)
    n.set_editor_property("min_default", float(mn)); n.set_editor_property("max_default", float(mx))
    _connect(src[0], src[1], n, "")
    return n


def _rot90_uv(mat, wpos, tile_cm, off_x, off_y, x, y):
    wx = _mask(mat, (wpos, ""), r=True, x=x - 360, y=y)
    wy = _mask(mat, (wpos, ""), g=True, x=x - 360, y=y + 90)
    neg_wx = _op(mat, unreal.MaterialExpressionMultiply, (wx, ""), (_c1(mat, -1.0, x - 240, y), ""), x - 140, y)
    swapped = _op(mat, unreal.MaterialExpressionAppendVector, (wy, ""), (neg_wx, ""), x, y + 40)
    scaled = _op(mat, unreal.MaterialExpressionDivide, (swapped, ""), (_c1(mat, tile_cm, x + 120, y + 120), ""), x + 180, y + 40)
    return _op(mat, unreal.MaterialExpressionAdd, (scaled, ""), (_c2(mat, off_x, off_y, x + 280, y + 120), ""), x + 360, y + 40)


def build_mountain_master(rock_alb, rock_nrm):
    mat = _get_or_create_mat("M_LodgeMountain")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    mat.set_editor_property("two_sided", False)

    wpos = _expr(mat, unreal.MaterialExpressionWorldPosition, -1700, -200)
    wnrm = _expr(mat, unreal.MaterialExpressionVertexNormalWS, -1700, 220)
    pos_x = _mask(mat, (wpos, ""), r=True, x=-1480, y=-560)
    pos_y = _mask(mat, (wpos, ""), g=True, x=-1480, y=-440)
    pos_z = _mask(mat, (wpos, ""), b=True, x=-1480, y=40)
    nrm_z = _mask(mat, (wnrm, ""), b=True, x=-1480, y=220)

    px_p_py = _op(mat, unreal.MaterialExpressionAdd, (pos_x, ""), (pos_y, ""), -1320, -520)
    px_m_py = _op(mat, unreal.MaterialExpressionSubtract, (pos_x, ""), (pos_y, ""), -1320, -340)
    uv_macro = _op(mat, unreal.MaterialExpressionAppendVector, (_op(mat, unreal.MaterialExpressionDivide, (px_p_py, ""), (_c1(mat, 28000.0, -1180, -640), ""), -1040, -580), ""), (_op(mat, unreal.MaterialExpressionDivide, (pos_z, ""), (_c1(mat, 18000.0, -1180, -540), ""), -1040, -490), ""), -860, -540)
    uv_med = _rot90_uv(mat, wpos, 14000.0, 0.31, 0.67, -1240, -380)
    uv_streak = _op(mat, unreal.MaterialExpressionAppendVector, (_op(mat, unreal.MaterialExpressionDivide, (px_m_py, ""), (_c1(mat, 6500.0, -1180, -260), ""), -1040, -240), ""), (_op(mat, unreal.MaterialExpressionDivide, (pos_z, ""), (_c1(mat, 38000.0, -1180, -160), ""), -1040, -140), ""), -860, -200)
    uv_strata = _op(mat, unreal.MaterialExpressionAppendVector, (_op(mat, unreal.MaterialExpressionDivide, (px_p_py, ""), (_c1(mat, 36000.0, -1180, -760), ""), -1040, -720), ""), (_op(mat, unreal.MaterialExpressionDivide, (pos_z, ""), (_c1(mat, 6200.0, -1180, -660), ""), -1040, -640), ""), -860, -680)

    r_alb = _tex(mat, "RockTex", rock_alb, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -660, -520)
    r_med = _tex(mat, "RockTex2", rock_alb, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -660, -360)
    r_str = _tex(mat, "RockStrataTex", rock_alb, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -660, -700)
    r_stk = _tex(mat, "RockStreakTex", rock_alb, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -660, -180)
    r_nrm = _tex(mat, "RockNormal", rock_nrm, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -660, -20)
    _connect(uv_macro, "", r_alb, "UVs"); _connect(uv_med, "", r_med, "UVs")
    _connect(uv_strata, "", r_str, "UVs"); _connect(uv_streak, "", r_stk, "UVs"); _connect(uv_macro, "", r_nrm, "UVs")

    rock_mix = _lerp(mat, (r_alb, "RGB"), (r_med, "RGB"), (_c1(mat, 0.42, -460, -440), ""), -340, -460)
    strata_mod = _lerp(mat, (_c1(mat, 0.68, -460, -720), ""), (_c1(mat, 1.32, -460, -640), ""), (r_str, "R"), -280, -660)
    streak_mod = _lerp(mat, (_c1(mat, 0.58, -460, -220), ""), (_c1(mat, 1.24, -460, -140), ""), (r_stk, "G"), -280, -200)
    steep = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionSubtract, (_c1(mat, 0.78, -560, 120), ""), (nrm_z, ""), -420, 140), ""), (_c1(mat, 0.45, -420, 220), ""), -280, 160), ""), 0, 1, -160, 160)
    crev_n = _lerp(mat, (_c1(mat, 0.52, -300, -40), ""), (_c1(mat, 1.05, -300, 40), ""), (r_stk, "R"), -160, 0)
    crevice = _lerp(mat, (_c1(mat, 1.0, -160, 80), ""), (crev_n, ""), (steep, ""), -20, 40)

    wl_d = _lerp(mat, (_c1(mat, 0.42, -80, -340), ""), (_c1(mat, 1.0, -80, -280), ""), (_clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (pos_z, ""), (_c1(mat, 450.0, -240, -320), ""), -140, -320), ""), 0, 1, -20, -320), ""), 100, -310)
    rock_raw = _op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionMultiply, (rock_mix, ""), (strata_mod, ""), -140, -520), ""), (_op(mat, unreal.MaterialExpressionMultiply, (streak_mod, ""), (crevice, ""), -20, -180), ""), 80, -380)
    rock_col = _op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionMultiply, (rock_raw, ""), (_vec(mat, "RockTint", (0.36, 0.39, 0.44, 1.0), -100, -280), "RGB"), 160, -340), ""), (wl_d, ""), 240, -340)

    pos_z_for = _op(mat, unreal.MaterialExpressionAdd, (pos_z, ""), (_op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionSubtract, (r_stk, "G"), (_c1(mat, 0.5, -1160, -60), ""), -1020, -60), ""), (_c1(mat, 2400.0, -1020, 0), ""), -880, -40), ""), -740, -20)
    for_h = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionSubtract, (_c1(mat, 5200.0, -1100, 40), ""), (pos_z_for, ""), -620, 20), ""), (_c1(mat, 1400.0, -620, 100), ""), -480, 40), ""), 0, 1, -360, 40)
    for_s = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionSubtract, (nrm_z, ""), (_c1(mat, 0.22, -1100, 160), ""), -900, 140), ""), (_c1(mat, 0.25, -900, 240), ""), -700, 160), ""), 0, 1, -520, 160)
    forest_m = _op(mat, unreal.MaterialExpressionMultiply, (for_h, ""), (for_s, ""), -240, 100)
    for_v1 = _lerp(mat, (_c1(mat, 0.55, -340, -120), ""), (_c1(mat, 1.45, -340, -50), ""), (r_stk, "R"), -180, -90)
    for_v2 = _lerp(mat, (_c1(mat, 0.75, -340, 10), ""), (_c1(mat, 1.20, -340, 60), ""), (r_str, "G"), -180, 20)
    for_var = _op(mat, unreal.MaterialExpressionMultiply, (for_v1, ""), (for_v2, ""), -60, -40)
    forest_col = _op(mat, unreal.MaterialExpressionMultiply, (_vec(mat, "ForestTint", (0.015, 0.032, 0.020, 1.0), -220, -180), "RGB"), (for_var, ""), 40, -120)

    snw_jit = _op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionSubtract, (r_str, "R"), (_c1(mat, 0.5, -1140, 260), ""), -980, 260), ""), (_c1(mat, 3200.0, -980, 320), ""), -840, 280)
    pos_z_snw = _op(mat, unreal.MaterialExpressionAdd, (pos_z, ""), (snw_jit, ""), -700, 280)
    snw_h = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionSubtract, (pos_z_snw, ""), (_c1(mat, 14000.0, -700, 360), ""), -560, 320), ""), (_c1(mat, 6500.0, -560, 400), ""), -420, 340), ""), 0, 1, -280, 340)
    snw_s = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionSubtract, (nrm_z, ""), (_c1(mat, 0.42, -1100, 480), ""), -900, 460), ""), (_c1(mat, 0.28, -900, 540), ""), -700, 480), ""), 0, 1, -520, 480)
    snow_m = _op(mat, unreal.MaterialExpressionMultiply, (snw_h, ""), (snw_s, ""), -160, 400)

    c_rf = _lerp(mat, (rock_col, ""), (forest_col, ""), (forest_m, ""), 280, -180)
    c_out = _lerp(mat, (c_rf, ""), (_vec(mat, "SnowTint", (0.80, 0.84, 0.90, 1.0), 120, 40), "RGB"), (snow_m, ""), 420, -80)
    _connect_prop(c_out, "", unreal.MaterialProperty.MP_BASE_COLOR)
    _connect_prop(_lerp(mat, (_c1(mat, 0.92, 240, 340), ""), (_c1(mat, 0.65, 240, 420), ""), (snow_m, ""), 400, 360), "", unreal.MaterialProperty.MP_ROUGHNESS)
    _connect_prop(_c1(mat, 0.0, 400, 460), "", unreal.MaterialProperty.MP_METALLIC)
    _connect_prop(_lerp(mat, (_c3(mat, (0.0, 0.0, 1.0), -260, 560), ""), (r_nrm, "RGB"), (_c1(mat, 0.32, -260, 640), ""), 120, 580), "", unreal.MaterialProperty.MP_NORMAL)
    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_LodgeMountain", only_if_is_dirty=False)
    return mat


# Tiling (cm per texture repeat) and colour corrections tuned for the game's own terrain textures.
DEFAULT_TERRAIN_LOOK = {
    "grass_tile": 230.0, "grass_tile2": 580.0,
    "soil_tile": 200.0, "soil_tint": (0.85, 0.78, 0.68),
    "gravel_tile": 90.0, "gravel_tile2": 245.0, "gravel_keep": 0.38,   # keep < 1 darkens/cools the gravel texture
    "gravel_tint": (1.0, 1.0, 1.0),
    "rock_tile": 300.0,
}


LITTER_BLEND = 0.85   # how far canopy ground turns to forest-floor litter (0.55 was barely visible in captures)
LITTER_TINT = (0.72, 0.62, 0.50)   # browner duff: the scanned forest floor alone reads as green moss under shade
MUD_BLEND = 0.7      # the wet shore band also turns to that duff (mud), so grass no longer runs into the water


def _ground_mask_terms(mat, masks_tex, splat_uv, gravel_w, soil_alb, soil_nrm, rk_mac):
    """Forest-floor and shoreline terms from ground_masks.png (see Scripts/make_ground_masks.py).

    Returns (litter_or_mud_blend, duff_albedo, soil_nrm, albedo_mul, wet, ao_mul). Canopy litter skips the gravel yard.
    """
    gm = _tex(mat, "GroundMasks", masks_tex, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, -800, -560)
    _connect(splat_uv, "", gm, "UVs")
    MUL = unreal.MaterialExpressionMultiply
    non_gravel = _op(mat, unreal.MaterialExpressionSubtract, (_c1(mat, 1.0, -600, -640), ""), (gravel_w, ""), -480, -640)
    litter = _op(mat, MUL, (_op(mat, MUL, (gm, "R"), (_c1(mat, LITTER_BLEND, -600, -720), ""), -480, -720), ""), (non_gravel, ""), -360, -680)
    soil_dark = _op(mat, MUL, soil_alb, (_c3(mat, LITTER_TINT, -600, -800), ""), -480, -800)
    wet = _clamp(mat, (_op(mat, MUL, (gm, "G"), (_lerp(mat, (_c1(mat, 0.75, -600, -900), ""), (_c1(mat, 1.25, -600, -860), ""), (rk_mac, "R"), -480, -880), ""), -360, -880), ""), 0, 1, -240, -880)
    canopy_d = _lerp(mat, (_c1(mat, 1.0, -240, -560), ""), (_c1(mat, 0.80, -240, -520), ""), (gm, "R"), -120, -560)
    trunk_d = _lerp(mat, (_c1(mat, 1.0, -240, -480), ""), (_c1(mat, 0.72, -240, -440), ""), (gm, "B"), -120, -480)
    wet_d = _lerp(mat, (_c1(mat, 1.0, -240, -400), ""), (_c1(mat, 0.55, -240, -360), ""), (wet, ""), -120, -400)
    alb_mul = _op(mat, MUL, (_op(mat, MUL, (canopy_d, ""), (trunk_d, ""), 0, -520), ""), (wet_d, ""), 120, -460)
    ao_c = _lerp(mat, (_c1(mat, 1.0, -240, -300), ""), (_c1(mat, 0.70, -240, -260), ""), (gm, "R"), -120, -300)
    ao_t = _lerp(mat, (_c1(mat, 1.0, -240, -220), ""), (_c1(mat, 0.55, -240, -180), ""), (gm, "B"), -120, -220)
    mud = _op(mat, MUL, (wet, ""), (_c1(mat, MUD_BLEND, -240, -960), ""), -120, -940)
    blend = _clamp(mat, (_op(mat, unreal.MaterialExpressionAdd, (litter, ""), (mud, ""), 0, -800), ""), 0, 1, 120, -800)
    return blend, soil_dark, soil_nrm, alb_mul, wet, _op(mat, MUL, (ao_c, ""), (ao_t, ""), 0, -260)


def build_terrain_master(splat_tex, macro_tex, macro_orm, layers, look=None, masks_tex=None):
    """layers: {"grass"|"soil"|"gravel"|"rock": (albedo, normal)}, optional "gravel2" for the second gravel sample.
    masks_tex: optional ground_masks.png (canopy litter, wet shore, trunk-base darkening)."""
    look = {**DEFAULT_TERRAIN_LOOK, **(look or {})}
    mat = _get_or_create_mat("M_LodgeTerrain")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    mat.set_editor_property("two_sided", False)

    wpos = _expr(mat, unreal.MaterialExpressionWorldPosition, -1800, 0)
    wpos_xy = _mask(mat, (wpos, ""), r=True, g=True, x=-1600, y=0)
    splat_uv = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionAdd, (wpos_xy, ""), (_c2(mat, 8800.0, 8800.0, -1550, -300), ""), -1350, -250), ""), (_c1(mat, 17600.0, -1350, -140), ""), -1150, -220), ""), 0, 1, -980, -220)
    splat = _tex(mat, "SplatTex", splat_tex, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, -800, -260)
    _connect(splat_uv, "", splat, "UVs")

    # Dusty soil shoulder along gravel-to-grass border: G' = G + B * (1 - B) * 1.4
    one_m_b = _op(mat, unreal.MaterialExpressionSubtract, (_c1(mat, 1.0, -640, -420), ""), (splat, "B"), -520, -400)
    shoulder = _op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionMultiply, (splat, "B"), (one_m_b, ""), -380, -400), ""), (_c1(mat, 1.4, -380, -320), ""), -260, -380)
    g_boost = _op(mat, unreal.MaterialExpressionAdd, (splat, "G"), (shoulder, ""), -140, -340)
    w_sum = _clamp(mat, (_op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionAdd, (splat, "R"), (g_boost, ""), -40, -360), ""), (_op(mat, unreal.MaterialExpressionAdd, (splat, "B"), (splat, "A"), -40, -240), ""), 80, -300), ""), 0.001, 6.0, 200, -300)
    weights = [
        _op(mat, unreal.MaterialExpressionDivide, (splat, "R"), (w_sum, ""), 340, -400),
        _op(mat, unreal.MaterialExpressionDivide, (g_boost, ""), (w_sum, ""), 340, -320),
        _op(mat, unreal.MaterialExpressionDivide, (splat, "B"), (w_sum, ""), 340, -240),
        _op(mat, unreal.MaterialExpressionDivide, (splat, "A"), (w_sum, ""), 340, -160),
    ]

    uv_gr1 = _op(mat, unreal.MaterialExpressionDivide, (wpos_xy, ""), (_c1(mat, look["grass_tile"], -1300, 40), ""), -1120, 40)
    uv_gr2 = _rot90_uv(mat, wpos, look["grass_tile2"], 0.29, 0.63, -1480, 160)
    gr_a1 = _tex(mat, "GrassAlb", layers["grass"][0], unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -900, 20)
    gr_a2 = _tex(mat, "GrassAlb2", layers["grass"][0], unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -900, 160)
    gr_n1 = _tex(mat, "GrassNrm", layers["grass"][1], unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -900, 300)
    _connect(uv_gr1, "", gr_a1, "UVs"); _connect(uv_gr2, "", gr_a2, "UVs"); _connect(uv_gr1, "", gr_n1, "UVs")
    grass_alb = _op(mat, unreal.MaterialExpressionMultiply, (_lerp(mat, (gr_a1, "RGB"), (gr_a2, "RGB"), (_c1(mat, 0.45, -680, 140), ""), -540, 80), ""), (_c3(mat, (0.85, 0.92, 0.78), -540, 200), ""), -360, 80)

    uv_so = _op(mat, unreal.MaterialExpressionDivide, (wpos_xy, ""), (_c1(mat, look["soil_tile"], -1300, 440), ""), -1120, 440)
    so_a = _tex(mat, "SoilAlb", layers["soil"][0], unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -900, 440)
    so_n = _tex(mat, "SoilNrm", layers["soil"][1], unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -900, 580)
    _connect(uv_so, "", so_a, "UVs"); _connect(uv_so, "", so_n, "UVs")
    soil_alb = _op(mat, unreal.MaterialExpressionMultiply, (so_a, "RGB"), (_c3(mat, look["soil_tint"], -680, 520), ""), -480, 460)

    uv_gv1 = _op(mat, unreal.MaterialExpressionDivide, (wpos_xy, ""), (_c1(mat, look["gravel_tile"], -1300, 720), ""), -1120, 720)
    uv_gv2 = _rot90_uv(mat, wpos, look["gravel_tile2"], 0.37, 0.71, -1480, 840)
    gv_a1 = _tex(mat, "GravelAlb", layers["gravel"][0], unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -900, 700)
    gv_a2 = _tex(mat, "GravelAlb2", layers.get("gravel2", layers["gravel"])[0], unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -900, 840)
    gv_n1 = _tex(mat, "GravelNrm", layers["gravel"][1], unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -900, 980)
    _connect(uv_gv1, "", gv_a1, "UVs"); _connect(uv_gv2, "", gv_a2, "UVs"); _connect(uv_gv1, "", gv_n1, "UVs")
    uv_rk = _op(mat, unreal.MaterialExpressionDivide, (wpos_xy, ""), (_c1(mat, look["rock_tile"], -1300, 1140), ""), -1120, 1140)
    uv_gmac = _op(mat, unreal.MaterialExpressionDivide, (wpos_xy, ""), (_c1(mat, 1800.0, -1300, 1260), ""), -1120, 1260)
    rk_a = _tex(mat, "RockAlb", layers["rock"][0], unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -900, 1140)
    rk_mac = _tex(mat, "RockAlbMacro", layers["rock"][0], unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -900, 1280)
    rk_n = _tex(mat, "RockNrm", layers["rock"][1], unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -900, 1420)
    _connect(uv_rk, "", rk_a, "UVs"); _connect(uv_gmac, "", rk_mac, "UVs"); _connect(uv_rk, "", rk_n, "UVs")

    gv_mix = _lerp(mat, (gv_a1, "RGB"), (gv_a2, "RGB"), (_c1(mat, 0.48, -680, 820), ""), -540, 760)
    gv_cool = _lerp(mat, (_c3(mat, (0.088, 0.086, 0.082), -540, 680), ""), (gv_mix, ""), (_c1(mat, look["gravel_keep"], -540, 860), ""), -360, 760)
    gv_macro = _lerp(mat, (_c1(mat, 0.80, -540, 960), ""), (_c1(mat, 1.16, -540, 1040), ""), (rk_mac, "R"), -360, 960)
    gravel_alb = _op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionMultiply, (gv_cool, ""), (gv_macro, ""), -260, 820), ""), (_c3(mat, look["gravel_tint"], -260, 900), ""), -180, 820)
    gravel_nrm = _lerp(mat, (_c3(mat, (0.0, 0.0, 1.0), -540, 1120), ""), (gv_n1, "RGB"), (_c1(mat, 0.28, -540, 1200), ""), -340, 1140)

    alb_list = [(grass_alb, ""), (soil_alb, ""), (gravel_alb, ""), (rk_a, "RGB")]
    nrm_list = [(gr_n1, "RGB"), (so_n, "RGB"), (gravel_nrm, ""), (rk_n, "RGB")]
    rgh_vals = [0.94, 0.90, 0.88, 0.78]
    wa = [_op(mat, unreal.MaterialExpressionMultiply, alb_list[i], (weights[i], ""), 480, 80 + i * 110) for i in range(4)]
    wn = [_op(mat, unreal.MaterialExpressionMultiply, nrm_list[i], (weights[i], ""), 480, 560 + i * 110) for i in range(4)]
    wr = [_op(mat, unreal.MaterialExpressionMultiply, (_c1(mat, rgh_vals[i], 320, 1040 + i * 80), ""), (weights[i], ""), 480, 1040 + i * 80) for i in range(4)]

    sum_alb = _op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionAdd, (wa[0], ""), (wa[1], ""), 680, 120), ""), (_op(mat, unreal.MaterialExpressionAdd, (wa[2], ""), (wa[3], ""), 680, 320), ""), 860, 220)
    sum_nrm = _op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionAdd, (wn[0], ""), (wn[1], ""), 680, 600), ""), (_op(mat, unreal.MaterialExpressionAdd, (wn[2], ""), (wn[3], ""), 680, 800), ""), 860, 700)
    sum_rgh = _op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionAdd, (wr[0], ""), (wr[1], ""), 680, 1060), ""), (_op(mat, unreal.MaterialExpressionAdd, (wr[2], ""), (wr[3], ""), 680, 1200), ""), 860, 1120)

    orm = _tex(mat, "MacroORM", macro_orm, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, 1140, 1180)
    ao = (orm, "R")
    if masks_tex is not None:
        litter, soil_dark, soil_n, alb_mul, wet, ao_mul = _ground_mask_terms(mat, masks_tex, splat_uv, weights[2], (soil_alb, ""), (so_n, "RGB"), rk_mac)
        sum_alb = _op(mat, unreal.MaterialExpressionMultiply, (_lerp(mat, (sum_alb, ""), (soil_dark, ""), (litter, ""), 980, 160), ""), (alb_mul, ""), 1100, 200)
        sum_nrm = _lerp(mat, (sum_nrm, ""), soil_n, (litter, ""), 980, 700)
        sum_rgh = _lerp(mat, (sum_rgh, ""), (_c1(mat, 0.28, 900, 1240), ""), (wet, ""), 980, 1160)
        ao = (_op(mat, unreal.MaterialExpressionMultiply, (orm, "R"), (ao_mul, ""), 1280, 1180), "")

    macro = _tex(mat, "MacroTex", macro_tex, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, 660, -140)
    macro_s = _clamp(mat, (_op(mat, unreal.MaterialExpressionMultiply, (macro, "RGB"), (_c1(mat, 1.45, 820, -140), ""), 960, -140), ""), 0.52, 1.15, 1100, -140)
    macro_m = _lerp(mat, (_c3(mat, (1.0, 1.0, 1.0), 1100, -20), ""), (macro_s, ""), (_c1(mat, 0.48, 1100, 70), ""), 1240, -40)
    _connect_prop(_op(mat, unreal.MaterialExpressionMultiply, (sum_alb, ""), (macro_m, ""), 1380, 120), "", unreal.MaterialProperty.MP_BASE_COLOR)
    _connect_prop(sum_nrm, "", unreal.MaterialProperty.MP_NORMAL)
    _connect_prop(sum_rgh, "", unreal.MaterialProperty.MP_ROUGHNESS)
    _connect_prop(_c1(mat, 0.0, 1380, 920), "", unreal.MaterialProperty.MP_METALLIC)
    _connect_prop(ao[0], ao[1], unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)

    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_LodgeTerrain", only_if_is_dirty=False)
    return mat


def build_water_master(depth_tex, ripple_nrm):
    mat = _get_or_create_mat("M_LodgeWater")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("two_sided", False)
    mat.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
    mat.set_editor_property("screen_space_reflections", True)

    wpos = _expr(mat, unreal.MaterialExpressionWorldPosition, -1400, 0)
    wx = _mask(mat, (wpos, ""), r=True, x=-1200, y=-180)
    wy = _mask(mat, (wpos, ""), g=True, x=-1200, y=-40)
    du = _op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionAdd, (wx, ""), (_c1(mat, 16000.0, -1040, -140), ""), -880, -180), ""), (_c1(mat, 32000.0, -880, -90), ""), -720, -180)
    dv = _op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionAdd, (wy, ""), (_c1(mat, 16000.0, -1040, 0), ""), -880, -40), ""), (_c1(mat, 11200.0, -880, 50), ""), -720, -40)
    d_uv = _clamp(mat, (_op(mat, unreal.MaterialExpressionAppendVector, (du, ""), (dv, ""), -560, -110), ""), 0, 1, -420, -110)
    d_tex = _tex(mat, "WaterDepthTex", depth_tex, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, -260, -150)
    _connect(d_uv, "", d_tex, "UVs")

    c_sm = _lerp(mat, (_vec(mat, "ShallowColor", (0.018, 0.055, 0.052, 1.0), -180, -420), "RGB"), (_vec(mat, "MidColor", (0.005, 0.025, 0.034, 1.0), -180, -290), "RGB"), (_clamp(mat, (_op(mat, unreal.MaterialExpressionMultiply, (d_tex, "R"), (_c1(mat, 4.5, -60, -200), ""), 60, -220), ""), 0, 1, 180, -220), ""), 320, -320)
    d_deep = _clamp(mat, (_op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionSubtract, (d_tex, "R"), (_c1(mat, 0.14, -60, -90), ""), 60, -120), ""), (_c1(mat, 2.4, 60, -30), ""), 180, -120), ""), 0, 1, 300, -120)
    _connect_prop(_lerp(mat, (c_sm, ""), (_vec(mat, "DeepColor", (0.002, 0.010, 0.020, 1.0), 180, -20), "RGB"), (d_deep, ""), 480, -220), "", unreal.MaterialProperty.MP_BASE_COLOR)

    wxy = _mask(mat, (wpos, ""), r=True, g=True, x=-1200, y=220)
    tm = _expr(mat, unreal.MaterialExpressionTime, -1200, 380)
    uv1 = _op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionDivide, (wxy, ""), (_c1(mat, 420.0, -1000, 180), ""), -820, 180), ""), (_op(mat, unreal.MaterialExpressionMultiply, (tm, ""), (_c2(mat, 0.032, 0.021, -1000, 320), ""), -820, 300), ""), -640, 220)
    uv2 = _op(mat, unreal.MaterialExpressionAdd, (_rot90_uv(mat, wpos, 185.0, 0.37, 0.71, -1100, 440), ""), (_op(mat, unreal.MaterialExpressionMultiply, (tm, ""), (_c2(mat, -0.048, 0.039, -1000, 580), ""), -820, 560), ""), -640, 480)
    n1 = _tex(mat, "WaterNormalTex", ripple_nrm, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -460, 200)
    n2 = _tex(mat, "WaterNormalTex2", ripple_nrm, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -460, 460)
    _connect(uv1, "", n1, "UVs"); _connect(uv2, "", n2, "UVs")
    n_avg = _op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionAdd, (n1, "RGB"), (n2, "RGB"), -240, 320), ""), (_c1(mat, 0.5, -240, 420), ""), -80, 340)
    _connect_prop(_lerp(mat, (_c3(mat, (0.0, 0.0, 1.0), -80, 480), ""), (n_avg, ""), (_c1(mat, 0.12, -80, 580), ""), 140, 400), "", unreal.MaterialProperty.MP_NORMAL)

    fres = _expr(mat, unreal.MaterialExpressionFresnel, -260, 680)
    fres.set_editor_property("exponent", 4.0)
    fres.set_editor_property("base_reflect_fraction", 0.04)
    op_f = _lerp(mat, (_c1(mat, 0.74, -260, 780), ""), (_c1(mat, 0.98, -260, 860), ""), (fres, ""), -40, 740)
    shore = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (d_tex, "R"), (_c1(mat, 0.055, -260, 960), ""), -80, 940), ""), 0, 1, 80, 940)
    _connect_prop(_op(mat, unreal.MaterialExpressionMultiply, (op_f, ""), (shore, ""), 280, 820), "", unreal.MaterialProperty.MP_OPACITY)
    _connect_prop(_c1(mat, 0.045, 280, 620), "", unreal.MaterialProperty.MP_ROUGHNESS)
    _connect_prop(_c1(mat, 1.0, 280, 700), "", unreal.MaterialProperty.MP_SPECULAR)
    _connect_prop(_c1(mat, 0.0, 280, 760), "", unreal.MaterialProperty.MP_METALLIC)

    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_LodgeWater", only_if_is_dirty=False)
    return mat


def build_foliage_wind_wpo(mat, rnd, wind_str):
    wpos = _expr(mat, unreal.MaterialExpressionWorldPosition, -1100, 1060)
    opos = _expr(mat, unreal.MaterialExpressionObjectPositionWS, -1100, 1200)
    tm = _expr(mat, unreal.MaterialExpressionTime, -1100, 1340)
    h_rel = _op(mat, unreal.MaterialExpressionSubtract, (_mask(mat, (wpos, ""), b=True, x=-920, y=1060), ""), (_mask(mat, (opos, ""), b=True, x=-920, y=1180), ""), -760, 1100)
    h_mask = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionSubtract, (h_rel, ""), (_c1(mat, 15.0, -760, 1200), ""), -620, 1100), ""), (_c1(mat, 140.0, -620, 1200), ""), -480, 1120), ""), 0, 1, -340, 1120)
    xy_sum = _op(mat, unreal.MaterialExpressionAdd, (_mask(mat, (wpos, ""), r=True, x=-920, y=1300), ""), (_mask(mat, (wpos, ""), g=True, x=-920, y=1390), ""), -760, 1340)
    phase_base = _op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionMultiply, (tm, ""), (_c1(mat, 0.28, -920, 1480), ""), -760, 1460), ""), (rnd, ""), -620, 1420)
    phase = _op(mat, unreal.MaterialExpressionAdd, (phase_base, ""), (_op(mat, unreal.MaterialExpressionMultiply, (xy_sum, ""), (_c1(mat, 0.0005, -620, 1320), ""), -480, 1320), ""), -360, 1380)
    sine = _expr(mat, unreal.MaterialExpressionSine, -220, 1380)
    _connect(phase, "", sine, "")
    amp = _op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionMultiply, (sine, ""), (wind_str, ""), -80, 1280), ""), (h_mask, ""), 60, 1200)
    return _op(mat, unreal.MaterialExpressionMultiply, (amp, ""), (_c3(mat, (1.0, 0.7, 0.25), 60, 1320), ""), 220, 1240)


def _scalar(mat, name, v, x, y):
    n = _expr(mat, unreal.MaterialExpressionScalarParameter, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("default_value", float(v))
    return n


CLOUD_BRIGHTNESS = 3200.0   # emissive; scene exposure is EV100 8.2-11.5, so the sky is thousands of nits


def build_cloud_master(cloud_tex):
    """Cheap sky-dome clouds: unlit translucent, projected from the view direction (one texture fetch per pixel).

    UV = view.xy / (view.z + HorizonBias) * CloudScale + Time * WindSpeed, so clouds flatten toward the horizon like
    a real cloud layer; opacity fades out below FadeHeight. Volumetric clouds cost 3-5 ms on an M2; this is ~0.1 ms.
    """
    mat = _get_or_create_mat("M_SkyClouds")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("use_translucency_vertex_fog", False)

    cam = _expr(mat, unreal.MaterialExpressionCameraVectorWS, -1500, 0)          # surface -> camera
    view = _op(mat, unreal.MaterialExpressionMultiply, (cam, ""), (_c1(mat, -1.0, -1500, 120), ""), -1340, 40)
    v_xy = _mask(mat, (view, ""), r=True, g=True, x=-1180, y=-40)
    v_z = _mask(mat, (view, ""), b=True, x=-1180, y=80)
    denom = _op(mat, unreal.MaterialExpressionAdd, (v_z, ""), (_scalar(mat, "HorizonBias", 0.12, -1180, 180), ""), -1020, 120)
    proj = _op(mat, unreal.MaterialExpressionDivide, (v_xy, ""), (denom, ""), -880, 40)
    scaled = _op(mat, unreal.MaterialExpressionMultiply, (proj, ""), (_scalar(mat, "CloudScale", 1.1, -880, 160), ""), -740, 60)
    drift = _op(mat, unreal.MaterialExpressionMultiply, (_expr(mat, unreal.MaterialExpressionTime, -880, 260), ""), (_c2(mat, 0.0040, 0.0016, -880, 340), ""), -740, 280)
    uv = _op(mat, unreal.MaterialExpressionAdd, (scaled, ""), (drift, ""), -600, 140)
    tex = _tex(mat, "CloudTex", cloud_tex, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, -460, 100)   # linear import = Masks compression
    _connect(uv, "", tex, "UVs")

    fade = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (v_z, ""), (_scalar(mat, "FadeHeight", 0.22, -460, 360), ""), -320, 320), ""), 0, 1, -180, 320)
    opacity = _op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionMultiply, (tex, "R"), (fade, ""), -40, 220), ""), (_scalar(mat, "MaxOpacity", 0.85, -180, 420), ""), 100, 280)
    shade = _clamp(mat, (_op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionMultiply, (tex, "G"), (_c1(mat, 0.7, -320, -80), ""), -180, -80), ""), (_op(mat, unreal.MaterialExpressionMultiply, (tex, "R"), (_c1(mat, 0.45, -320, 0), ""), -180, 0), ""), -40, -40), ""), 0, 1, 80, -40)
    col = _lerp(mat, (_vec(mat, "ShadowTint", (0.58, 0.63, 0.72, 1.0), 80, -240), "RGB"), (_vec(mat, "LitTint", (1.0, 0.98, 0.94, 1.0), 80, -140), "RGB"), (shade, ""), 240, -120)
    _connect_prop(_op(mat, unreal.MaterialExpressionMultiply, (col, ""), (_scalar(mat, "Brightness", CLOUD_BRIGHTNESS, 240, 0), ""), 400, -60), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    _connect_prop(opacity, "", unreal.MaterialProperty.MP_OPACITY)
    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_SkyClouds", only_if_is_dirty=False)
    return mat
