class_name SoldierAimRig
extends SkeletonModifier3D
## Runs after the AnimationPlayer: bends spine + chest toward the aim pitch, then places the weapon mount
## in chest space (offsets from src/chars/soldier2_pose.js POSES). A TwoBoneIK3D after this modifier pulls
## both hands onto the grip markers that ride on the mount.

# [x, y, z, rx, ry, rz] in chest space; YXZ euler, same as the web build
const POSES := {
	"rifle":  { "hip": [0.085, 0.085, -0.15, 0.03, 0.2, 0.0], "ads": [0.05, 0.185, -0.19, 0.0, 0.05, 0.0], "reload": [0.06, 0.06, -0.17, 0.35, 0.25, -0.35], "scale": 1.12 },
	"sniper": { "hip": [0.09, 0.07, -0.1, 0.03, 0.2, 0.0],    "ads": [0.055, 0.17, -0.13, 0.0, 0.05, 0.0], "reload": [0.07, 0.05, -0.12, 0.3, 0.25, -0.3],   "scale": 1.1 },
	"pistol": { "hip": [0.07, 0.1, -0.42, 0.0, 0.08, 0.0],    "ads": [0.02, 0.3, -0.47, 0.0, 0.02, 0.0],   "reload": [0.08, 0.12, -0.3, 0.5, 0.3, -0.5],    "scale": 1.25 },
}
const SPINE_SHARE := 0.3
const CHEST_SHARE := 0.4
const PRONE_SHARE := 0.25
const BLEND_RATE := 18.0

var pose_name := "rifle"
var aim_pitch := 0.0          # radians, + looks up
var ads := 0.0                # 0..1
var reload := 0.0             # 0..1
var prone := 0.0              # 0..1
var kick := 0.0               # recoil impulse, decays in soldier.gd
var mount: Node3D             # weapon root; positioned here every frame

var _spine := -1
var _chest := -1
var _cur := PackedFloat32Array([0, 0, 0, 0, 0, 0])


func _ready() -> void:
	var skel := get_skeleton()
	if skel:
		_spine = skel.find_bone("spine")
		_chest = skel.find_bone("chest")


func _process_modification_with_delta(delta: float) -> void:
	var skel := get_skeleton()
	if skel == null or _chest < 0:
		return
	var bend := aim_pitch * lerpf(1.0, PRONE_SHARE, prone)
	_bend_bone(skel, _spine, bend * SPINE_SHARE)
	_bend_bone(skel, _chest, bend * CHEST_SHARE)
	if mount == null or not POSES.has(pose_name):
		return
	_blend_target(delta)
	var chest_global := skel.global_transform * skel.get_bone_global_pose(_chest)
	var rot := Basis.from_euler(Vector3(_cur[3] + kick * 0.09, _cur[4], _cur[5]), EULER_ORDER_YXZ)
	var scale_k: float = POSES[pose_name]["scale"]
	var local := Transform3D(rot.scaled(Vector3.ONE * scale_k), Vector3(_cur[0], _cur[1], _cur[2] + kick * 0.045))
	mount.global_transform = chest_global * local


## Rotates a bone about the character's right axis (the bone's local X after the rest pose).
func _bend_bone(skel: Skeleton3D, bone: int, angle: float) -> void:
	if bone < 0 or is_zero_approx(angle):
		return
	var q := skel.get_bone_pose_rotation(bone)
	skel.set_bone_pose_rotation(bone, q * Quaternion(Vector3.RIGHT, angle))


func _blend_target(delta: float) -> void:
	var p: Dictionary = POSES[pose_name]
	var k := 1.0 - exp(-BLEND_RATE * delta)
	for i in 6:
		var t: float = lerpf(lerpf(p["hip"][i], p["ads"][i], ads), p["reload"][i], reload)
		_cur[i] = lerpf(_cur[i], t, k)
