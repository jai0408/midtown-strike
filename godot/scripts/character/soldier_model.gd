class_name SoldierModel
extends Node3D
## Visual half of a soldier: the procedural soldier GLB (25 bones, 23 clips), locomotion clip choice,
## weapon models on a chest mount, two-hand IK onto the grips, and bone-following hitboxes.

const SOLDIER_SCENE := "res://assets/soldier.glb"
const WEAPON_DIR := "res://assets/weapons/"
const POINTS_PATH := "res://data/weapon_points.json"
const BLEND := 0.18
const LOOPING := ["idle", "walk_fwd", "walk_back", "walk_left", "walk_right", "run_fwd", "run_back",
	"run_left", "run_right", "sprint", "crouch_idle", "crouch_walk", "prone_idle", "prone_crawl", "fall_loop"]
const DIR_HYSTERESIS := 0.17
const HEAD_RADIUS := 0.14
const BODY_SIZE := Vector3(0.46, 0.62, 0.32)
const LEG_SIZE := Vector3(0.36, 0.85, 0.28)
static var KNIFE_IN_HAND := Transform3D(Basis.from_euler(Vector3(-PI * 0.5, 0, 0)), Vector3(0, 0.08, 0))

var skeleton: Skeleton3D
var anim: AnimationPlayer
var aim_rig: SoldierAimRig
var ik: TwoBoneIK3D
var mount: Node3D
var hitboxes: Array[Area3D] = []
var _weapon_nodes := {}
var _points := {}
var _muzzle: Marker3D
var _clip := ""
var _dir := "fwd"
var _owner_soldier: Node
var _hand_r: BoneAttachment3D
var _oneshot_until := 0.0   # locomotion waits until a one-shot clip (melee, flinch, jump) has played


func setup(owner_soldier: Node) -> void:
	_owner_soldier = owner_soldier
	var scene: PackedScene = load(SOLDIER_SCENE)
	if scene == null:
		push_error("SoldierModel: missing %s (run tools/godot_sync_assets.sh)" % SOLDIER_SCENE)
		return
	var root := scene.instantiate()
	add_child(root)
	skeleton = root.find_child("Skeleton3D", true, false)
	anim = root.find_child("AnimationPlayer", true, false)
	_points = _load_points()
	for clip in LOOPING:
		if anim and anim.has_animation(clip):
			anim.get_animation(clip).loop_mode = Animation.LOOP_LINEAR
	_hide_lod1(root)
	_build_mount()
	_build_rig()
	_build_hitboxes()


func set_weapon(id: int) -> void:
	var spec := Tuning.weapon(id)
	var model_name: String = spec["model"]
	for key in _weapon_nodes:
		_weapon_nodes[key].visible = key == model_name
	var is_knife := id == Tuning.Weapon.KNIFE
	aim_rig.pose_name = "pistol" if id == Tuning.Weapon.PISTOL else ("sniper" if id == Tuning.Weapon.SNIPER else "rifle")
	aim_rig.mount = null if is_knife else mount
	ik.active = not is_knife
	_hold_knife(is_knife)
	_place_markers(model_name)


func muzzle_position() -> Vector3:
	return _muzzle.global_position if _muzzle and mount.visible else global_position + Vector3(0, 1.4, 0)


## Picks and plays the locomotion clip from the soldier's local-space velocity.
func update_locomotion(local_vel: Vector3, stance: int, on_floor: bool) -> void:
	var speed := Vector2(local_vel.x, local_vel.z).length()
	if Time.get_ticks_msec() / 1000.0 < _oneshot_until:
		return
	if not on_floor:
		_play("fall_loop")
		return
	match stance:
		Tuning.Stance.PRONE:
			_play("prone_crawl" if speed > Tuning.IDLE_SPEED * 0.4 else "prone_idle", speed / 0.5)
		Tuning.Stance.CROUCH:
			_play("crouch_walk" if speed > Tuning.IDLE_SPEED else "crouch_idle", speed / Tuning.REF_WALK_SPEED)
		_:
			if speed < Tuning.IDLE_SPEED:
				_play("idle")
				return
			_pick_dir(local_vel)
			var running := speed > Tuning.WALK_CYCLE_THRESHOLD
			var ref := Tuning.REF_JOG_SPEED if running else Tuning.REF_WALK_SPEED
			_play(("run_" if running else "walk_") + _dir, speed / ref)


func play_once(clip: String) -> void:
	if anim and anim.has_animation(clip):
		_clip = clip
		anim.play(clip, BLEND)
		anim.speed_scale = 1.0
		var length := anim.get_animation(clip).length
		_oneshot_until = Time.get_ticks_msec() / 1000.0 + (length - BLEND if clip != "idle" else 0.0)


## Death drops the aim bend and hand IK so the death clip plays as authored; respawn restores them.
func set_alive_pose(alive: bool) -> void:
	if aim_rig:
		aim_rig.active = alive
	if ik:
		ik.active = alive and _owner_soldier.weapons.current() != Tuning.Weapon.KNIFE
	mount.visible = alive
	_oneshot_until = 0.0


func set_hitboxes_enabled(on: bool) -> void:
	for a in hitboxes:
		a.set_deferred("monitorable", on)
		a.collision_layer = Tuning.LAYER_HITBOX if on else 0


func _play(clip: String, rate: float = 1.0) -> void:
	if anim == null or not anim.has_animation(clip):
		return
	if clip != _clip:
		_clip = clip
		anim.play(clip, BLEND)
	anim.speed_scale = clampf(rate, 0.5, 1.6) if rate > 0.0 else 1.0


func _pick_dir(v: Vector3) -> void:
	# -Z is forward in model space; keep the current direction unless another axis clearly wins
	var fwd := -v.z
	var right := v.x
	var scores := { "fwd": fwd, "back": -fwd, "right": right, "left": -right }
	var best := _dir
	for d in scores:
		if scores[d] > scores[best] + DIR_HYSTERESIS * Vector2(v.x, v.z).length():
			best = d
	_dir = best


func _hide_lod1(root: Node) -> void:
	var lod1 := root.find_child("Soldier_LOD1", true, false)
	if lod1:
		lod1.visible = false


func _load_points() -> Dictionary:
	var f := FileAccess.open(POINTS_PATH, FileAccess.READ)
	if f == null:
		push_warning("SoldierModel: no %s; hands will not grip" % POINTS_PATH)
		return {}
	var parsed = JSON.parse_string(f.get_as_text())
	return parsed if parsed is Dictionary else {}


func _build_mount() -> void:
	mount = Node3D.new()
	mount.name = "WeaponMount"
	mount.top_level = true
	add_child(mount)
	for model_name: String in ["m4", "m1911", "ksr29", "sword"]:
		var path := WEAPON_DIR + model_name + ".glb"
		if not ResourceLoader.exists(path):
			continue
		var w: Node3D = load(path).instantiate()
		w.name = model_name
		w.visible = false
		mount.add_child(w)
		_weapon_nodes[model_name] = w
	for marker_name in ["GripR", "GripL", "Muzzle", "PoleR", "PoleL"]:
		var m := Marker3D.new()
		m.name = marker_name
		mount.add_child(m)
	_muzzle = mount.get_node("Muzzle")
	mount.get_node("PoleR").position = Vector3(0.45, -0.5, 0.35)
	mount.get_node("PoleL").position = Vector3(-0.45, -0.5, 0.1)


## The knife rides in the right hand; guns sit on the chest mount and the hands reach for them.
func _hold_knife(on: bool) -> void:
	var knife: Node3D = _weapon_nodes.get("sword")
	if knife == null or skeleton == null:
		return
	if _hand_r == null:
		_hand_r = BoneAttachment3D.new()
		_hand_r.bone_name = "handR"
		skeleton.add_child(_hand_r)
	var parent := _hand_r if on else mount
	if knife.get_parent() != parent:
		knife.reparent(parent, false)
	knife.transform = KNIFE_IN_HAND if on else Transform3D.IDENTITY


func _place_markers(model_name: String) -> void:
	var p: Dictionary = _points.get(model_name, {})
	var get_v := func(key: String, fallback: Vector3) -> Vector3:
		return Vector3(p[key][0], p[key][1], p[key][2]) if p.has(key) else fallback
	mount.get_node("GripR").position = get_v.call("right", Vector3(0, -0.04, 0.03))
	mount.get_node("GripL").position = get_v.call("left", Vector3(0, 0.0, -0.25))
	_muzzle.position = get_v.call("muzzle", Vector3(0, 0.05, -0.5))


func _build_rig() -> void:
	aim_rig = SoldierAimRig.new()
	aim_rig.name = "AimRig"
	skeleton.add_child(aim_rig)
	ik = TwoBoneIK3D.new()
	ik.name = "HandIK"
	skeleton.add_child(ik)
	ik.setting_count = 2
	_setup_arm(0, "R")
	_setup_arm(1, "L")


func _setup_arm(i: int, side: String) -> void:
	ik.set_root_bone_name(i, "upperArm" + side)
	ik.set_middle_bone_name(i, "forearm" + side)
	ik.set_end_bone_name(i, "hand" + side)
	ik.set_target_node(i, ik.get_path_to(mount.get_node("Grip" + side)))
	ik.set_pole_node(i, ik.get_path_to(mount.get_node("Pole" + side)))


func _build_hitboxes() -> void:
	_add_hitbox("head", _sphere(HEAD_RADIUS), Vector3(0, 0.08, 0), true)
	_add_hitbox("chest", _box(BODY_SIZE), Vector3(0, 0.05, 0), false)
	_add_hitbox("hips", _box(LEG_SIZE), Vector3(0, -0.3, 0), false)


func _add_hitbox(bone: String, shape: Shape3D, offset: Vector3, is_head: bool) -> void:
	var att := BoneAttachment3D.new()
	att.bone_name = bone
	skeleton.add_child(att)
	var area := Area3D.new()
	area.collision_layer = Tuning.LAYER_HITBOX
	area.collision_mask = 0
	area.monitoring = false
	area.set_meta("soldier", _owner_soldier)
	area.set_meta("head", is_head)
	var col := CollisionShape3D.new()
	col.shape = shape
	col.position = offset
	area.add_child(col)
	att.add_child(area)
	hitboxes.append(area)


func _sphere(r: float) -> SphereShape3D:
	var s := SphereShape3D.new()
	s.radius = r
	return s


func _box(size: Vector3) -> BoxShape3D:
	var b := BoxShape3D.new()
	b.size = size
	return b
