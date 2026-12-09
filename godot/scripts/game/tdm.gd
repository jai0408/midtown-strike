extends Node3D
## Team deathmatch on Cedar Lodge, ported from CedarTDMGameMode: 5v5 (player + 4 bots vs 5 bots),
## first to 50 kills or most kills after 10 minutes. Bots get a BotBrain if that script exists;
## the HUD and touch overlay are added if their scripts exist.

signal soldier_fired(shooter: Soldier)   # every shot in the match; bots listen to hear gunfire
signal score_changed(scores: Array)
signal feed_added(entry: Dictionary)
signal match_over(winner: int)

const BOT_BRAIN_PATH := "res://scripts/ai/bot_brain.gd"
const HUD_PATH := "res://scripts/ui/hud.gd"
const TOUCH_PATH := "res://scripts/ui/touch_overlay.gd"
const TEAM_NAMES := ["ALPHA", "BRAVO"]
const BOT_NAMES := ["Hawk", "Viper", "Rook", "Ghost", "Atlas", "Nova", "Bishop", "Fox", "Saber", "Echo"]

var map: LodgeMap
var soldiers: Array[Soldier] = []
var player: Soldier
var player_controller: PlayerController
var scores := [0, 0]
var time_left := Tuning.MATCH_LENGTH
var over := false
var feed: Array[Dictionary] = []
var contacts := [{}, {}]          # team -> { Soldier: {pos, time} } shared enemy sightings
var _spawn_used := {}             # "team:index" -> time last used
var _clock := 0.0


func _ready() -> void:
	_spawn_team(0)
	_spawn_team(1)
	_add_optional_ui()
	print("tdm: match started, %d soldiers, difficulty %d" % [soldiers.size(), Tuning.difficulty])


func now() -> float:
	return _clock


func enemies_of(team: int) -> Array[Soldier]:
	var out: Array[Soldier] = []
	for s in soldiers:
		if s.team != team and s.alive:
			out.append(s)
	return out


func report_contact(team: int, enemy: Soldier) -> void:
	contacts[team][enemy] = { "pos": enemy.global_position, "time": _clock }


func latest_contact(team: int) -> Dictionary:
	var best := {}
	for enemy in contacts[team]:
		var c: Dictionary = contacts[team][enemy]
		if _clock - c["time"] > Tuning.CONTACT_MEMORY or not is_instance_valid(enemy) or not enemy.alive:
			continue
		if best.is_empty() or c["time"] > best["time"]:
			best = c
	return best


func _process(delta: float) -> void:
	_clock += delta
	if over:
		return
	time_left = maxf(time_left - delta, 0.0)
	if time_left <= 0.0:
		_end_match()
	_expire_feed()


func _spawn_team(team: int) -> void:
	for i in Tuning.TEAM_SIZE:
		var s := Soldier.new()
		s.team = team
		s.is_player = team == 0 and i == 0
		s.display_name = "You" if s.is_player else BOT_NAMES[(team * Tuning.TEAM_SIZE + i) % BOT_NAMES.size()]
		if not s.is_player and Tuning.BOT_ROLES[i] == "Overwatch":
			s.weapons = WeaponSet.new(Tuning.Weapon.SNIPER)
		s.name = "%s_%s" % [TEAM_NAMES[team], s.display_name]
		add_child(s)
		s.died.connect(_on_died)
		s.fired.connect(soldier_fired.emit)
		soldiers.append(s)
		if s.is_player:
			player = s
			_attach_player(s)
		else:
			_attach_bot(s, Tuning.BOT_ROLES[i])
		_respawn(s)


func _attach_player(s: Soldier) -> void:
	player_controller = PlayerController.new()
	player_controller.name = "PlayerController"
	player_controller.soldier = s
	player_controller.tdm = self
	add_child(player_controller)


func _attach_bot(s: Soldier, role: String) -> void:
	if not ResourceLoader.exists(BOT_BRAIN_PATH):
		return
	var brain: Node = load(BOT_BRAIN_PATH).new()
	brain.name = "Brain"
	brain.set("soldier", s)
	brain.set("tdm", self)
	brain.set("role", role)
	s.add_child(brain)


func _add_optional_ui() -> void:
	for path in [HUD_PATH, TOUCH_PATH]:
		if not ResourceLoader.exists(path):
			continue
		var ui: Node = load(path).new()
		ui.set("tdm", self)
		add_child(ui)


func _respawn(s: Soldier) -> void:
	var spot := _pick_spawn(s.team)
	s.spawn(spot["pos"], spot["yaw"])


## Safest spawn: furthest from the nearest live enemy, minus a penalty for spots used recently.
func _pick_spawn(team: int) -> Dictionary:
	var list: Array = map.spawns[team]
	var enemies := enemies_of(team)
	var best_i := 0
	var best_score := -INF
	for i in list.size():
		var p: Vector3 = list[i]["pos"]
		var nearest := 999.0
		for e in enemies:
			nearest = minf(nearest, p.distance_to(e.global_position))
		var used: float = _spawn_used.get("%d:%d" % [team, i], -100.0)
		var score := nearest + randf() * Tuning.SPAWN_JITTER
		if _clock - used < Tuning.SPAWN_REUSE_S:
			score -= Tuning.SPAWN_REUSE_PENALTY
		if score > best_score:
			best_score = score
			best_i = i
	_spawn_used["%d:%d" % [team, best_i]] = _clock
	var spot: Dictionary = list[best_i]
	var pos: Vector3 = spot["pos"]
	pos.y = map.ground_at(pos.x, pos.z) + 0.1
	return { "pos": pos, "yaw": spot["yaw"] }


func _on_died(victim: Soldier, killer: Soldier, headshot: bool, weapon_id: int) -> void:
	if killer and killer.team != victim.team and not over:
		scores[killer.team] += 1
		score_changed.emit(scores)
		if scores[killer.team] >= Tuning.KILLS_TO_WIN:
			_end_match()
	var entry := {
		"killer": killer.display_name if killer else "",
		"killer_team": killer.team if killer else -1,
		"victim": victim.display_name,
		"victim_team": victim.team,
		"weapon": Tuning.weapon(weapon_id)["name"],
		"headshot": headshot,
		"time": _clock,
	}
	feed.append(entry)
	feed_added.emit(entry)
	get_tree().create_timer(Tuning.RESPAWN_DELAY).timeout.connect(func():
		if is_instance_valid(victim) and not over:
			_respawn(victim))


func _expire_feed() -> void:
	while not feed.is_empty() and _clock - feed[0]["time"] > Tuning.FEED_LIFE:
		feed.pop_front()


func _end_match() -> void:
	if over:
		return
	over = true
	for s in soldiers:
		s.want_fire = false
	var winner := -1
	if scores[0] != scores[1]:
		winner = 0 if scores[0] > scores[1] else 1
	print("tdm: match over, scores ", scores, " winner ", winner)
	match_over.emit(winner)
