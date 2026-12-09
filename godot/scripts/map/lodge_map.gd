class_name LodgeMap
extends Node3D
## Cedar Lodge: PBR visuals from assets/scenery (lodge.glb as fallback), terrain + box colliders + foliage + spawns from data/lodge_data.json
## (the same data the web build and the Unreal build used). Emits nav_ready once the navmesh is baked.

signal nav_ready

const DATA_PATH := "res://data/lodge_data.json"
const LODGE_SCENE := "res://assets/lodge.glb"
const SCENERY_SCENE := "res://assets/scenery/lodge_scenery.gltf"
const FOLIAGE_SCENE := "res://assets/foliage/lodge_foliage.gltf"
const FOLIAGE_TEX_DIR := "res://assets/foliage/textures/"
const TREE_TRUNK_RADIUS := 0.3
const TREE_TRUNK_HEIGHT := 5.0
const NAV_MARGIN := 6.0
const NAV_SOURCE_GROUP := &"nav_source"
# web flags (src/core/physics.js) -> Godot layers
const F_SOLID := 1
const F_BULLET := 2
const F_CAMERA := 4
const F_SEE := 16

var data: Dictionary = {}
var spawns: Array = []        # [team] -> Array of { "pos": Vector3, "yaw": float }
var hotspots: Array[Vector3] = []
var nav_region: NavigationRegion3D
var _heights: PackedFloat32Array
var _hn := 0
var _hx0 := 0.0
var _hz0 := 0.0
var _hcell := 1.0


func _ready() -> void:
	data = _load_json(DATA_PATH)
	if data.is_empty():
		push_error("LodgeMap: could not read %s" % DATA_PATH)
		return
	_decode_heights(data["height"])
	_build_visuals()
	_build_environment()
	_build_terrain_collision()
	_build_box_colliders()
	_build_water()
	_build_foliage()
	_read_spawns()
	_bake_navigation.call_deferred()


func ground_at(x: float, z: float) -> float:
	var fx := clampf((x - _hx0) / _hcell, 0.0, _hn - 1.001)
	var fz := clampf((z - _hz0) / _hcell, 0.0, _hn - 1.001)
	var i := int(fx)
	var j := int(fz)
	var u := fx - i
	var v := fz - j
	var k := j * _hn + i
	var top := _heights[k] * (1.0 - u) + _heights[k + 1] * u
	var bottom := _heights[k + _hn] * (1.0 - u) + _heights[k + _hn + 1] * u
	return top * (1.0 - v) + bottom * v


func zone_name(p: Vector3) -> String:
	for z in data.get("zones", []):
		if p.x >= z["x0"] and p.x <= z["x1"] and p.z >= z["z0"] and p.z <= z["z1"]:
			return z["name"]
	return "LAKESHORE" if p.z < data["water"]["z1"] else data["name"]


func _load_json(path: String) -> Dictionary:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return {}
	var parsed = JSON.parse_string(f.get_as_text())
	return parsed if parsed is Dictionary else {}


func _decode_heights(h: Dictionary) -> void:
	_hn = int(h["n"])
	_hx0 = float(h["x0"])
	_hz0 = float(h["z0"])
	_hcell = float(h["size"]) / float(_hn - 1)
	_heights = Marshalls.base64_to_raw(h["data"]).to_float32_array()
	if _heights.size() != _hn * _hn:
		push_error("LodgeMap: height grid has %d samples, expected %d" % [_heights.size(), _hn * _hn])


func _build_visuals() -> void:
	if ResourceLoader.exists(SCENERY_SCENE):
		var scenery: Node = load(SCENERY_SCENE).instantiate()
		add_child(scenery)
		var changed := LodgeLook.new().apply(scenery)
		print("LodgeMap: PBR scenery, %d surfaces styled" % changed)
		return
	var scene: PackedScene = load(LODGE_SCENE)
	if scene == null:
		push_error("LodgeMap: missing %s (run tools/godot_sync_assets.sh)" % LODGE_SCENE)
		return
	var root := scene.instantiate()
	add_child(root)
	for mi in root.find_children("*", "MeshInstance3D", true, false):
		_use_vertex_colors(mi.mesh)


## Mountains and car paint are tinted per vertex (COLOR_0); the importer leaves that off.
func _use_vertex_colors(mesh: Mesh) -> void:
	if mesh == null:
		return
	for s in mesh.get_surface_count():
		var mat := mesh.surface_get_material(s) as BaseMaterial3D
		if mat and mesh.surface_get_format(s) & Mesh.ARRAY_FORMAT_COLOR:
			mat.vertex_color_use_as_albedo = true


func _build_environment() -> void:
	var sun_dir: Array = data["sun"]["dir"]
	var sun := DirectionalLight3D.new()
	sun.name = "Sun"
	sun.light_energy = 2.2
	sun.light_color = Color(1.0, 0.94, 0.84)
	sun.shadow_enabled = true
	sun.shadow_blur = 1.5
	sun.directional_shadow_max_distance = 120.0
	sun.directional_shadow_split_1 = 0.08
	sun.directional_shadow_split_2 = 0.22
	sun.directional_shadow_split_3 = 0.5
	add_child(sun)
	var to_sun := Vector3(sun_dir[0], sun_dir[1], sun_dir[2]).normalized()
	sun.look_at_from_position(Vector3.ZERO, -to_sun, Vector3.UP)

	var sky_mat := ProceduralSkyMaterial.new()
	sky_mat.sky_top_color = Color(0.22, 0.45, 0.82)
	sky_mat.sky_horizon_color = Color(0.66, 0.78, 0.90)
	sky_mat.ground_horizon_color = Color(0.40, 0.44, 0.42)
	sky_mat.sky_energy_multiplier = 1.0
	sky_mat.sun_angle_max = 20.0
	var sky := Sky.new()
	sky.sky_material = sky_mat
	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_energy = 0.8
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.tonemap_exposure = 1.05
	# Forward+ only (desktop); the mobile renderer ignores these
	env.ssao_enabled = true
	env.ssao_radius = 1.2
	env.ssao_intensity = 2.2
	env.ssil_enabled = false
	env.glow_enabled = true
	env.glow_intensity = 0.35
	env.glow_hdr_threshold = 1.2
	env.adjustment_enabled = true
	env.adjustment_saturation = 1.08
	env.adjustment_contrast = 1.04
	env.fog_enabled = true
	env.fog_density = 0.00035
	env.fog_aerial_perspective = 0.35
	env.fog_sky_affect = 0.15
	env.fog_light_color = Color(0.66, 0.76, 0.88)
	var world_env := WorldEnvironment.new()
	world_env.environment = env
	add_child(world_env)


func _static_body(layers: int, body_name: String) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.name = body_name
	body.collision_layer = layers
	body.collision_mask = 0
	body.add_to_group(NAV_SOURCE_GROUP)
	add_child(body)
	return body


func _layers_for_flags(flags: int) -> int:
	var layers := 0
	if flags & F_SOLID:
		layers |= Tuning.LAYER_SOLID
	if flags & F_BULLET:
		layers |= Tuning.LAYER_BULLET
	if flags & F_CAMERA:
		layers |= Tuning.LAYER_CAMERA
	if flags & F_SEE:
		layers |= Tuning.LAYER_SIGHT
	return layers


func _build_terrain_collision() -> void:
	var all_layers := Tuning.LAYER_SOLID | Tuning.LAYER_BULLET | Tuning.LAYER_CAMERA | Tuning.LAYER_SIGHT
	var body := _static_body(all_layers, "Terrain")
	var shape := HeightMapShape3D.new()
	shape.map_width = _hn
	shape.map_depth = _hn
	shape.map_data = _heights
	var col := CollisionShape3D.new()
	col.shape = shape
	# HeightMapShape3D is centred on its origin with 1 unit spacing; scale to the grid cell size.
	var half := (_hn - 1) * _hcell * 0.5
	col.position = Vector3(_hx0 + half, 0.0, _hz0 + half)
	col.scale = Vector3(_hcell, 1.0, _hcell)
	body.add_child(col)


func _build_box_colliders() -> void:
	var bodies := {}
	for c in data.get("colliders", []):
		var layers := _layers_for_flags(int(c[6]))
		if layers == 0:
			continue
		if not bodies.has(layers):
			bodies[layers] = _static_body(layers, "Boxes_%d" % layers)
		var lo := Vector3(minf(c[0], c[3]), minf(c[1], c[4]), minf(c[2], c[5]))
		var hi := Vector3(maxf(c[0], c[3]), maxf(c[1], c[4]), maxf(c[2], c[5]))
		var box := BoxShape3D.new()
		box.size = (hi - lo).max(Vector3(0.02, 0.02, 0.02))
		var col := CollisionShape3D.new()
		col.shape = box
		col.position = (lo + hi) * 0.5
		bodies[layers].add_child(col)


func _build_water() -> void:
	var w: Dictionary = data["water"]
	var plane := PlaneMesh.new()
	plane.size = Vector2(w["x1"] - w["x0"], w["z1"] - w["z0"])
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.13, 0.27, 0.33, 0.82)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.roughness = 0.08
	mat.metallic_specular = 0.9
	plane.material = mat
	var mesh := MeshInstance3D.new()
	mesh.name = "Water"
	mesh.mesh = plane
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mesh.position = Vector3((w["x0"] + w["x1"]) * 0.5, w["y"], (w["z0"] + w["z1"]) * 0.5)
	add_child(mesh)


func _build_foliage() -> void:
	var scene: PackedScene = load(FOLIAGE_SCENE)
	if scene == null:
		push_warning("LodgeMap: no foliage scene; trees skipped")
		return
	var source := scene.instantiate()
	var meshes := {}
	var mats := _foliage_materials()
	for child in source.get_children():
		if child is MeshInstance3D:
			var mesh: Mesh = child.mesh
			for s in mesh.get_surface_count():
				var m := mesh.surface_get_material(s)
				if m and mats.has(m.resource_name):
					mesh.surface_set_material(s, mats[m.resource_name])
			meshes[String(child.name)] = mesh
	source.free()

	var groups := {}
	var trunks := _static_body(Tuning.LAYER_SOLID | Tuning.LAYER_BULLET | Tuning.LAYER_SIGHT, "TreeTrunks")
	var fol: Dictionary = data.get("foliage", {})
	for list_name in ["trees", "bushes"]:
		for t in fol.get(list_name, []):
			var model := String(t["model"])
			if not meshes.has(model):
				continue
			var basis := Basis(Vector3.UP, float(t["rotY"])).scaled(Vector3(t["sx"], t["sy"], t["sz"]))
			var xf := Transform3D(basis, Vector3(t["x"], t["y"], t["z"]))
			if not groups.has(model):
				groups[model] = []
			groups[model].append(xf)
			if t["cls"] == "tree":
				_add_trunk(trunks, xf.origin, TREE_TRUNK_RADIUS * float(t["sx"]))
	for model in groups:
		_add_multimesh(model, meshes[model], groups[model])


## glTF material name -> textured material. Leaf and plant atlases carry alpha cut-outs.
func _foliage_materials() -> Dictionary:
	return {
		"fol_bark": _textured_material("fol_bark", false),
		"fol_leaf": _textured_material("fol_leaf", true),
		"fol_pl": _textured_material("fol_pl", true),
		"fol_rock": _textured_material("rock", false),
	}


func _textured_material(base: String, cutout: bool) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.resource_name = base
	mat.roughness = 0.85
	var albedo_path := FOLIAGE_TEX_DIR + base + "_albedo.png"
	var normal_path := FOLIAGE_TEX_DIR + base + "_normal.png"
	if ResourceLoader.exists(albedo_path):
		mat.albedo_texture = load(albedo_path)
	if ResourceLoader.exists(normal_path):
		mat.normal_enabled = true
		mat.normal_texture = load(normal_path)
	if cutout:
		mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
		mat.alpha_scissor_threshold = 0.45
		mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	return mat


func _add_trunk(body: StaticBody3D, base: Vector3, radius: float) -> void:
	var cyl := CylinderShape3D.new()
	cyl.radius = radius
	cyl.height = TREE_TRUNK_HEIGHT
	var col := CollisionShape3D.new()
	col.shape = cyl
	col.position = base + Vector3(0.0, TREE_TRUNK_HEIGHT * 0.5, 0.0)
	body.add_child(col)


func _add_multimesh(model: String, mesh: Mesh, xforms: Array) -> void:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = mesh
	mm.instance_count = xforms.size()
	for i in xforms.size():
		mm.set_instance_transform(i, xforms[i])
	var inst := MultiMeshInstance3D.new()
	inst.name = "Foliage_" + model
	inst.multimesh = mm
	inst.visibility_range_end = 140.0
	add_child(inst)


func _read_spawns() -> void:
	spawns = []
	for team in data.get("spawns", []):
		var list: Array = []
		for s in team:
			var p := Vector3(s[0], 0.0, s[1])
			p.y = ground_at(p.x, p.z)
			list.append({ "pos": p, "yaw": float(s[2]) })
		spawns.append(list)
	hotspots.clear()
	for h in data.get("hotspots", []):
		hotspots.append(Vector3(h[0], ground_at(h[0], h[1]), h[1]))


func _bake_navigation() -> void:
	nav_region = NavigationRegion3D.new()
	nav_region.name = "Nav"
	var nm := NavigationMesh.new()
	nm.geometry_parsed_geometry_type = NavigationMesh.PARSED_GEOMETRY_STATIC_COLLIDERS
	nm.geometry_collision_mask = Tuning.LAYER_SOLID
	nm.geometry_source_geometry_mode = NavigationMesh.SOURCE_GEOMETRY_GROUPS_WITH_CHILDREN
	nm.geometry_source_group_name = NAV_SOURCE_GROUP
	# multiples of the default navigation map cell (0.25 m) so nothing is rounded at bake time
	nm.agent_radius = 0.5
	nm.agent_height = 1.75
	nm.agent_max_climb = 0.5
	nm.agent_max_slope = 40.0
	nm.cell_size = 0.25
	nm.cell_height = 0.25
	var b: Dictionary = data["bounds"]
	var y_lo: float = data["water"]["y"] - 2.0
	nm.filter_baking_aabb = AABB(
		Vector3(b["x0"] - NAV_MARGIN, y_lo, b["z0"] - NAV_MARGIN),
		Vector3(b["x1"] - b["x0"] + NAV_MARGIN * 2.0, 40.0, b["z1"] - b["z0"] + NAV_MARGIN * 2.0))
	nav_region.navigation_mesh = nm
	add_child(nav_region)
	nav_region.bake_finished.connect(func(): nav_ready.emit(), CONNECT_ONE_SHOT)
	nav_region.bake_navigation_mesh(true)
