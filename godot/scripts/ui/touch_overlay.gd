extends CanvasLayer
## Phone controls, ported from CedarTouchOverlay + the CedarTouchLayoutSave defaults. Floating move stick
## on the left, look by dragging on the right, buttons per the Unreal layout. Multi-touch by finger index.
## Shown on touch devices, or on desktop with `-- --touch` (for screenshots).

# name: [x, y, size, alpha, action]; x/y are fractions of the screen, size a fraction of its height
const BUTTONS := {
	"FIRE":   [0.86, 0.74, 0.20, 0.80, "fire"],
	"AIM":    [0.86, 0.49, 0.13, 0.75, "ads_toggle"],
	"JUMP":   [0.76, 0.65, 0.12, 0.75, "jump"],
	"CROUCH": [0.75, 0.83, 0.12, 0.75, "crouch"],
	"PRONE":  [0.65, 0.85, 0.11, 0.75, "prone"],
	"SWAP":   [0.945, 0.30, 0.10, 0.75, "swap_weapon"],
	"RELOAD": [0.945, 0.44, 0.10, 0.75, "reload"],
	"KNIFE":  [0.945, 0.58, 0.10, 0.75, "knife"],
}
const STICK_HOME := Vector2(0.14, 0.72)
const STICK_SIZE := 0.24
const STICK_ZONE := Rect2(0.0, 0.20, 0.45, 0.80)
const DEADZONE := 0.08
const LOOK_GAIN := 1.0

var tdm: Node
var _canvas: Control
var _stick_finger := -1
var _stick_center := Vector2.ZERO
var _stick_knob := Vector2.ZERO
var _look_fingers := {}     # finger index -> true
var _button_fingers := {}   # finger index -> button name
var _fire_finger := -1


func _ready() -> void:
	var forced := OS.get_cmdline_user_args().has("--touch")
	if not (forced or DisplayServer.is_touchscreen_available() or OS.has_feature("mobile")):
		set_process(false)
		set_process_input(false)
		queue_free()
		return
	layer = 10
	_canvas = Control.new()
	_canvas.set_anchors_preset(Control.PRESET_FULL_RECT)
	_canvas.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_canvas.draw.connect(_draw_controls)
	add_child(_canvas)


func _process(_delta: float) -> void:
	_canvas.queue_redraw()


func _input(event: InputEvent) -> void:
	if tdm == null or tdm.player_controller == null or tdm.over:
		return
	if event is InputEventScreenTouch:
		_on_touch(event)
	elif event is InputEventScreenDrag:
		_on_drag(event)


func _on_touch(e: InputEventScreenTouch) -> void:
	var pc: PlayerController = tdm.player_controller
	if e.pressed:
		var hit := _button_at(e.position)
		if hit != "":
			_button_fingers[e.index] = hit
			var action: String = BUTTONS[hit][4]
			if action == "fire":
				if _fire_finger >= 0:
					return   # already held by another finger
				_fire_finger = e.index
				pc.set_fire(true)
			else:
				pc.press(action)
		elif _in_stick_zone(e.position) and _stick_finger < 0:
			_stick_finger = e.index
			_stick_center = e.position
			_stick_knob = e.position
		else:
			_look_fingers[e.index] = true
		get_viewport().set_input_as_handled()
		return
	if e.index == _stick_finger:
		_stick_finger = -1
		pc.set_move(Vector2.ZERO)
	if e.index == _fire_finger:
		_fire_finger = -1
		pc.set_fire(false)
	_button_fingers.erase(e.index)
	_look_fingers.erase(e.index)


func _on_drag(e: InputEventScreenDrag) -> void:
	var pc: PlayerController = tdm.player_controller
	if e.index == _stick_finger:
		var radius := _px(STICK_SIZE) * 0.5
		var off := (e.position - _stick_center).limit_length(radius)
		_stick_knob = _stick_center + off
		var v := off / radius
		pc.set_move(Vector2(v.x, -v.y) if v.length() > DEADZONE else Vector2.ZERO)
	elif _look_fingers.has(e.index) or e.index == _fire_finger:
		pc.add_look(e.relative * LOOK_GAIN)
	get_viewport().set_input_as_handled()


func _button_at(p: Vector2) -> String:
	var size := _canvas.size
	for name: String in BUTTONS:
		var b: Array = BUTTONS[name]
		var c := Vector2(b[0] * size.x, b[1] * size.y)
		if p.distance_to(c) <= _px(b[2]) * 0.5:
			return name
	return ""


func _in_stick_zone(p: Vector2) -> bool:
	var size := _canvas.size
	var r := Rect2(STICK_ZONE.position * size, STICK_ZONE.size * size)
	return r.has_point(p)


func _px(frac_of_height: float) -> float:
	return frac_of_height * _canvas.size.y


func _draw_controls() -> void:
	var size := _canvas.size
	var font := ThemeDB.fallback_font
	var home := STICK_HOME * size
	var center := _stick_center if _stick_finger >= 0 else home
	var knob := _stick_knob if _stick_finger >= 0 else home
	var r := _px(STICK_SIZE) * 0.5
	_canvas.draw_circle(center, r, Color(1, 1, 1, 0.10))
	_canvas.draw_arc(center, r, 0, TAU, 48, Color(1, 1, 1, 0.45), 2.0, true)
	_canvas.draw_circle(knob, r * 0.38, Color(1, 1, 1, 0.45))
	var held_names := _button_fingers.values()
	for name: String in BUTTONS:
		var b: Array = BUTTONS[name]
		var c := Vector2(b[0] * size.x, b[1] * size.y)
		var br := _px(b[2]) * 0.5
		var held := held_names.has(name)
		var alpha: float = b[3]
		_canvas.draw_circle(c, br, Color(0.08, 0.1, 0.12, alpha * (0.75 if held else 0.45)))
		_canvas.draw_arc(c, br, 0, TAU, 40, Color(1, 1, 1, alpha * 0.8), 2.0, true)
		var fs := int(clampf(br * 0.42, 11.0, 22.0))
		var w := font.get_string_size(name, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
		_canvas.draw_string(font, c + Vector2(-w * 0.5, fs * 0.35), name, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(1, 1, 1, alpha))
