class_name LodgeLook
extends RefCounted
## Materials for the PBR scenery export (assets/scenery/lodge_scenery.gltf), keyed by the glTF material name and
## driven by data/scenery_manifest.json. Same textures and choices as unreal/Scripts/ue_materials.py (removed 2026-12-10; in git history up to b689730), which built
## the Unreal look: albedo x vertex colour, ORM, normal maps; glass, emissive lamps, car palette; the terrain and
## mountain shaders in res://shaders/.

const MANIFEST_PATH := "res://data/scenery_manifest.json"
const TEX_DIR := "res://assets/scenery/textures/"
const TERRAIN_SHADER := "res://shaders/terrain.gdshader"
const MOUNTAIN_SHADER := "res://shaders/mountain.gdshader"
const GLOW_ENERGY := 4.0

var _manifest := {}
var _centers := {}   # mesh name -> Vector3; the export recentres every mesh on its own origin
var _cache := {}


func _init() -> void:
	var f := FileAccess.open(MANIFEST_PATH, FileAccess.READ)
	if f == null:
		push_warning("LodgeLook: %s missing; scenery keeps its imported materials" % MANIFEST_PATH)
		return
	var parsed = JSON.parse_string(f.get_as_text())
	if parsed is Dictionary:
		_manifest = parsed.get("materials", {})
		for m: Dictionary in parsed.get("meshes", []):
			var c: Array = m["center_game"]
			_centers[m["name"]] = Vector3(c[0], c[1], c[2])


## Replaces every surface material under `root` that the manifest knows. Returns how many surfaces changed.
func apply(root: Node) -> int:
	var changed := 0
	for mi: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		if mi.mesh == null:
			continue
		if _centers.has(String(mi.name)):
			mi.position = _centers[String(mi.name)]
		for s in mi.mesh.get_surface_count():
			var src := mi.mesh.surface_get_material(s)
			var key := src.resource_name if src else ""
			var mat := material(key)
			if mat:
				mi.set_surface_override_material(s, mat)
				changed += 1
		if mi.name.begins_with("glass") or mi.name in ["terrain", "ground", "mountain"]:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return changed


func material(key: String) -> Material:
	if key.is_empty() or not (_manifest.has(key) or key in ["terrain", "mountain"]):
		return null
	if not _cache.has(key):
		_cache[key] = _build(key)
	return _cache[key]


func _build(key: String) -> Material:
	match key:
		"terrain":
			return _terrain()
		"mountain":
			return _mountain()
		"glass", "glass_dark":
			return _glass(key == "glass_dark")
	var meta: Dictionary = _manifest[key]
	var m := ORMMaterial3D.new()
	m.resource_name = key
	m.vertex_color_use_as_albedo = key != "glow"
	var tint: Array = meta.get("baseColorFactor", [1, 1, 1, 1])
	m.albedo_color = Color(tint[0], tint[1], tint[2])
	m.roughness = _num(meta.get("roughnessFactor"), 0.8)
	m.metallic = _num(meta.get("metallicFactor"), 0.0)
	var tex: Dictionary = meta.get("textures", {})
	if meta.has("palette"):
		m.albedo_texture = _tex("car_palette_albedo.png")
		m.vertex_color_use_as_albedo = false
	if tex.has("albedo"):
		m.albedo_texture = _tex(String(tex["albedo"]).get_file())
	if tex.has("orm"):
		m.orm_texture = _tex(String(tex["orm"]).get_file())
	if tex.has("normal"):
		m.normal_enabled = true
		m.normal_texture = _tex(String(tex["normal"]).get_file())
	if key == "glow":
		m.emission_enabled = true
		m.emission = Color(1.0, 0.82, 0.55)
		m.emission_energy_multiplier = GLOW_ENERGY
	if key == "litter":
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
		m.alpha_scissor_threshold = 0.4
		m.cull_mode = BaseMaterial3D.CULL_DISABLED
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return m


func _glass(dark: bool) -> Material:
	var m := StandardMaterial3D.new()
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.albedo_color = Color(0.06, 0.11, 0.16, 0.85) if dark else Color(0.72, 0.84, 0.90, 0.35)
	m.roughness = 0.08
	m.metallic_specular = 0.9
	return m


func _terrain() -> Material:
	var m := ShaderMaterial.new()
	m.shader = load(TERRAIN_SHADER)
	m.set_shader_parameter("splat_tex", _tex("terrain_splat.png"))
	m.set_shader_parameter("macro_tex", _tex("terrain_albedo.png"))
	m.set_shader_parameter("macro_orm", _tex("terrain_orm.png"))
	for layer in ["grass", "soil", "gravel", "rock"]:
		m.set_shader_parameter(layer + "_alb", _tex("tl_%s_albedo.png" % layer))
		m.set_shader_parameter(layer + "_nrm", _tex("tl_%s_normal.png" % layer))
	return m


func _mountain() -> Material:
	var m := ShaderMaterial.new()
	m.shader = load(MOUNTAIN_SHADER)
	m.set_shader_parameter("rock_alb", _tex("rock_albedo.png"))
	m.set_shader_parameter("rock_nrm", _tex("rock_normal.png"))
	return m


func _tex(file: String) -> Texture2D:
	var path := TEX_DIR + file
	if not ResourceLoader.exists(path):
		push_warning("LodgeLook: missing texture %s" % path)
		return null
	return load(path)


func _num(v, fallback: float) -> float:
	return float(v) if v != null else fallback
