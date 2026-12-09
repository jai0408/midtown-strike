extends Node
## Headless-friendly gameplay check: puts one enemy 10 m in front of the player, aims at its chest and
## fires the rifle for 2 s. Prints AUTOTEST PASS/FAIL lines and quits. Run: godot --path godot -- --autotest

const RANGE := 10.0
const FIRE_TIME := 2.0
const SETTLE_TIME := 1.0
const ADS_SETTLE_FRAMES := 40

var tdm: Node


func _ready() -> void:
	await get_tree().create_timer(SETTLE_TIME).timeout
	var player: Soldier = tdm.player
	var enemy: Soldier = tdm.enemies_of(player.team)[0]
	_freeze_bots()
	if not await _place_with_clear_line(player, enemy):
		print("AUTOTEST FAIL setup: no spot with a clear line of fire")
		get_tree().quit()
		return
	var hits := [0]
	var deaths := [0]
	enemy.damaged.connect(func(_v, _a, _b): hits[0] += 1)
	enemy.died.connect(func(_v, _k, _h, _w): deaths[0] += 1)
	# aim down sights first so the test measures hit registration, not hip-fire spread
	player.want_ads = true
	for i in ADS_SETTLE_FRAMES:
		_aim(player, enemy)
		await get_tree().physics_frame
	var start_mag: int = player.weapons.mag[player.weapons.current()]
	var t := 0.0
	while t < FIRE_TIME:
		_aim(player, enemy)
		player.want_fire = true
		await get_tree().physics_frame
		t += get_physics_process_delta_time()
	player.want_fire = false
	var used: int = start_mag - player.weapons.mag[player.weapons.current()]
	_report(used, hits[0], deaths[0], enemy)
	get_tree().quit()


## Tries map hotspots x 8 directions until nothing blocks the shot from the player's eyes to the enemy's chest.
func _place_with_clear_line(player: Soldier, enemy: Soldier) -> bool:
	var map: LodgeMap = tdm.map
	for spot: Vector3 in map.hotspots:
		for k in 8:
			var a := TAU * k / 8.0
			var p := Vector3(spot.x, map.ground_at(spot.x, spot.z) + 0.1, spot.z)
			var e := p + Vector3(-sin(a), 0, -cos(a)) * RANGE
			e.y = map.ground_at(e.x, e.z) + 0.1
			player.spawn(p, a)
			enemy.spawn(e, a + PI)
			await get_tree().create_timer(0.25).timeout
			var q := PhysicsRayQueryParameters3D.create(player.eye_position(), enemy.chest_position(), Tuning.LAYER_BULLET)
			if player.get_world_3d().direct_space_state.intersect_ray(q).is_empty():
				return true
	return false


func _aim(player: Soldier, enemy: Soldier) -> void:
	var target := enemy.chest_position()
	var origin := player.eye_position()
	var dir := (target - origin).normalized()
	player.aim_origin = origin
	player.aim_dir = dir
	player.yaw = atan2(-dir.x, -dir.z)
	player.pitch = asin(clampf(dir.y, -1.0, 1.0))
	if tdm.player_controller:
		tdm.player_controller.set_process(false)


func _freeze_bots() -> void:
	for s in tdm.soldiers:
		var brain: Node = s.get_node_or_null("Brain")
		if brain:
			brain.process_mode = Node.PROCESS_MODE_DISABLED
		if not s.is_player:
			s.want_fire = false
			s.move_input = Vector2.ZERO


func _report(used: int, hits: int, deaths: int, enemy: Soldier) -> void:
	print("AUTOTEST rounds_fired=%d hits=%d kills=%d enemy_health=%.1f" % [used, hits, deaths, enemy.health])
	print("AUTOTEST %s fire: rounds were spent" % ("PASS" if used > 0 else "FAIL"))
	print("AUTOTEST %s hit: bullets registered on the enemy hitboxes" % ("PASS" if hits > 0 else "FAIL"))
	print("AUTOTEST %s kill: enemy died within %.0f s" % ["PASS" if deaths > 0 else "FAIL", FIRE_TIME])
