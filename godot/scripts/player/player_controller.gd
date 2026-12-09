class_name PlayerController
extends Node3D
## Drives the player's Soldier and owns the over-the-shoulder camera. Keyboard + mouse on desktop;
## the touch overlay feeds the same API (set_move / add_look / press / set_fire / set_ads).
## Ported from CedarPlayerController + the camera parts of CedarCharacter.

const MOUSE_DEG_PER_PX := 0.12
const SHOULDER_X := 0.45
const ARM_MARGIN := 0.15

var soldier: Soldier
var tdm: Node   # set by tdm.gd; input stops once tdm.over
var camera: Camera3D
var _arm: SpringArm3D
var _pivot: Node3D
var _touch_move := Vector2.ZERO
var _touch_fire := false
var _touch_ads := false
var _ads_toggled := false
var _look_scale := 1.0


func _ready() -> void:
	_pivot = Node3D.new()
	_pivot.name = "CameraPivot"
	_pivot.top_level = true
	add_child(_pivot)
	_arm = SpringArm3D.new()
	_arm.collision_mask = Tuning.LAYER_CAMERA
	_arm.margin = ARM_MARGIN
	_arm.spring_length = Tuning.HIP_ARM
	_pivot.add_child(_arm)
	camera = Camera3D.new()
	camera.keep_aspect = Camera3D.KEEP_WIDTH   # Unreal FOVs are horizontal
	camera.fov = Tuning.HIP_FOV
	camera.near = 0.05
	camera.far = 1200.0
	_arm.add_child(camera)
	camera.current = true
	if soldier:
		_arm.add_excluded_object(soldier.get_rid())


func _unhandled_input(event: InputEvent) -> void:
	if soldier == null:
		return
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		add_look(event.relative * MOUSE_DEG_PER_PX / (Tuning.LOOK_DEG_PER_100PX / 100.0))
	elif event is InputEventMouseButton and event.pressed and Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
		if DisplayServer.is_touchscreen_available() or _match_over():
			return
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	elif event.is_action_pressed("ui_cancel"):
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	for action in ["crouch", "prone", "reload", "swap_weapon", "jump"]:
		if event.is_action_pressed(action):
			press(action)


## Look input in pixels of finger/mouse travel (Tuning.LOOK_DEG_PER_100PX degrees per 100 px).
func add_look(px: Vector2) -> void:
	if soldier == null or not soldier.alive:
		return
	var deg_per_px := Tuning.LOOK_DEG_PER_100PX / 100.0 * _look_scale
	soldier.yaw -= deg_to_rad(px.x * deg_per_px)
	var pitch_deg := rad_to_deg(soldier.pitch) - px.y * deg_per_px
	soldier.pitch = deg_to_rad(clampf(pitch_deg, Tuning.PITCH_MIN, Tuning.PITCH_MAX))


func set_move(v: Vector2) -> void:
	_touch_move = v


func set_fire(on: bool) -> void:
	_touch_fire = on


func set_ads(on: bool) -> void:
	_touch_ads = on


func press(action: String) -> void:
	if soldier == null or not soldier.alive:
		return
	match action:
		"crouch":
			soldier.toggle_stance(Tuning.Stance.CROUCH)
		"prone":
			soldier.toggle_stance(Tuning.Stance.PRONE)
		"reload":
			soldier.request_reload()
		"swap_weapon":
			soldier.weapons.swap()
		"knife":
			soldier.weapons.select(2 if soldier.weapons.index != 2 else 0)
			_ads_toggled = false
		"jump":
			if soldier.stance != Tuning.Stance.STAND:
				soldier.set_stance(Tuning.Stance.STAND)
			else:
				soldier.want_jump = true
		"ads_toggle":
			_ads_toggled = not _ads_toggled


func _process(delta: float) -> void:
	if soldier == null:
		return
	_write_intent(delta)
	_update_camera(delta)
	_write_aim()


func _match_over() -> bool:
	return tdm != null and tdm.over


func _write_intent(delta: float) -> void:
	if not soldier.alive or _match_over():
		_ads_toggled = false
		soldier.move_input = Vector2.ZERO
		soldier.want_fire = false
		soldier.want_ads = false
		return
	var kb := Input.get_vector("move_left", "move_right", "move_back", "move_forward")
	var move := _touch_move if _touch_move.length_squared() > kb.length_squared() else kb
	if soldier.stance == Tuning.Stance.PRONE and absf(move.x) > 0.2:
		soldier.yaw -= deg_to_rad(Tuning.PRONE_TURN_DEG) * move.x * delta
	soldier.move_input = move
	var mouse_fire := Input.is_action_pressed("fire") and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
	soldier.want_fire = mouse_fire or _touch_fire
	soldier.want_ads = Input.is_action_pressed("aim") or _touch_ads or _ads_toggled
	_look_scale = lerpf(1.0, soldier.weapons.spec()["ads_fov"] / Tuning.HIP_FOV, soldier.ads_k)


func _update_camera(delta: float) -> void:
	var k := 1.0 - exp(-Tuning.CAMERA_BLEND * delta)
	var head_y: float = Tuning.STANCE_HALF_HEIGHT[soldier.stance] * 2.0 - 0.25 + Tuning.STANCE_BOOM_Z[soldier.stance] * 0.4
	var target := soldier.global_position + Vector3(0, head_y, 0)
	_pivot.global_position = _pivot.global_position.lerp(target, k) if _pivot.global_position.distance_to(target) < 3.0 else target
	_pivot.rotation = Vector3(soldier.pitch, soldier.yaw, 0)
	var spec := soldier.weapons.spec()
	var ads := soldier.ads_k
	_arm.spring_length = lerpf(Tuning.HIP_ARM, Tuning.ADS_ARM, ads)
	_arm.position = Vector3(lerpf(SHOULDER_X, SHOULDER_X * 0.6, ads), 0, 0)
	var fov_target := lerpf(Tuning.HIP_FOV, spec["ads_fov"], ads)
	camera.fov = lerpf(camera.fov, fov_target, k)


func _write_aim() -> void:
	var dir := -camera.global_transform.basis.z
	# start level with the soldier along the aim (CedarCharacter::GetAimRay): the shot never hits a wall
	# behind the player and never starts past a wall in front of them
	var skip := maxf((soldier.global_position - camera.global_position).dot(dir), 0.0)
	soldier.aim_origin = camera.global_position + dir * skip
	soldier.aim_dir = dir
