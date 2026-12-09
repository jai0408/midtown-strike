extends Node
## Bot controller: perception, tactical state machine and aim, ported from CedarAIController.cpp and
## CedarAITactics.cpp. Writes only the Soldier intent fields; tdm.gd adds it as the bot's "Brain" child.

enum State { PATROL, ENGAGE, TAKE_COVER, IN_COVER, SUPPRESS, HUNT, RETREAT, FLANK }

const THINK_MIN := 0.2
const THINK_MAX := 0.3
const SUPPRESS_WINDOW := 3.0
const HUNT_AFTER := 6.0
const FORGET_AFTER := 20.0
const FLANK_OFFSET := 16.0
const STRAFE := 3.5
const AT_GOAL := 1.5
const AT_COVER := 0.35      # cover and peek spots need a tight arrival, or the sidestep never happens
const FLANK_TIMEOUT := 10.0
const HEARD_AGE := 1.0      # a heard or felt enemy counts as seen this long ago (not in sight, but fresh)
const PEEK := Vector2(1.2, 2.4)
const DUCK := Vector2(0.8, 1.6)
const COVER_STAY := 12.0
const RETREAT_RECOVER := 85.0
const STUCK_DIST := 0.4
const STUCK_TIME := 3.0
const JITTER_EVERY := 0.35
const SETTLED_ERR := 0.33
const REF_RANGE := 30.0
const SIDESTEP := 0.9

var soldier: Soldier
var tdm: Node
var role := "Assault"

var state: int = State.PATROL
var agent: NavigationAgent3D
var spec: Dictionary
var target: Soldier
var last_known := Vector3.ZERO
var last_seen := -100.0
var seen_since := -100.0
var goal := Vector3.INF
var cover := {}
var cover_until := 0.0
var peeking := true
var peek_toggle := 0.0
var _now := 0.0
var _next_think := 0.0
var _next_perceive := 0.0
var _err := Vector2.ZERO
var _next_jitter := 0.0
var _burst_left := 0
var _pause_until := 0.0
var _aim_head := false
var _pulse := false
var _stuck_pos := Vector3.ZERO
var _stuck_since := 0.0
var _ready_frames := 2
var _flank_until := 0.0


func _ready() -> void:
	spec = Tuning.bot_spec()
	agent = NavigationAgent3D.new()
	agent.path_desired_distance = 0.8
	agent.target_desired_distance = 0.3
	agent.radius = 0.5
	agent.height = 1.75
	soldier.add_child.call_deferred(agent)
	soldier.damaged.connect(_on_damaged)
	soldier.fired.connect(_on_own_shot)
	tdm.soldier_fired.connect(_on_fired)


func _physics_process(delta: float) -> void:
	_now = tdm.now()
	if not soldier.alive or tdm.over or _ready_frames > 0:
		_ready_frames = maxi(_ready_frames - 1, 0)
		soldier.want_fire = false
		soldier.move_input = Vector2.ZERO
		if not soldier.alive:
			_reset_after_death()
		return
	if _now >= _next_perceive:
		_next_perceive = _now + Tuning.BOT_PERCEIVE_S
		_perceive()
	if _now >= _next_think:
		_next_think = _now + randf_range(THINK_MIN, THINK_MAX)
		_think()
	_steer()
	_aim_and_fire(delta)


# --- perception -------------------------------------------------------------------------------------

func _perceive() -> void:
	var best: Soldier = null
	var best_d := INF
	var eye := soldier.eye_position()
	var fwd := soldier.forward()
	var half_fov := deg_to_rad(float(spec["fov"]) * 0.5)
	for e: Soldier in tdm.enemies_of(soldier.team):
		var to := e.chest_position() - eye
		var d := to.length()
		var close := d < Tuning.BOT_CLOSE_AWARENESS
		if d > float(spec["sight"]) and not close:
			continue
		if not close and fwd.angle_to(Vector3(to.x, 0, to.z)) > half_fov:
			continue
		if not _has_los(eye, e.chest_position()):
			continue
		var score := d * (0.5 if e == target else 1.0)
		if score < best_d:
			best_d = score
			best = e
	if best:
		if best != target or _now - last_seen > 1.0:
			seen_since = _now
		target = best
		last_known = best.global_position
		last_seen = _now
		tdm.report_contact(soldier.team, best)


func _has_los(from: Vector3, to: Vector3) -> bool:
	var q := PhysicsRayQueryParameters3D.create(from, to, Tuning.LAYER_SIGHT)
	return soldier.get_world_3d().direct_space_state.intersect_ray(q).is_empty()


func _sees_target() -> bool:
	return target != null and is_instance_valid(target) and target.alive and _now - last_seen < 0.5


func _on_fired(shooter: Soldier) -> void:
	if shooter.team == soldier.team or not soldier.alive:
		return
	if shooter.global_position.distance_to(soldier.global_position) > float(spec["hear"]):
		return
	if not _sees_target():
		_heard(shooter)
		if state == State.PATROL:
			_set_state(State.HUNT)


func _on_damaged(_victim: Soldier, _amount: float, attacker: Soldier) -> void:
	if attacker and attacker.alive and not _sees_target():
		_heard(attacker)
		if state == State.PATROL:
			_set_state(State.ENGAGE)


func _heard(enemy: Soldier) -> void:
	target = enemy
	last_known = enemy.global_position
	last_seen = _now - HEARD_AGE


# --- tactics ----------------------------------------------------------------------------------------

func _think() -> void:
	var sees := _sees_target()
	if sees and soldier.health < float(spec["retreat_hp"]) and state != State.RETREAT:
		if _try_cover(true):
			_set_state(State.RETREAT)
			return
	match state:
		State.PATROL: _think_patrol(sees)
		State.ENGAGE: _think_engage(sees)
		State.TAKE_COVER: _think_take_cover(sees)
		State.IN_COVER: _think_in_cover(sees)
		State.SUPPRESS: _think_suppress(sees)
		State.HUNT: _think_hunt(sees)
		State.RETREAT: _think_retreat()
		State.FLANK: _think_flank(sees)
	_check_stuck()


func _think_patrol(sees: bool) -> void:
	if sees:
		_engage_decision()
		return
	var contact: Dictionary = tdm.latest_contact(soldier.team)
	if not contact.is_empty() and _now - float(contact["time"]) < Tuning.CONTACT_MEMORY:
		var pos: Vector3 = contact["pos"]
		if goal == Vector3.INF or _at_goal() or goal.distance_to(pos) > 10.0:
			_go(pos + _rand_flat() * randf_range(2.0, 8.0))
	elif goal == Vector3.INF or _at_goal():
		_go(_patrol_point())


func _think_engage(sees: bool) -> void:
	if not sees:
		_lost_contact()
		return
	if goal == Vector3.INF or _at_goal():
		var side := soldier.forward().cross(Vector3.UP).normalized()
		_go(soldier.global_position + side * STRAFE * (1.0 if randf() < 0.5 else -1.0))


func _think_take_cover(sees: bool) -> void:
	if cover.is_empty():
		_set_state(State.ENGAGE if sees else State.HUNT)
	elif _at_goal():
		cover_until = _now + COVER_STAY
		_set_state(State.IN_COVER)


func _think_in_cover(sees: bool) -> void:
	if _now > cover_until or (not sees and _now - last_seen > HUNT_AFTER):
		BotCover.release(soldier)
		cover = {}
		_set_state(State.HUNT)
		return
	if _now >= peek_toggle or (peeking and soldier.weapons.is_reloading()):
		peeking = not peeking and not soldier.weapons.is_reloading()
		peek_toggle = _now + (randf_range(PEEK.x, PEEK.y) if peeking else randf_range(DUCK.x, DUCK.y))
		var pos: Vector3 = cover["pos"]
		if cover["low"]:
			soldier.set_stance(Tuning.Stance.STAND if peeking else Tuning.Stance.CROUCH)
		else:
			var normal: Vector3 = cover["normal"]
			_go(pos + normal.cross(Vector3.UP) * SIDESTEP if peeking else pos)


func _think_suppress(sees: bool) -> void:
	if sees:
		_set_state(State.ENGAGE)
	elif _now - last_seen > SUPPRESS_WINDOW:
		_set_state(State.HUNT)


func _think_hunt(sees: bool) -> void:
	if sees:
		_engage_decision()
		return
	if _now - last_seen > FORGET_AFTER or (goal != Vector3.INF and _at_goal()):
		_set_state(State.PATROL)
		goal = Vector3.INF
	elif goal == Vector3.INF or goal.distance_to(last_known) > 4.0:
		_go(last_known)


## Run wide of the target (shooting on the way if it shows), then turn in and hunt it from the side.
func _think_flank(sees: bool) -> void:
	if _at_goal() or _now > _flank_until:
		goal = Vector3.INF
		_set_state(State.ENGAGE if sees else State.HUNT)


func _think_retreat() -> void:
	if soldier.health >= RETREAT_RECOVER:
		BotCover.release(soldier)
		cover = {}
		soldier.set_stance(Tuning.Stance.STAND)
		_set_state(State.PATROL)
	elif _at_goal():
		soldier.set_stance(Tuning.Stance.CROUCH)


func _engage_decision() -> void:
	if randf() < float(spec["cover"]) and _try_cover(false):
		_set_state(State.TAKE_COVER)
		return
	var flank_mult := 0.0 if role == "Overwatch" else (1.5 if role == "Flanker" else 0.4)
	if randf() < float(spec["flank"]) * flank_mult and target:
		var to := (target.global_position - soldier.global_position).normalized()
		var side := to.cross(Vector3.UP) * (1.0 if randf() < 0.5 else -1.0)
		_set_state(State.FLANK)
		_go(target.global_position + side * FLANK_OFFSET)
		_flank_until = _now + FLANK_TIMEOUT
		return
	_set_state(State.ENGAGE)


func _lost_contact() -> void:
	if spec["suppress"] and _now - last_seen < SUPPRESS_WINDOW:
		_set_state(State.SUPPRESS)
	else:
		_set_state(State.HUNT)


func _try_cover(away: bool) -> bool:
	var threat := target.global_position if target and is_instance_valid(target) else last_known
	cover = BotCover.find(soldier, soldier.global_position, threat, _now, away)
	if cover.is_empty():
		return false
	_go(cover["pos"])
	return true


func _set_state(s: int) -> void:
	if s == state:
		return
	state = s
	_stuck_since = _now
	_stuck_pos = soldier.global_position
	if s != State.IN_COVER and s != State.RETREAT and soldier.stance == Tuning.Stance.CROUCH:
		soldier.set_stance(Tuning.Stance.STAND)


func _check_stuck() -> void:
	if goal == Vector3.INF or _at_goal():
		_stuck_since = _now
		return
	if soldier.global_position.distance_to(_stuck_pos) > STUCK_DIST:
		_stuck_pos = soldier.global_position
		_stuck_since = _now
	elif _now - _stuck_since > STUCK_TIME and state != State.IN_COVER:
		_stuck_since = _now
		BotCover.release(soldier)
		cover = {}
		_set_state(State.PATROL)
		_go(_patrol_point())


func _patrol_point() -> Vector3:
	var spots: Array[Vector3] = tdm.map.hotspots
	var enemy_side := -1.0 if soldier.team == 0 else 1.0   # team 0 spawns at +z, team 1 at -z
	var best := spots[randi() % spots.size()]
	for i in 2:
		var p := spots[randi() % spots.size()]
		if p.z * enemy_side > best.z * enemy_side:
			best = p
	return best + _rand_flat() * randf_range(0.0, 4.0)


func _reset_after_death() -> void:
	state = State.PATROL
	target = null
	goal = Vector3.INF
	cover = {}
	BotCover.release(soldier)


# --- movement ---------------------------------------------------------------------------------------

func _go(p: Vector3) -> void:
	goal = p
	if agent and agent.is_inside_tree():
		agent.target_position = p


func _at_goal() -> bool:
	if goal == Vector3.INF:
		return true
	var near := AT_COVER if state in [State.TAKE_COVER, State.IN_COVER, State.RETREAT] else AT_GOAL
	return Vector2(goal.x - soldier.global_position.x, goal.z - soldier.global_position.z).length() < near


func _steer() -> void:
	if goal == Vector3.INF or agent == null or not agent.is_inside_tree() or _at_goal():
		soldier.move_input = Vector2.ZERO
		return
	if state == State.IN_COVER and not peeking and cover.get("low", false):
		soldier.move_input = Vector2.ZERO
		return
	var next := agent.get_next_path_position()
	var dir := Vector3(next.x - soldier.global_position.x, 0, next.z - soldier.global_position.z)
	if dir.length_squared() < 0.0001:
		soldier.move_input = Vector2.ZERO
		return
	dir = dir.normalized()
	var fwd := soldier.forward()
	var right := Vector3(cos(soldier.yaw), 0, -sin(soldier.yaw))
	soldier.move_input = Vector2(dir.dot(right), dir.dot(fwd))


# --- aim and trigger --------------------------------------------------------------------------------

func _aim_and_fire(delta: float) -> void:
	var sees := _sees_target()
	var aim_point := Vector3.INF
	if sees:
		aim_point = target.eye_position() if _aim_head else target.chest_position()
	elif state == State.SUPPRESS:
		aim_point = last_known + Vector3(0, 1.0, 0)
	_choose_weapon(sees)
	var eye := soldier.eye_position()
	var want_yaw := soldier.yaw
	var want_pitch := 0.0
	if aim_point != Vector3.INF:
		_update_error(aim_point.distance_to(eye))
		var to := aim_point - eye
		want_yaw = atan2(-to.x, -to.z) + _err.x
		want_pitch = atan2(to.y, Vector2(to.x, to.z).length()) + _err.y
	elif _now - last_seen < HUNT_AFTER and state != State.FLANK:
		want_yaw = _yaw_to(last_known)
	elif soldier.velocity.length() > 0.5:
		want_yaw = atan2(-soldier.velocity.x, -soldier.velocity.z)
	var turn := deg_to_rad(Tuning.BOT_TURN_DEG_S) * delta
	soldier.yaw = soldier.yaw + clampf(wrapf(want_yaw - soldier.yaw, -PI, PI), -turn, turn)
	soldier.pitch = move_toward(soldier.pitch, want_pitch, turn)
	soldier.aim_origin = eye
	soldier.aim_dir = Vector3(-sin(soldier.yaw) * cos(soldier.pitch), sin(soldier.pitch), -cos(soldier.yaw) * cos(soldier.pitch))
	var aligned := absf(wrapf(want_yaw - soldier.yaw, -PI, PI)) < deg_to_rad(Tuning.BOT_FIRE_CONE_DEG)
	soldier.want_ads = sees and aim_point.distance_to(eye) > Tuning.BOT_PISTOL_RANGE
	soldier.want_fire = aligned and _trigger(sees)


func _trigger(sees: bool) -> bool:
	var ducking := state == State.IN_COVER and not peeking
	var ready := (sees and _now - seen_since >= float(spec["react"])) or state == State.SUPPRESS
	if ducking or not ready or _now < _pause_until:
		return false
	if _burst_left <= 0:
		_burst_left = int(spec["burst"])
		_aim_head = randf() < float(spec["head_bias"])
	if soldier.weapons.can_fire() and not soldier.weapons.spec()["auto"]:
		_pulse = not _pulse   # release between semi-auto shots so each pull fires
		return _pulse
	return true


## Counts real shots, so a burst ends after `burst` rounds however the trigger and fire rate line up.
func _on_own_shot(_shooter: Soldier) -> void:
	_burst_left -= 1
	if _burst_left <= 0:
		_pause_until = _now + float(spec["pause"]) * randf_range(0.8, 1.2)


func _update_error(dist: float) -> void:
	if _now < _next_jitter:
		return
	_next_jitter = _now + JITTER_EVERY
	var settle_t := clampf((_now - seen_since) / maxf(float(spec["settle"]), 0.01), 0.0, 1.0)
	var scale := lerpf(1.0, SETTLED_ERR, settle_t) * clampf(dist / REF_RANGE, 0.8, 1.3)
	var err := deg_to_rad(float(spec["aim_err"])) * scale
	_err = Vector2(randf_range(-err, err), randf_range(-err, err) * 0.6)


func _choose_weapon(sees: bool) -> void:
	var w: WeaponSet = soldier.weapons
	var dist := soldier.global_position.distance_to(target.global_position) if sees else INF
	if sees and dist < Tuning.BOT_KNIFE_RANGE:
		w.select(2)
	elif w.index == 2 and (not sees or dist > Tuning.BOT_KNIFE_RANGE * 1.5):
		w.select(0)
	elif w.index == 0 and w.mag[w.current()] == 0 and w.reserve[w.current()] == 0:
		w.select(1)
	elif sees and w.index == 0 and w.mag[w.current()] == 0 and dist < Tuning.BOT_PISTOL_RANGE:
		w.select(1)
	elif not sees and w.index == 1 and w.mag[w.slots[0]] + w.reserve[w.slots[0]] > 0:
		w.select(0)
	elif not sees and w.current() != Tuning.Weapon.KNIFE:
		var cap: int = w.spec()["mag"]
		if w.mag[w.current()] < cap / 2:
			soldier.request_reload()


func _yaw_to(p: Vector3) -> float:
	var to := p - soldier.global_position
	return atan2(-to.x, -to.z)


func _rand_flat() -> Vector3:
	var a := randf() * TAU
	return Vector3(cos(a), 0, sin(a))
