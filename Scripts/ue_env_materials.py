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


def build_mountain_master(rock_alb, rock_nrm):
    mat = _get_or_create_mat("M_LodgeMountain")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    mat.set_editor_property("two_sided", False)

    wpos = _expr(mat, unreal.MaterialExpressionWorldPosition, -1400, -200)
    wnrm = _expr(mat, unreal.MaterialExpressionVertexNormalWS, -1400, 200)
    uv_xy = _op(mat, unreal.MaterialExpressionDivide, (_mask(mat, (wpos, ""), r=True, g=True, x=-1180, y=-300), ""), (_c1(mat, 2200.0, -1180, -180), ""), -980, -260)
    r_alb = _tex(mat, "RockTex", rock_alb, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -760, -340)
    r_nrm = _tex(mat, "RockNormal", rock_nrm, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -760, -120)
    _connect(uv_xy, "", r_alb, "UVs"); _connect(uv_xy, "", r_nrm, "UVs")

    pos_z = _mask(mat, (wpos, ""), b=True, x=-1180, y=20)
    nrm_z = _mask(mat, (wnrm, ""), b=True, x=-1180, y=200)
    for_h = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionSubtract, (_c1(mat, 10500.0, -980, -20), ""), (pos_z, ""), -800, 0), ""), (_c1(mat, 5500.0, -800, 90), ""), -620, 20), ""), 0, 1, -460, 20)
    for_s = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionSubtract, (nrm_z, ""), (_c1(mat, 0.55, -980, 160), ""), -800, 140), ""), (_c1(mat, 0.25, -800, 240), ""), -620, 160), ""), 0, 1, -460, 160)
    forest_m = _op(mat, unreal.MaterialExpressionMultiply, (for_h, ""), (for_s, ""), -300, 90)

    snw_h = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionSubtract, (pos_z, ""), (_c1(mat, 14500.0, -980, 320), ""), -800, 300), ""), (_c1(mat, 7000.0, -800, 390), ""), -620, 320), ""), 0, 1, -460, 320)
    snw_s = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionSubtract, (nrm_z, ""), (_c1(mat, 0.42, -980, 460), ""), -800, 440), ""), (_c1(mat, 0.28, -800, 520), ""), -620, 460), ""), 0, 1, -460, 460)
    snow_m = _op(mat, unreal.MaterialExpressionMultiply, (snw_h, ""), (snw_s, ""), -300, 390)

    rock_col = _op(mat, unreal.MaterialExpressionMultiply, (r_alb, "RGB"), (_vec(mat, "RockTint", (0.42, 0.44, 0.47, 1.0), -520, -440), "RGB"), -320, -340)
    c_rf = _lerp(mat, (rock_col, ""), (_vec(mat, "ForestTint", (0.05, 0.11, 0.05, 1.0), -320, -180), "RGB"), (forest_m, ""), -140, -180)
    c_out = _lerp(mat, (c_rf, ""), (_vec(mat, "SnowTint", (0.76, 0.80, 0.86, 1.0), -320, -40), "RGB"), (snow_m, ""), 20, -100)
    _connect_prop(c_out, "", unreal.MaterialProperty.MP_BASE_COLOR)
    _connect_prop(_lerp(mat, (_c1(mat, 0.92, -160, 340), ""), (_c1(mat, 0.65, -160, 420), ""), (snow_m, ""), 20, 360), "", unreal.MaterialProperty.MP_ROUGHNESS)
    _connect_prop(_c1(mat, 0.0, 20, 460), "", unreal.MaterialProperty.MP_METALLIC)
    _connect_prop(r_nrm, "RGB", unreal.MaterialProperty.MP_NORMAL)
    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_LodgeMountain", only_if_is_dirty=False)
    return mat


def build_terrain_master(splat_tex, macro_tex, macro_orm, layers):
    mat = _get_or_create_mat("M_LodgeTerrain")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    mat.set_editor_property("two_sided", False)

    wpos_xy = _mask(mat, (_expr(mat, unreal.MaterialExpressionWorldPosition, -1600, 0), ""), r=True, g=True, x=-1400, y=0)
    splat_uv = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionAdd, (wpos_xy, ""), (_c2(mat, 8800.0, 8800.0, -1350, -300), ""), -1150, -250), ""), (_c1(mat, 17600.0, -1150, -140), ""), -950, -220), ""), 0, 1, -780, -220)
    splat = _tex(mat, "SplatTex", splat_tex, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, -600, -260)
    _connect(splat_uv, "", splat, "UVs")

    # Normalize RGBA weights (sum clamped >= 0.001)
    rg = _op(mat, unreal.MaterialExpressionAdd, (splat, "R"), (splat, "G"), -380, -340)
    ba = _op(mat, unreal.MaterialExpressionAdd, (splat, "B"), (splat, "A"), -380, -220)
    w_sum = _clamp(mat, (_op(mat, unreal.MaterialExpressionAdd, (rg, ""), (ba, ""), -220, -280), ""), 0.001, 4.0, -80, -280)
    weights = [(ch, _op(mat, unreal.MaterialExpressionDivide, (splat, ch), (w_sum, ""), 80, -340 + idx * 70)) for idx, ch in enumerate(("R", "G", "B", "A"))]

    tiles = [("grass", 240.0, 0.94), ("soil", 200.0, 0.90), ("gravel", 85.0, 0.86), ("rock", 300.0, 0.78)]
    albs, nrms, roughs = [], [], []
    for idx, (nm, tile_cm, rval) in enumerate(tiles):
        y = 40 + idx * 280
        uv = _op(mat, unreal.MaterialExpressionDivide, (wpos_xy, ""), (_c1(mat, tile_cm, -1100, y), ""), -920, y)
        ta = _tex(mat, f"{nm.title()}Alb", layers[nm][0], unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -700, y)
        tn = _tex(mat, f"{nm.title()}Nrm", layers[nm][1], unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -700, y + 140)
        _connect(uv, "", ta, "UVs"); _connect(uv, "", tn, "UVs")
        alb_node = (ta, "RGB")
        nrm_node = (tn, "RGB")
        if nm == "gravel":
            alb_node = (_lerp(mat, (_c3(mat, (0.205, 0.188, 0.162), -480, y - 60), ""), alb_node, (_c1(mat, 0.45, -480, y + 20), ""), -340, y), "")
            nrm_node = (_lerp(mat, (_c3(mat, (0.0, 0.0, 1.0), -480, y + 110), ""), nrm_node, (_c1(mat, 0.30, -480, y + 190), ""), -340, y + 140), "")
        w = weights[idx][1]
        albs.append(_op(mat, unreal.MaterialExpressionMultiply, alb_node, (w, ""), -120, y))
        nrms.append(_op(mat, unreal.MaterialExpressionMultiply, nrm_node, (w, ""), -120, y + 140))
        roughs.append(_op(mat, unreal.MaterialExpressionMultiply, (_c1(mat, rval, -340, y + 230), ""), (w, ""), -120, y + 230))

    sum_alb = _op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionAdd, (albs[0], ""), (albs[1], ""), 80, 120), ""), (_op(mat, unreal.MaterialExpressionAdd, (albs[2], ""), (albs[3], ""), 80, 360), ""), 260, 220)
    sum_nrm = _op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionAdd, (nrms[0], ""), (nrms[1], ""), 80, 560), ""), (_op(mat, unreal.MaterialExpressionAdd, (nrms[2], ""), (nrms[3], ""), 80, 800), ""), 260, 660)
    sum_rgh = _op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionAdd, (roughs[0], ""), (roughs[1], ""), 80, 960), ""), (_op(mat, unreal.MaterialExpressionAdd, (roughs[2], ""), (roughs[3], ""), 80, 1120), ""), 260, 1040)

    macro = _tex(mat, "MacroTex", macro_tex, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -120, -60)
    macro_s = _clamp(mat, (_op(mat, unreal.MaterialExpressionMultiply, (macro, "RGB"), (_c1(mat, 2.1, 40, -60), ""), 180, -60), ""), 0.55, 1.30, 320, -60)
    macro_m = _lerp(mat, (_c3(mat, (1.0, 1.0, 1.0), 320, 60), ""), (macro_s, ""), (_c1(mat, 0.48, 320, 150), ""), 460, 40)
    _connect_prop(_op(mat, unreal.MaterialExpressionMultiply, (sum_alb, ""), (macro_m, ""), 620, 120), "", unreal.MaterialProperty.MP_BASE_COLOR)
    _connect_prop(sum_nrm, "", unreal.MaterialProperty.MP_NORMAL)
    _connect_prop(sum_rgh, "", unreal.MaterialProperty.MP_ROUGHNESS)
    _connect_prop(_c1(mat, 0.0, 620, 920), "", unreal.MaterialProperty.MP_METALLIC)
    orm = _tex(mat, "MacroORM", macro_orm, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, 400, 1180)
    _connect_prop(orm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)

    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_LodgeTerrain", only_if_is_dirty=False)
    return mat


def build_water_master(depth_tex, ripple_nrm):
    mat = _get_or_create_mat("M_LodgeWater")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("two_sided", False)
    mat.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE)

    wpos = _expr(mat, unreal.MaterialExpressionWorldPosition, -1400, 0)
    wx = _mask(mat, (wpos, ""), r=True, x=-1200, y=-180)
    wy = _mask(mat, (wpos, ""), g=True, x=-1200, y=-40)
    du = _op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionAdd, (wx, ""), (_c1(mat, 16000.0, -1040, -140), ""), -880, -180), ""), (_c1(mat, 32000.0, -880, -90), ""), -720, -180)
    dv = _op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionAdd, (wy, ""), (_c1(mat, 16000.0, -1040, 0), ""), -880, -40), ""), (_c1(mat, 11200.0, -880, 50), ""), -720, -40)
    d_uv = _clamp(mat, (_op(mat, unreal.MaterialExpressionAppendVector, (du, ""), (dv, ""), -560, -110), ""), 0, 1, -420, -110)
    d_tex = _tex(mat, "WaterDepthTex", depth_tex, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, -260, -150)
    _connect(d_uv, "", d_tex, "UVs")

    c_sm = _lerp(mat, (_vec(mat, "ShallowColor", (0.05, 0.20, 0.21, 1.0), -180, -420), "RGB"), (_vec(mat, "MidColor", (0.015, 0.08, 0.11, 1.0), -180, -290), "RGB"), (_clamp(mat, (_op(mat, unreal.MaterialExpressionMultiply, (d_tex, "R"), (_c1(mat, 3.0, -60, -200), ""), 60, -220), ""), 0, 1, 180, -220), ""), 320, -320)
    d_deep = _clamp(mat, (_op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionSubtract, (d_tex, "R"), (_c1(mat, 0.30, -60, -90), ""), 60, -120), ""), (_c1(mat, 1.6, 60, -30), ""), 180, -120), ""), 0, 1, 300, -120)
    _connect_prop(_lerp(mat, (c_sm, ""), (_vec(mat, "DeepColor", (0.005, 0.035, 0.065, 1.0), 180, -20), "RGB"), (d_deep, ""), 480, -220), "", unreal.MaterialProperty.MP_BASE_COLOR)

    wxy = _mask(mat, (wpos, ""), r=True, g=True, x=-1200, y=220)
    tm = _expr(mat, unreal.MaterialExpressionTime, -1200, 380)
    uv1 = _op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionDivide, (wxy, ""), (_c1(mat, 2600.0, -1000, 180), ""), -820, 180), ""), (_op(mat, unreal.MaterialExpressionMultiply, (tm, ""), (_c2(mat, 0.018, 0.012, -1000, 320), ""), -820, 300), ""), -640, 220)
    uv2 = _op(mat, unreal.MaterialExpressionAdd, (_op(mat, unreal.MaterialExpressionDivide, (wxy, ""), (_c1(mat, 1050.0, -1000, 440), ""), -820, 440), ""), (_op(mat, unreal.MaterialExpressionMultiply, (tm, ""), (_c2(mat, -0.022, 0.026, -1000, 560), ""), -820, 540), ""), -640, 480)
    n1 = _tex(mat, "WaterNormalTex", ripple_nrm, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -460, 200)
    n2 = _tex(mat, "WaterNormalTex2", ripple_nrm, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -460, 460)
    _connect(uv1, "", n1, "UVs"); _connect(uv2, "", n2, "UVs")
    n_avg = _op(mat, unreal.MaterialExpressionMultiply, (_op(mat, unreal.MaterialExpressionAdd, (n1, "RGB"), (n2, "RGB"), -240, 320), ""), (_c1(mat, 0.5, -240, 420), ""), -80, 340)
    _connect_prop(_lerp(mat, (_c3(mat, (0.0, 0.0, 1.0), -80, 480), ""), (n_avg, ""), (_c1(mat, 0.45, -80, 580), ""), 140, 400), "", unreal.MaterialProperty.MP_NORMAL)

    fres = _expr(mat, unreal.MaterialExpressionFresnel, -260, 680)
    op_f = _lerp(mat, (_c1(mat, 0.55, -260, 780), ""), (_c1(mat, 0.96, -260, 860), ""), (fres, ""), -40, 740)
    shore = _clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (d_tex, "R"), (_c1(mat, 0.08, -260, 960), ""), -80, 940), ""), 0, 1, 80, 940)
    _connect_prop(_op(mat, unreal.MaterialExpressionMultiply, (op_f, ""), (shore, ""), 280, 820), "", unreal.MaterialProperty.MP_OPACITY)
    _connect_prop(_c1(mat, 0.08, 280, 620), "", unreal.MaterialProperty.MP_ROUGHNESS)
    _connect_prop(_c1(mat, 0.95, 280, 700), "", unreal.MaterialProperty.MP_SPECULAR)

    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_LodgeWater", only_if_is_dirty=False)
    return mat
