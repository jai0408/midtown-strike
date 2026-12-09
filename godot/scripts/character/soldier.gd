class_name Soldier
extends CharacterBody3D
## One fighter (player or bot). A controller writes the intent fields every frame; this body moves,
## shoots and takes damage. Ported from CedarCharacter / CedarWeaponComponent / CedarHealthComponent.

signal died(victim: Soldier, killer: Soldier, headshot: bool, weapon: int)
signal damaged(victim: Soldier, amount: float, attacker: Soldier)
signal fired(shooter: Soldier)

const STANCE_BLEND := 10.0
const KICK_DECAY := 12.0
const KNIFE_REACH := 1.2

var team := 0
var display_name := ""
var is_player := false
var alive := false
var health := Tuning.MAX_HEALTH
var stance: int = Tuning.Stance.STAND
var weapons := WeaponSet.new()
var model: SoldierModel
var last_damage_time := -100.0
var last_attacker: Soldier

# --- intent, written by PlayerController / BotBrain ---
var move_input := Vector2.ZERO    # x = right, y = forward, |v| <= 1
var yaw := 0.0                    # radians; 0 faces -Z
var pitch := 0.0                  # radians; + looks up
var want_fire := false
var want_ads := false
var want_jump := false
var aim_origin := Vector3.ZERO    # where shots start (camera for the player, eyes for bots)
var aim_dir := Vector3.FORWARD

var ads_k := 0.0
var _capsule: CapsuleShape3D
var _shape: CollisionShape3D
var _trigger_was_down := false
var _prone_k := 0.0
var _shown_weapon := -1


func _ready() -> void:
	collision_layer = Tuning.LAYER_ACTORS
	collision_mask = Tuning.LAYER_SOLID | Tuning.LAYER_ACTORS
	floor_max_angle = deg_to_rad(46.0)
	floor_snap_length = 0.4
	_capsule = CapsuleShape3D.new()
	_capsule.radius = Tuning.CAPSULE_RADIUS
	_shape = CollisionShape3D.new()
	_shape.shape = _capsule
	add_child(_shape)
	_apply_capsule(Tuning.Stance.STAND)
	model = SoldierModel.new()
	model.name = "Model"
	add_child(model)
	model.setup(self)
	weapons.changed.connect(_on_weapons_changed)
	_on_weapons_changed()


func spawn(pos: Vector3, facing: float) -> void:
	global_position = pos + Vector3(0, 0.05, 0)
	velocity = Vector3.ZERO
	yaw = facing
	pitch = 0.0
	health = Tuning.MAX_HEALTH
	alive = true
	stance = Tuning.Stance.STAND
	_apply_capsule(stance)
	weapons.refill()
	collision_layer = Tuning.LAYER_ACTORS
	want_fire = false
	want_ads = false
	ads_k = 0.0
	_prone_k = 0.0
	_trigger_was_down = false
	model.set_hitboxes_enabled(true)
	model.set_alive_pose(true)
	model.visible = true
	model.play_once("idle")


func eye_position() -> Vector3:
	return global_position + Vector3(0, Tuning.STANCE_HALF_HEIGHT[stance] * 2.0 - 0.12, 0)


func chest_position() -> Vector3:
	return global_position + Vector3(0, Tuning.STANCE_HALF_HEIGHT[stance] * 1.2, 0)


func forward() -> Vector3:
	return Vector3(-sin(yaw), 0, -cos(yaw))


func set_stance(s: int) -> void:
	if not alive or s == stance:
		return
	if s == Tuning.Stance.PRONE and not is_on_floor():
		return
	var taller: bool = Tuning.STANCE_HALF_HEIGHT[s] > Tuning.STANCE_HALF_HEIGHT[stance]
	if taller and not _has_headroom(s):
		return
	stance = s
	_apply_capsule(s)


func toggle_stance(s: int) -> void:
	set_stance(Tuning.Stance.STAND if stance == s else s)


func request_reload() -> void:
	if alive:
		weapons.start_reload()


func _physics_process(delta: float) -> void:
	if not alive:
		velocity.y -= Tuning.GRAVITY * delta
		velocity.x = move_toward(velocity.x, 0, 8.0 * delta)
		velocity.z = move_toward(velocity.z, 0, 8.0 * delta)
		move_and_slide()
		return
	weapons.tick(delta)
	_regen(delta)
	_move(delta)
	_update_aim(delta)
	_handle_trigger()


func _move(delta: float) -> void:
	rotation.y = yaw
	var speed: float = Tuning.STANCE_SPEED[stance]
	if stance == Tuning.Stance.STAND and want_ads:
		speed = Tuning.ADS_SPEED
	var input := move_input.limit_length(1.0)
	if stance == Tuning.Stance.PRONE:
		input.x = 0.0   # no sideways crawl; the stick turns instead (see PlayerController)
	var wish := (global_transform.basis * Vector3(input.x, 0, -input.y)) * speed
	var accel := 14.0 if is_on_floor() else 3.0
	velocity.x = move_toward(velocity.x, wish.x, accel * speed * delta)
	velocity.z = move_toward(velocity.z, wish.z, accel * speed * delta)
	if is_on_floor():
		if want_jump and stance == Tuning.Stance.STAND:
			velocity.y = Tuning.JUMP_VELOCITY
			model.play_once("jump_start")
	else:
		velocity.y -= Tuning.GRAVITY * delta
	want_jump = false
	move_and_slide()
	var local_vel := global_transform.basis.inverse() * velocity
	model.update_locomotion(local_vel, stance, is_on_floor())


func _update_aim(delta: float) -> void:
	var k := 1.0 - exp(-STANCE_BLEND * delta)
	var ads_target := 1.0 if want_ads and weapons.current() != Tuning.Weapon.KNIFE else 0.0
	ads_k = lerpf(ads_k, ads_target, k)
	_prone_k = lerpf(_prone_k, 1.0 if stance == Tuning.Stance.PRONE else 0.0, k)
	var rig := model.aim_rig
	if rig == null:
		return
	rig.aim_pitch = pitch
	rig.ads = ads_k
	rig.reload = weapons.reload_progress() if weapons.is_reloading() else 0.0
	rig.prone = _prone_k
	rig.kick = maxf(rig.kick - KICK_DECAY * delta * maxf(rig.kick, 0.2), 0.0)


func _handle_trigger() -> void:
	var spec := weapons.spec()
	var pressed_now: bool = want_fire and (spec["auto"] or not _trigger_was_down)
	_trigger_was_down = want_fire
	if not pressed_now:
		return
	if weapons.needs_reload():
		weapons.start_reload()
		return
	if not weapons.try_consume():
		return
	if weapons.current() == Tuning.Weapon.KNIFE:
		_knife_swing()
	else:
		_fire_bullet(spec)
	fired.emit(self)


func _fire_bullet(spec: Dictionary) -> void:
	var spread_deg: float = lerpf(spec["hip"], spec["ads"], ads_k)
	if stance == Tuning.Stance.CROUCH:
		spread_deg *= lerpf(Tuning.CROUCH_HIP_SPREAD, 1.0, ads_k)
	elif stance == Tuning.Stance.PRONE:
		spread_deg *= lerpf(Tuning.PRONE_HIP_SPREAD, Tuning.PRONE_ADS_SPREAD, ads_k)
	var dir := _spread(aim_dir.normalized(), deg_to_rad(spread_deg * 0.5))   # spread is the full cone; VRandCone takes the half-angle
	var range_m: float = spec["range"]
	var hit := _raycast(aim_origin, aim_origin + dir * range_m)
	var end := aim_origin + dir * range_m
	if not hit.is_empty():
		end = hit["position"]
		_apply_hit(hit, spec, aim_origin.distance_to(end))
	var muzzle := model.muzzle_position()
	var fx_root := get_tree().current_scene
	Fx.tracer(fx_root, muzzle, end)
	Fx.muzzle_flash(fx_root, muzzle)
	if not hit.is_empty() and not hit["collider"] is Area3D:
		Fx.impact(fx_root, end, hit["normal"])
	var recoil: float = spec["recoil"] * (Tuning.PRONE_RECOIL if stance == Tuning.Stance.PRONE else 1.0)
	model.aim_rig.kick = minf(model.aim_rig.kick + recoil, 3.0)
	pitch = clampf(pitch + deg_to_rad(recoil) * 0.5, deg_to_rad(Tuning.PITCH_MIN), deg_to_rad(Tuning.PITCH_MAX))


func _knife_swing() -> void:
	model.play_once("melee")
	var space := get_world_3d().direct_space_state
	var q := PhysicsShapeQueryParameters3D.new()
	var s := SphereShape3D.new()
	s.radius = Tuning.KNIFE_RADIUS + 0.3
	q.shape = s
	q.transform = Transform3D(Basis(), chest_position() + forward() * KNIFE_REACH)
	q.collision_mask = Tuning.LAYER_HITBOX
	q.collide_with_areas = true
	q.collide_with_bodies = false
	for r in space.intersect_shape(q, 8):
		var target: Soldier = r["collider"].get_meta("soldier", null)
		if target and target != self and target.team != team and target.alive and _clear_line(chest_position(), target.chest_position()):
			target.take_damage(Tuning.weapon(Tuning.Weapon.KNIFE)["dmg"], self, false, Tuning.Weapon.KNIFE)
			return


func _apply_hit(hit: Dictionary, spec: Dictionary, dist: float) -> void:
	var col = hit["collider"]
	if not col is Area3D:
		return
	var target: Soldier = col.get_meta("soldier", null)
	if target == null or target == self or target.team == team:
		return
	var head: bool = col.get_meta("head", false)
	var span: float = maxf(spec["range"] - spec["falloff"], 0.001)
	var falloff_t := clampf((dist - spec["falloff"]) / span, 0.0, 1.0)
	var dmg: float = spec["dmg"] * lerpf(1.0, spec["min_frac"], falloff_t)
	if head:
		dmg *= Tuning.HEADSHOT_MULT
	target.take_damage(dmg, self, head, weapons.current())


func take_damage(amount: float, attacker: Soldier, headshot: bool, weapon_id: int) -> void:
	if not alive:
		return
	health -= amount
	last_damage_time = Time.get_ticks_msec() / 1000.0
	last_attacker = attacker
	damaged.emit(self, amount, attacker)
	if health <= 0.0:
		_die(attacker, headshot, weapon_id)
	elif move_input == Vector2.ZERO:
		model.play_once("hit_flinch")


func _die(killer: Soldier, headshot: bool, weapon_id: int) -> void:
	alive = false
	health = 0.0
	want_fire = false
	collision_layer = 0
	model.set_hitboxes_enabled(false)
	model.set_alive_pose(false)
	var from_front := killer != null and forward().dot(killer.global_position - global_position) > 0.0
	model.play_once("death_back" if from_front else "death_fwd")
	died.emit(self, killer, headshot, weapon_id)


func _regen(delta: float) -> void:
	var now := Time.get_ticks_msec() / 1000.0
	if health < Tuning.MAX_HEALTH and now - last_damage_time > Tuning.REGEN_DELAY:
		health = minf(health + Tuning.REGEN_PER_S * delta, Tuning.MAX_HEALTH)


func _raycast(from: Vector3, to: Vector3) -> Dictionary:
	var q := PhysicsRayQueryParameters3D.create(from, to, Tuning.LAYER_BULLET | Tuning.LAYER_HITBOX)
	q.collide_with_areas = true
	q.exclude = model.hitboxes.map(func(a): return a.get_rid())
	return get_world_3d().direct_space_state.intersect_ray(q)


func _spread(dir: Vector3, cone: float) -> Vector3:
	if cone <= 0.0:
		return dir
	var side := dir.cross(Vector3.UP).normalized()
	if side.length_squared() < 0.01:
		side = Vector3.RIGHT
	var up := side.cross(dir).normalized()
	var a := randf() * TAU
	var r := sqrt(randf()) * tan(cone)
	return (dir + (side * cos(a) + up * sin(a)) * r).normalized()


func _apply_capsule(s: int) -> void:
	var half: float = Tuning.STANCE_HALF_HEIGHT[s]
	_capsule.height = maxf(half * 2.0, Tuning.CAPSULE_RADIUS * 2.0 + 0.01)
	_shape.position = Vector3(0, half, 0)


## True when a capsule of stance `s` fits where the soldier stands.
func _has_headroom(s: int) -> bool:
	var half: float = Tuning.STANCE_HALF_HEIGHT[s]
	var probe := CapsuleShape3D.new()
	probe.radius = Tuning.CAPSULE_RADIUS * 0.9
	probe.height = maxf(half * 2.0, probe.radius * 2.0 + 0.01)
	var q := PhysicsShapeQueryParameters3D.new()
	q.shape = probe
	q.transform = Transform3D(Basis(), global_position + Vector3(0, half + 0.05, 0))
	q.collision_mask = Tuning.LAYER_SOLID
	return get_world_3d().direct_space_state.intersect_shape(q, 1).is_empty()


func _clear_line(from: Vector3, to: Vector3) -> bool:
	var q := PhysicsRayQueryParameters3D.create(from, to, Tuning.LAYER_BULLET)
	return get_world_3d().direct_space_state.intersect_ray(q).is_empty()


func _on_weapons_changed() -> void:
	if model and weapons.current() != _shown_weapon:
		_shown_weapon = weapons.current()
		model.set_weapon(_shown_weapon)
