class_name Fx
extends RefCounted
## Short-lived combat effects: tracers, muzzle flashes and impact puffs. Each node frees itself.

const TRACER_LIFE := 0.06
const FLASH_LIFE := 0.05
const IMPACT_LIFE := 0.35
const TRACER_WIDTH := 0.025

static var _tracer_mat: StandardMaterial3D
static var _impact_mat: StandardMaterial3D
static var _tracer_mesh: BoxMesh      # unit length along Z, stretched per shot
static var _impact_mesh: SphereMesh


static func tracer(parent: Node, from: Vector3, to: Vector3) -> void:
	var length := from.distance_to(to)
	if length < 0.05:
		return
	if _tracer_mesh == null:
		_tracer_mesh = BoxMesh.new()
		_tracer_mesh.size = Vector3(TRACER_WIDTH, TRACER_WIDTH, 1.0)
		_tracer_mesh.material = _tracer_material()
	var mesh := MeshInstance3D.new()
	mesh.mesh = _tracer_mesh
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mesh)
	var up := Vector3.UP if absf((to - from).normalized().y) < 0.99 else Vector3.RIGHT
	mesh.look_at_from_position((from + to) * 0.5, to, up)
	mesh.scale = Vector3(1, 1, length)
	_free_after(mesh, TRACER_LIFE)


static func muzzle_flash(parent: Node, at: Vector3) -> void:
	var light := OmniLight3D.new()
	light.light_color = Color(1.0, 0.78, 0.45)
	light.light_energy = 3.0
	light.omni_range = 3.5
	light.shadow_enabled = false
	parent.add_child(light)
	light.global_position = at
	_free_after(light, FLASH_LIFE)


static func impact(parent: Node, at: Vector3, normal: Vector3) -> void:
	if _impact_mesh == null:
		_impact_mesh = SphereMesh.new()
		_impact_mesh.radius = 0.06
		_impact_mesh.height = 0.12
		_impact_mesh.radial_segments = 8
		_impact_mesh.rings = 4
		_impact_mesh.material = _impact_material()
	var mesh := MeshInstance3D.new()
	mesh.mesh = _impact_mesh
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mesh)
	mesh.global_position = at + normal * 0.03
	var tw := mesh.create_tween()
	tw.tween_property(mesh, "scale", Vector3.ONE * 3.0, IMPACT_LIFE)
	tw.tween_callback(mesh.queue_free)


static func _free_after(node: Node, seconds: float) -> void:
	node.get_tree().create_timer(seconds).timeout.connect(node.queue_free)


static func _tracer_material() -> StandardMaterial3D:
	if _tracer_mat == null:
		_tracer_mat = StandardMaterial3D.new()
		_tracer_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_tracer_mat.albedo_color = Color(1.0, 0.85, 0.5)
	return _tracer_mat


static func _impact_material() -> StandardMaterial3D:
	if _impact_mat == null:
		_impact_mat = StandardMaterial3D.new()
		_impact_mat.albedo_color = Color(0.55, 0.5, 0.42, 0.6)
		_impact_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	return _impact_mat
