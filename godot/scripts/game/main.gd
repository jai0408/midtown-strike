extends Node3D
## Root: builds Cedar Lodge, then starts the match once the navmesh is ready.
## Command-line (after `--`): --capture=<png> [--capture-delay=<s>] [--menu-cam]

const CaptureScript := preload("res://scripts/debug/capture.gd")
const MENU_CAM_POS := Vector3(0.0, 3.2, 30.0)

var map: LodgeMap
var args := {}


func _ready() -> void:
	args = _parse_args(OS.get_cmdline_user_args())
	map = LodgeMap.new()
	map.name = "Map"
	add_child(map)
	if args.has("menu-cam"):
		_add_menu_camera()
	else:
		map.nav_ready.connect(_on_nav_ready, CONNECT_ONE_SHOT)
	if args.has("capture"):
		var cap := CaptureScript.new()
		cap.path = String(args["capture"])
		cap.delay = float(args.get("capture-delay", "4"))
		add_child(cap)


func _on_nav_ready() -> void:
	print("nav: baked, polygons=", map.nav_region.navigation_mesh.get_polygon_count())
	if has_node("Match"):
		return
	if not ResourceLoader.exists("res://scripts/game/tdm.gd"):
		_add_menu_camera()
		return
	var tdm_script: GDScript = load("res://scripts/game/tdm.gd")
	var tdm: Node = tdm_script.new()
	tdm.name = "Match"
	tdm.map = map
	add_child(tdm)
	if args.has("cam"):
		_add_debug_camera(String(args["cam"]), tdm)
	if args.has("soak"):
		_soak(float(args["soak"]), tdm)
	if args.has("autotest"):
		var test: Node = load("res://scripts/debug/autotest.gd").new()
		test.set("tdm", tdm)
		add_child(test)


## --soak=<s>: let the bots fight for s seconds, print scores and how far each bot moved, then quit.
func _soak(seconds: float, tdm: Node) -> void:
	var start := {}
	for s: Soldier in tdm.soldiers:
		start[s] = s.global_position
	await get_tree().create_timer(seconds).timeout
	var moved := 0
	for s: Soldier in tdm.soldiers:
		if not s.is_player and s.global_position.distance_to(start[s]) > 5.0:
			moved += 1
	print("SOAK %.0fs scores=%s kills=%d bots_moved=%d/%d" % [seconds, tdm.scores, tdm.scores[0] + tdm.scores[1], moved, tdm.soldiers.size() - 1])
	get_tree().quit()


## --cam=ox,oy,oz : a fixed camera offset from the player, looking at the player's chest (screenshots).
func _add_debug_camera(spec: String, tdm: Node) -> void:
	var v := spec.split_floats(",")
	if v.size() < 3 or tdm.get("player") == null:
		return
	var player: Soldier = tdm.player
	var cam := Camera3D.new()
	cam.fov = 50.0
	add_child(cam)
	cam.current = true
	var hold_pitch := deg_to_rad(float(args.get("pitch", "nan")))
	var follow := func():
		if not is_nan(hold_pitch):
			player.pitch = hold_pitch   # --pitch=<deg>: hold the aim pitch (checks the aim bend)
		var target := player.global_position + Vector3(0, 1.3, 0)
		var offset := Basis(Vector3.UP, player.yaw) * Vector3(v[0], v[1], v[2])
		cam.look_at_from_position(target + offset, target, Vector3.UP)
	get_tree().process_frame.connect(follow)
	cam.tree_exiting.connect(func(): get_tree().process_frame.disconnect(follow))


func _add_menu_camera() -> void:
	var cam := Camera3D.new()
	cam.fov = 70.0
	add_child(cam)
	cam.look_at_from_position(MENU_CAM_POS, Vector3(0.0, 2.0, 0.0), Vector3.UP)
	cam.current = true


func _parse_args(raw: PackedStringArray) -> Dictionary:
	var out := {}
	for a in raw:
		if not a.begins_with("--"):
			continue
		var kv := a.substr(2).split("=", true, 1)
		out[kv[0]] = kv[1] if kv.size() > 1 else "1"
	return out
