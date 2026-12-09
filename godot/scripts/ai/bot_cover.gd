class_name BotCover
extends RefCounted
## Cover points from data/cover_points.json, shared by all bots. Ported from CedarAITactics::TryTakeCover.
## A point's normal (nx, nz) points away from the protected side: it covers against threats in -normal.

const PATH := "res://data/cover_points.json"
const SEARCH_RADIUS := 18.0
const MIN_THREAT_DOT := 0.35
const MIN_THREAT_DIST := 6.0
const RESERVE_TIME := 12.0

static var _points: Array = []
static var _reserved := {}   # point index -> { "by": Node, "until": float }


static func points() -> Array:
	if _points.is_empty():
		var f := FileAccess.open(PATH, FileAccess.READ)
		if f == null:
			push_warning("BotCover: %s missing; bots fight without cover" % PATH)
			return _points
		var parsed = JSON.parse_string(f.get_as_text())
		if parsed is Dictionary:
			for p in parsed.get("points", []):
				_points.append({
					"pos": Vector3(p["x"], p["y"], p["z"]),
					"normal": Vector3(p["nx"], 0.0, p["nz"]).normalized(),
					"low": p["height_class"] == "crouch",
				})
	return _points


## Best free cover near `me` that shields against `threat`. `away` prefers points further from the threat
## (retreat). Returns {} when nothing fits. The point is reserved for `who` until released or expired.
static func find(who: Node, me: Vector3, threat: Vector3, now: float, away: bool) -> Dictionary:
	var best := {}
	var best_score := -INF
	var list := points()
	for i in list.size():
		var c: Dictionary = list[i]
		if _is_taken(i, who, now):
			continue
		var pos: Vector3 = c["pos"]
		var dist_me := Vector2(pos.x - me.x, pos.z - me.z).length()
		var to_threat := Vector3(threat.x - pos.x, 0.0, threat.z - pos.z)
		var dist_threat := to_threat.length()
		if dist_me > SEARCH_RADIUS or dist_threat < MIN_THREAT_DIST:
			continue
		var normal: Vector3 = c["normal"]
		if (-normal).dot(to_threat / maxf(dist_threat, 0.001)) < MIN_THREAT_DOT:
			continue
		var score := -dist_me + (dist_threat * 0.5 if away else 0.0)
		if score > best_score:
			best_score = score
			best = c.duplicate()
			best["index"] = i
	if not best.is_empty():
		release(who)
		_reserved[best["index"]] = { "by": who, "until": now + RESERVE_TIME }
	return best


static func release(who: Node) -> void:
	for i in _reserved.keys():
		if _reserved[i]["by"] == who:
			_reserved.erase(i)


static func _is_taken(i: int, who: Node, now: float) -> bool:
	if not _reserved.has(i):
		return false
	var r: Dictionary = _reserved[i]
	return r["by"] != who and is_instance_valid(r["by"]) and now < float(r["until"])
