extends CanvasLayer
## Combat HUD, ported from CedarHUD: crosshair, health, ammo, score + timer, kill feed, damage flash,
## ally name tags, death banner and the end-of-match panel. Built in code; tdm.gd sets `tdm`.

const ALLY := Color(0.36, 0.68, 1.0)
const ENEMY := Color(1.0, 0.36, 0.32)
const TEXT := Color(0.96, 0.96, 0.94)
const PANEL := Color(0.05, 0.07, 0.08, 0.55)
const TAG_RANGE := 45.0
const FLASH_FADE := 2.5
const CROSS_GAP_PX := 6.0
const CROSS_LEN_PX := 9.0

var tdm: Node
var _root: Control
var _score: Label
var _timer: Label
var _health_bar: ProgressBar
var _health_label: Label
var _ammo: Label
var _weapon: Label
var _feed: VBoxContainer
var _banner: Label
var _flash: ColorRect
var _tags: Control
var _end_panel: PanelContainer
var _cross: Control
var _feed_signature := ""


func _ready() -> void:
	layer = 5
	_root = Control.new()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)
	_build_flash()
	_build_top()
	_build_bottom()
	_build_feed()
	_build_crosshair()
	_build_banner()
	_tags = _full_rect_control()
	_tags.draw.connect(_draw_tags)
	tdm.match_over.connect(_on_match_over)
	tdm.player.damaged.connect(_on_player_damaged)


func _process(delta: float) -> void:
	var p: Soldier = tdm.player
	_score.text = "%d   %s   %d" % [tdm.scores[0], "TDM", tdm.scores[1]]
	var t := int(ceil(tdm.time_left))
	_timer.text = "%d:%02d" % [t / 60, t % 60]
	_health_bar.value = p.health
	_health_label.text = "%d" % ceil(p.health)
	_update_ammo(p)
	_update_feed()
	_banner.visible = not p.alive and not tdm.over
	_flash.color.a = maxf(_flash.color.a - FLASH_FADE * delta, 0.0)
	_cross.queue_redraw()
	_tags.queue_redraw()


func _update_ammo(p: Soldier) -> void:
	var w: WeaponSet = p.weapons
	var id := w.current()
	_weapon.text = String(w.spec()["name"]).to_upper()
	if id == Tuning.Weapon.KNIFE:
		_ammo.text = "—"
	elif w.is_reloading():
		_ammo.text = "RELOADING %d%%" % int(w.reload_progress() * 100.0)
	else:
		_ammo.text = "%d / %d" % [w.mag[id], w.reserve[id]]


func _update_feed() -> void:
	var entries: Array = tdm.feed
	var signature := "%d:%s" % [entries.size(), str(entries[0]["time"]) if not entries.is_empty() else ""]
	if signature == _feed_signature:
		return
	_feed_signature = signature
	for c in _feed.get_children():
		c.queue_free()
	for e: Dictionary in entries.slice(maxi(entries.size() - 5, 0)):
		var row := RichTextLabel.new()
		row.bbcode_enabled = true
		row.fit_content = true
		row.scroll_active = false
		row.autowrap_mode = TextServer.AUTOWRAP_OFF
		row.custom_minimum_size = Vector2(340, 0)
		row.add_theme_font_size_override("normal_font_size", 17)
		var killer := _team_text(e["killer"], int(e["killer_team"]))
		var victim := _team_text(e["victim"], int(e["victim_team"]))
		var how := "[%s%s]" % [e["weapon"], " HS" if e["headshot"] else ""]
		row.text = "[right]%s  %s  %s[/right]" % [killer, how, victim]
		_feed.add_child(row)


func _team_text(name: String, team: int) -> String:
	if name.is_empty():
		return ""
	return "[color=#%s]%s[/color]" % [(ALLY if team == 0 else ENEMY).to_html(false), name]


func _on_player_damaged(_v: Soldier, amount: float, _a: Soldier) -> void:
	_flash.color.a = clampf(_flash.color.a + amount / 60.0, 0.0, 0.55)


func _on_match_over(winner: int) -> void:
	_end_panel.visible = true
	var title: Label = _end_panel.get_node("Box/Title")
	title.text = "VICTORY" if winner == 0 else ("DEFEAT" if winner == 1 else "DRAW")
	var detail: Label = _end_panel.get_node("Box/Detail")
	detail.text = "ALPHA %d  —  BRAVO %d" % [tdm.scores[0], tdm.scores[1]]
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


# --- building ---------------------------------------------------------------------------------------

func _label(size: int, color: Color = TEXT) -> Label:
	var l := Label.new()
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	l.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.85))
	l.add_theme_constant_override("outline_size", 6)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return l


func _full_rect_control() -> Control:
	var c := Control.new()
	c.set_anchors_preset(Control.PRESET_FULL_RECT)
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(c)
	return c


func _build_flash() -> void:
	_flash = ColorRect.new()
	_flash.color = Color(0.7, 0.0, 0.0, 0.0)
	_flash.set_anchors_preset(Control.PRESET_FULL_RECT)
	_flash.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(_flash)


func _build_top() -> void:
	var box := VBoxContainer.new()
	box.set_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP)
	box.position.y = 10
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(box)
	_score = _label(30)
	_score.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_timer = _label(20)
	_timer.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(_score)
	box.add_child(_timer)
	box.resized.connect(func(): box.position.x = (_root.size.x - box.size.x) * 0.5)


func _build_bottom() -> void:
	var left := VBoxContainer.new()
	left.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_LEFT)
	left.position = Vector2(24, -96)
	left.grow_vertical = Control.GROW_DIRECTION_BEGIN
	_root.add_child(left)
	_health_label = _label(26)
	_health_bar = ProgressBar.new()
	_health_bar.max_value = Tuning.MAX_HEALTH
	_health_bar.show_percentage = false
	_health_bar.custom_minimum_size = Vector2(260, 12)
	var fill := StyleBoxFlat.new()
	fill.bg_color = Color(0.9, 0.92, 0.88)
	var bg := StyleBoxFlat.new()
	bg.bg_color = PANEL
	_health_bar.add_theme_stylebox_override("fill", fill)
	_health_bar.add_theme_stylebox_override("background", bg)
	left.add_child(_health_label)
	left.add_child(_health_bar)

	# ammo sits beside the health bar: the right side belongs to the touch buttons on phones
	var ammo_box := VBoxContainer.new()
	ammo_box.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_LEFT)
	ammo_box.position = Vector2(310, -110)
	ammo_box.grow_vertical = Control.GROW_DIRECTION_BEGIN
	_root.add_child(ammo_box)
	_ammo = _label(34)
	_weapon = _label(18)
	ammo_box.add_child(_ammo)
	ammo_box.add_child(_weapon)


func _build_feed() -> void:
	_feed = VBoxContainer.new()
	_feed.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
	_feed.position = Vector2(-360, 12)
	_feed.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(_feed)


func _build_crosshair() -> void:
	_cross = _full_rect_control()
	_cross.draw.connect(func():
		var p: Soldier = tdm.player
		if not p.alive or p.weapons.current() == Tuning.Weapon.KNIFE:
			return
		var c := _cross.size * 0.5
		var spread: float = lerpf(p.weapons.spec()["hip"], p.weapons.spec()["ads"], p.ads_k)
		var gap := CROSS_GAP_PX + spread * 4.0
		for d: Vector2 in [Vector2.UP, Vector2.DOWN, Vector2.LEFT, Vector2.RIGHT]:
			_cross.draw_line(c + d * gap, c + d * (gap + CROSS_LEN_PX), Color(0, 0, 0, 0.6), 4.0)
			_cross.draw_line(c + d * gap, c + d * (gap + CROSS_LEN_PX), TEXT, 2.0)
		_cross.draw_circle(c, 1.5, TEXT))


func _build_banner() -> void:
	_banner = _label(34)
	_banner.text = "YOU DIED — respawning"
	_banner.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
	_banner.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_banner.grow_horizontal = Control.GROW_DIRECTION_BOTH
	_banner.visible = false
	_root.add_child(_banner)
	_build_end_panel()


func _build_end_panel() -> void:
	_end_panel = PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.04, 0.05, 0.06, 0.88)
	style.set_content_margin_all(28)
	_end_panel.add_theme_stylebox_override("panel", style)
	_end_panel.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
	_end_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	_end_panel.grow_vertical = Control.GROW_DIRECTION_BOTH
	_end_panel.visible = false
	_root.add_child(_end_panel)
	var box := VBoxContainer.new()
	box.name = "Box"
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	_end_panel.add_child(box)
	var title := _label(48)
	title.name = "Title"
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	var detail := _label(24)
	detail.name = "Detail"
	detail.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	var again := Button.new()
	again.text = "PLAY AGAIN"
	again.add_theme_font_size_override("font_size", 26)
	again.pressed.connect(func(): get_tree().reload_current_scene())
	box.add_child(title)
	box.add_child(detail)
	box.add_child(again)


func _draw_tags() -> void:
	var pc: PlayerController = tdm.player_controller
	if pc == null or pc.camera == null:
		return
	var cam := pc.camera
	var font := ThemeDB.fallback_font
	for s: Soldier in tdm.soldiers:
		if s.is_player or not s.alive or s.team != tdm.player.team:
			continue
		var head := s.global_position + Vector3(0, 2.1, 0)
		if cam.is_position_behind(head) or head.distance_to(cam.global_position) > TAG_RANGE:
			continue
		var at := cam.unproject_position(head)
		var w := font.get_string_size(s.display_name, HORIZONTAL_ALIGNMENT_LEFT, -1, 15).x
		_tags.draw_string_outline(font, at - Vector2(w * 0.5, 0), s.display_name, HORIZONTAL_ALIGNMENT_LEFT, -1, 15, 4, Color(0, 0, 0, 0.8))
		_tags.draw_string(font, at - Vector2(w * 0.5, 0), s.display_name, HORIZONTAL_ALIGNMENT_LEFT, -1, 15, ALLY)
