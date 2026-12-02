"""Master materials, texture imports, and MaterialInstances for Cedar Lodge."""
import os
import unreal
import ue_common as uc
import ue_env_materials as uem
import ue_fab_surfaces as ufs
import ue_hillside as uh

MAT_DIR = "/Game/CedarLodge/Materials"
TEX_GAME_DIR = "/Game/CedarLodge/Textures"
MEL = unreal.MaterialEditingLibrary

# Conifer/birch leaves (MI_fol_leaf): deeper pine greens, less sheen, crown volume; restrained back-light so the
# lower late-afternoon sun does not turn the cards chartreuse.
LEAF_SCALARS = {"UseNormal": 1.0, "Roughness": 0.82, "Specular": 0.25, "VarStrength": 1.0, "WindStrength": 3.0,
                "CrownShade": 0.28, "CrownHeightCm": 1100.0, "CoreShade": 0.35, "CoreRadiusCm": 350.0}
LEAF_VECTORS = {"Tint": (0.76, 0.84, 0.72, 1.0), "SubsurfaceTint": (0.48, 0.58, 0.24, 1.0),
                "VarColorA": (0.68, 0.80, 0.72, 1.0), "VarColorB": (0.96, 1.00, 0.84, 1.0)}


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


def _tex_param(mat, name, tex, sampler_type, x, y):
    n = _expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("texture", tex)
    n.set_editor_property("sampler_type", sampler_type)
    return n


def _scalar(mat, name, val, x, y):
    n = _expr(mat, unreal.MaterialExpressionScalarParameter, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("default_value", float(val))
    return n


def _vector(mat, name, rgba, x, y):
    n = _expr(mat, unreal.MaterialExpressionVectorParameter, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("default_value", unreal.LinearColor(*rgba))
    return n


def _const3(mat, rgb, x, y):
    n = _expr(mat, unreal.MaterialExpressionConstant3Vector, x, y)
    n.set_editor_property("constant", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))
    return n


def _const1(mat, val, x, y):
    n = _expr(mat, unreal.MaterialExpressionConstant, x, y)
    n.set_editor_property("r", float(val))
    return n


def _mul(mat, a, b, x, y):
    n = _expr(mat, unreal.MaterialExpressionMultiply, x, y)
    _connect(a[0], a[1], n, "A"); _connect(b[0], b[1], n, "B")
    return n


def _lerp(mat, a, b, alpha, x, y):
    n = _expr(mat, unreal.MaterialExpressionLinearInterpolate, x, y)
    _connect(a[0], a[1], n, "A"); _connect(b[0], b[1], n, "B"); _connect(alpha[0], alpha[1], n, "Alpha")
    return n


def _build_opaque_master(def_alb, def_orm, def_nrm):
    mat = _get_or_create_mat("M_LodgeOpaque")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    mat.set_editor_property("two_sided", False)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    mat.set_editor_property("automatically_set_usage_in_editor", True)

    c_white = _const3(mat, (1.0, 1.0, 1.0), -900, -400)
    bc_tex = _tex_param(mat, "BaseColorTex", def_alb, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -900, -250)
    use_bc = _scalar(mat, "UseBaseColorTex", 1.0, -900, -50)
    bc_val = _lerp(mat, (c_white, ""), (bc_tex, "RGB"), (use_bc, ""), -650, -250)

    vc = _expr(mat, unreal.MaterialExpressionVertexColor, -900, 80)
    use_vc = _scalar(mat, "UseVertexColor", 1.0, -900, 220)
    vc_val = _lerp(mat, (c_white, ""), (vc, ""), (use_vc, ""), -650, 80)

    tint = _vector(mat, "Tint", (1.0, 1.0, 1.0, 1.0), -650, 260)
    bc_vc = _mul(mat, (bc_val, ""), (vc_val, ""), -420, -100)
    _connect_prop(_mul(mat, (bc_vc, ""), (tint, "RGB"), -220, -40), "", unreal.MaterialProperty.MP_BASE_COLOR)

    orm = _tex_param(mat, "ORMTex", def_orm, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, -900, 420)
    use_orm = _scalar(mat, "UseORM", 1.0, -900, 620)
    rough_s = _scalar(mat, "Roughness", 0.8, -650, 420)
    metal_s = _scalar(mat, "Metallic", 0.0, -650, 560)
    c_one = _const1(mat, 1.0, -650, 700)
    _connect_prop(_lerp(mat, (rough_s, ""), (orm, "G"), (use_orm, ""), -350, 420), "", unreal.MaterialProperty.MP_ROUGHNESS)
    _connect_prop(_lerp(mat, (metal_s, ""), (orm, "B"), (use_orm, ""), -350, 560), "", unreal.MaterialProperty.MP_METALLIC)
    _connect_prop(_lerp(mat, (c_one, ""), (orm, "R"), (use_orm, ""), -350, 700), "", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)

    nrm = _tex_param(mat, "NormalTex", def_nrm, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -900, 820)
    use_nrm = _scalar(mat, "UseNormal", 1.0, -900, 980)
    c_up = _const3(mat, (0.0, 0.0, 1.0), -900, 1100)
    _connect_prop(_lerp(mat, (c_up, ""), (nrm, "RGB"), (use_nrm, ""), -400, 900), "", unreal.MaterialProperty.MP_NORMAL)

    em_col = _vector(mat, "EmissiveColor", (0.0, 0.0, 0.0, 1.0), -650, 1200)
    em_str = _scalar(mat, "EmissiveStrength", 0.0, -650, 1340)
    _connect_prop(_mul(mat, (em_col, "RGB"), (em_str, ""), -350, 1240), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_LodgeOpaque", only_if_is_dirty=False)
    return mat


def _build_glass_master():
    mat = _get_or_create_mat("M_LodgeGlass")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE)

    tint = _vector(mat, "Tint", (0.72, 0.84, 0.90, 1.0), -400, -150)
    rough = _scalar(mat, "Roughness", 0.08, -400, 40)
    spec = _scalar(mat, "Specular", 0.9, -400, 140)
    fres = _expr(mat, unreal.MaterialExpressionFresnel, -650, 260)
    op = _lerp(mat, (_scalar(mat, "MinOpacity", 0.22, -650, 380), ""), (_scalar(mat, "MaxOpacity", 0.92, -650, 480), ""), (fres, ""), -350, 300)

    _connect_prop(tint, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    _connect_prop(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    _connect_prop(spec, "", unreal.MaterialProperty.MP_SPECULAR)
    _connect_prop(op, "", unreal.MaterialProperty.MP_OPACITY)
    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_LodgeGlass", only_if_is_dirty=False)
    return mat


def _crown_shade(mat):
    """Fake crown volume for flat leaf cards: darker near the trunk (CoreShade) and low in the crown (CrownShade).

    Uses WorldPosition - ObjectPositionWS, which is per instance in HISMs. Both strengths default to 0 (no change),
    so only MI_fol_leaf (conifers and birches) turns it on.
    """
    delta = _op(mat, unreal.MaterialExpressionSubtract, (_expr(mat, unreal.MaterialExpressionWorldPosition, -1500, -700), ""), (_expr(mat, unreal.MaterialExpressionObjectPositionWS, -1500, -600), ""), -1350, -650)
    h = uem._mask(mat, (delta, ""), b=True, x=-1200, y=-700)
    r = _expr(mat, unreal.MaterialExpressionLength, -1100, -600)
    _connect(uem._mask(mat, (delta, ""), r=True, g=True, x=-1200, y=-600), "", r, "")
    crown_t = uem._clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (_op(mat, unreal.MaterialExpressionSubtract, (h, ""), (_const1(mat, 150.0, -1100, -760), ""), -1000, -720), ""), (_scalar(mat, "CrownHeightCm", 1100.0, -1000, -800), ""), -900, -720), ""), 0, 1, -800, -720)
    core_t = uem._clamp(mat, (_op(mat, unreal.MaterialExpressionDivide, (r, ""), (_scalar(mat, "CoreRadiusCm", 350.0, -1000, -560), ""), -900, -600), ""), 0, 1, -800, -600)
    one = _const1(mat, 1.0, -800, -500)
    crown = _lerp(mat, (_op(mat, unreal.MaterialExpressionSubtract, (one, ""), (_scalar(mat, "CrownShade", 0.0, -800, -860), ""), -680, -820), ""), (one, ""), (crown_t, ""), -560, -760)
    core = _lerp(mat, (_op(mat, unreal.MaterialExpressionSubtract, (one, ""), (_scalar(mat, "CoreShade", 0.0, -800, -440), ""), -680, -480), ""), (one, ""), (core_t, ""), -560, -560)
    return _mul(mat, (crown, ""), (core, ""), -420, -660)


def _op(mat, cls, a, b, x, y):
    return uem._op(mat, cls, a, b, x, y)


def _build_foliage_master(def_leaf, def_nrm):
    mat = _get_or_create_mat("M_LodgeFoliage")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("opacity_mask_clip_value", 0.52)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    mat.set_editor_property("automatically_set_usage_in_editor", True)

    tex = _tex_param(mat, "BaseColorTex", def_leaf, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -950, -220)
    vc = _expr(mat, unreal.MaterialExpressionVertexColor, -950, 20)
    tint = _vector(mat, "Tint", (1.0, 1.0, 1.0, 1.0), -950, 180)
    rnd = _expr(mat, unreal.MaterialExpressionPerInstanceRandom, -950, 320)
    var_a = _vector(mat, "VarColorA", (0.78, 0.85, 0.70, 1.0), -950, 420)
    var_b = _vector(mat, "VarColorB", (1.06, 1.04, 0.88, 1.0), -950, 560)
    var_str = _scalar(mat, "VarStrength", 0.85, -720, 560)
    inst_tint = _lerp(mat, (_const3(mat, (1.0, 1.0, 1.0), -720, 420), ""), (_lerp(mat, (var_a, "RGB"), (var_b, "RGB"), (rnd, ""), -700, 300), ""), (var_str, ""), -520, 320)
    bc_base = _mul(mat, (_mul(mat, (tex, "RGB"), (vc, ""), -620, -100), ""), (tint, "RGB"), -420, 20)
    shade = _crown_shade(mat)
    bc = _mul(mat, (_mul(mat, (bc_base, ""), (inst_tint, ""), -240, 80), ""), (_lerp(mat, (_const1(mat, 0.65, -240, -60), ""), (_const1(mat, 1.0, -240, -20), ""), (shade, ""), -120, -40), ""), -40, 60)
    _connect_prop(bc, "", unreal.MaterialProperty.MP_BASE_COLOR)
    _connect_prop(shade, "", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    _connect_prop(_scalar(mat, "Specular", 0.5, -240, 440), "", unreal.MaterialProperty.MP_SPECULAR)
    _connect_prop(tex, "A", unreal.MaterialProperty.MP_OPACITY_MASK)

    ss_tint = _vector(mat, "SubsurfaceTint", (0.75, 0.90, 0.45, 1.0), -520, 180)
    _connect_prop(_mul(mat, (bc, ""), (ss_tint, "RGB"), -220, 220), "", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    _connect_prop(_scalar(mat, "Roughness", 0.72, -240, 360), "", unreal.MaterialProperty.MP_ROUGHNESS)

    nrm = _tex_param(mat, "NormalTex", def_nrm, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -950, 720)
    use_nrm = _scalar(mat, "UseNormal", 1.0, -950, 880)
    c_up = _const3(mat, (0.0, 0.0, 1.0), -950, 980)
    _connect_prop(_lerp(mat, (c_up, ""), (nrm, "RGB"), (use_nrm, ""), -400, 780), "", unreal.MaterialProperty.MP_NORMAL)

    wpo_res = uem.build_foliage_wind_wpo(mat, rnd, _scalar(mat, "WindStrength", 2.0, -460, 1220))
    _connect_prop(wpo_res, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)

    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_asset(f"{MAT_DIR}/M_LodgeFoliage", only_if_is_dirty=False)
    return mat


def _make_mi(name, parent, textures=None, scalars=None, vectors=None):
    path = f"{MAT_DIR}/{name}"
    mi = unreal.EditorAssetLibrary.load_asset(path)
    if mi is None:
        mi = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, MAT_DIR, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, parent)
    # Start from the parent's defaults: an instance that already exists keeps any old overrides otherwise
    # (debug values set on MI_sky_clouds survived a full rebuild).
    MEL.clear_all_material_instance_parameters(mi)
    for k, v in (textures or {}).items():
        if v is not None:
            MEL.set_material_instance_texture_parameter_value(mi, k, v)
    for k, v in (scalars or {}).items():
        MEL.set_material_instance_scalar_parameter_value(mi, k, float(v))
    for k, v in (vectors or {}).items():
        MEL.set_material_instance_vector_parameter_value(mi, k, unreal.LinearColor(*v))
    MEL.update_material_instance(mi)
    unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
    return mi


def _hex_lin(h):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb] + [1.0]


def build_all_materials(scenery_manifest):
    tex_map = {}
    for fn in sorted(os.listdir(uc.TEX_DIR)):
        if not fn.endswith(".png"):
            continue
        aname = "T_" + os.path.splitext(fn)[0]
        is_nrm = fn.endswith("_normal.png")
        is_lin = fn.endswith("_orm.png") or fn in ("terrain_splat.png", "water_depth.png", "sky_clouds.png", "ground_masks.png")
        tex = uc.import_texture(os.path.join(uc.TEX_DIR, fn), TEX_GAME_DIR, aname, is_normal=is_nrm, is_linear=is_lin)
        if fn == "car_palette_albedo.png":
            tex.set_editor_property("srgb", True)
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_EDITOR_ICON)
            tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
            tex.set_editor_property("filter", unreal.TextureFilter.TF_NEAREST)
            tex.modify(); unreal.EditorAssetLibrary.save_asset(tex.get_path_name(), only_if_is_dirty=False)
        elif fn in ("terrain_splat.png", "water_depth.png", "ground_masks.png"):
            tex.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
            tex.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
            tex.modify(); unreal.EditorAssetLibrary.save_asset(tex.get_path_name(), only_if_is_dirty=False)
        tex_map[fn] = tex

    m_opaque = _build_opaque_master(tex_map["stone_albedo.png"], tex_map["stone_orm.png"], tex_map["stone_normal.png"])
    m_mountain = uem.build_mountain_master(tex_map["rock_albedo.png"], tex_map["rock_normal.png"])
    tl_layers = {nm: (tex_map[f"tl_{nm}_albedo.png"], tex_map[f"tl_{nm}_normal.png"]) for nm in ("grass", "soil", "gravel", "rock")}
    fab = ufs.load_surfaces()
    tl_layers, terrain_look = ufs.terrain_layers(tl_layers, fab)
    m_terrain = uem.build_terrain_master(tex_map["terrain_splat.png"], tex_map["terrain_albedo.png"], tex_map["terrain_orm.png"], tl_layers, terrain_look, tex_map.get("ground_masks.png"))
    m_glass = _build_glass_master()
    m_fol = _build_foliage_master(tex_map["fol_leaf_albedo.png"], tex_map["fol_leaf_normal.png"])
    m_water = uem.build_water_master(tex_map["water_depth.png"], tex_map["water_ripple_normal.png"])

    instances = {}
    for mname, meta in scenery_manifest["materials"].items():
        if mname == "mountain":
            rock_alb = fab["rock"]["albedo"] if "rock" in fab else tex_map["rock_albedo.png"]
            rock_nrm = fab["rock"]["normal"] if "rock" in fab else tex_map["rock_normal.png"]
            # Strata/streak masks stay on the game texture: they read its channels as procedural masks.
            instances[mname] = _make_mi("MI_mountain", m_mountain, textures={"RockTex": rock_alb, "RockTex2": rock_alb, "RockStrataTex": tex_map["rock_albedo.png"], "RockStreakTex": tex_map["rock_albedo.png"], "RockNormal": rock_nrm})
        elif mname == "terrain":
            instances[mname] = _make_mi("MI_terrain", m_terrain)
        elif mname == "ground" and "forest_floor" in fab and "rock" in fab:
            m_hill = uh.build_hillside_master(fab["forest_floor"]["albedo"], fab["forest_floor"]["normal"], fab["rock"]["albedo"], fab["rock"]["normal"])
            instances[mname] = _make_mi("MI_ground", m_hill)
        elif mname in ("glass", "glass_dark"):
            is_dark = mname == "glass_dark"
            tint = (0.06, 0.11, 0.16, 1.0) if is_dark else (0.72, 0.84, 0.90, 1.0)
            instances[mname] = _make_mi(f"MI_{mname}", m_glass, scalars={"MinOpacity": 0.62 if is_dark else 0.22, "MaxOpacity": 0.96 if is_dark else 0.92, "Roughness": 0.10}, vectors={"Tint": tint})
        elif mname == "litter":
            instances[mname] = _make_mi("MI_litter", m_fol, textures={"BaseColorTex": tex_map["litter_albedo.png"]}, scalars={"UseNormal": 0.0, "Roughness": 0.92, "VarStrength": 0.0, "WindStrength": 0.0}, vectors={"SubsurfaceTint": (0.05, 0.05, 0.05, 1.0)})
        elif "palette" in meta:
            instances[mname] = _make_mi(f"MI_{mname}", m_opaque, textures={"BaseColorTex": tex_map["car_palette_albedo.png"]}, scalars={"UseBaseColorTex": 1.0, "UseORM": 0.0, "UseNormal": 0.0, "UseVertexColor": 0.0, "Roughness": meta.get("roughnessFactor", 0.5), "Metallic": meta.get("metallicFactor", 0.0)})
        else:
            trefs = meta.get("textures", {})
            alb = tex_map.get(os.path.basename(trefs["albedo"])) if "albedo" in trefs else None
            orm = tex_map.get(os.path.basename(trefs["orm"])) if "orm" in trefs else None
            nrm = tex_map.get(os.path.basename(trefs["normal"])) if "normal" in trefs else None
            em = meta.get("emissiveFactor") or [0.0, 0.0, 0.0]
            scalars = {"UseBaseColorTex": 1.0 if alb else 0.0, "UseORM": 1.0 if orm else 0.0, "UseNormal": 1.0 if nrm else 0.0, "UseVertexColor": 0.0 if mname == "glow" else 1.0, "Roughness": meta.get("roughnessFactor", 0.8), "Metallic": meta.get("metallicFactor", 0.0), "EmissiveStrength": 320.0 if mname == "glow" else 0.0}
            instances[mname] = _make_mi(f"MI_{mname}", m_opaque, textures={"BaseColorTex": alb, "ORMTex": orm, "NormalTex": nrm}, scalars=scalars, vectors={"Tint": tuple(meta.get("baseColorFactor", [1, 1, 1, 1])[:3]) + (1.0,), "EmissiveColor": (em[0], em[1], em[2], 1.0)})

    bark_alb = fab["bark"]["albedo"] if "bark" in fab else tex_map["fol_bark_albedo.png"]
    bark_nrm = fab["bark"]["normal"] if "bark" in fab else tex_map["fol_bark_normal.png"]
    instances["fol_bark"] = _make_mi("MI_fol_bark", m_opaque, textures={"BaseColorTex": bark_alb, "NormalTex": bark_nrm}, scalars={"UseBaseColorTex": 1.0, "UseORM": 0.0, "UseNormal": 1.0, "UseVertexColor": 1.0, "Roughness": 0.88, "Metallic": 0.0}, vectors={"Tint": _hex_lin("#c4beb4")})
    instances["fol_leaf"] = _make_mi("MI_fol_leaf", m_fol, textures={"BaseColorTex": tex_map["fol_leaf_albedo.png"], "NormalTex": tex_map["fol_leaf_normal.png"]}, scalars=LEAF_SCALARS, vectors=LEAF_VECTORS)
    instances["fol_pl"] = _make_mi("MI_fol_pl", m_fol, textures={"BaseColorTex": tex_map["fol_pl_albedo.png"], "NormalTex": tex_map["fol_pl_normal.png"]}, scalars={"UseNormal": 1.0, "Roughness": 0.70, "VarStrength": 0.90, "WindStrength": 1.8}, vectors={"Tint": (0.76, 0.84, 0.70, 1.0), "SubsurfaceTint": (0.56, 0.74, 0.32, 1.0)})
    instances["fol_rock"] = _make_mi("MI_fol_rock", m_opaque, textures={"BaseColorTex": tex_map["fol_pl_albedo.png"], "NormalTex": tex_map["fol_pl_normal.png"]}, scalars={"UseBaseColorTex": 1.0, "UseORM": 0.0, "UseNormal": 1.0, "UseVertexColor": 1.0, "Roughness": 0.94, "Metallic": 0.0})
    if "sky_clouds.png" in tex_map:
        instances["sky_clouds"] = _make_mi("MI_sky_clouds", uem.build_cloud_master(tex_map["sky_clouds.png"]))
    instances["water"] = _make_mi("MI_water", m_water, textures={"WaterDepthTex": tex_map["water_depth.png"], "WaterNormalTex": tex_map["water_ripple_normal.png"], "WaterNormalTex2": tex_map["water_ripple_normal.png"]})
    unreal.log_warning(f"CEDAR: built {len(tex_map)} textures and {len(instances)} material instances.")
    return instances
