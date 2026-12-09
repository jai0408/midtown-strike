extends Node
## Saves a screenshot after a delay, then quits. Enabled from the command line:
##   godot --path godot -- --capture=/abs/path.png [--capture-delay=4]

var path := ""
var delay := 4.0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	await get_tree().create_timer(delay, true, false, true).timeout
	# two process frames guarantee a fully drawn frame; frame_post_draw can be missed when other
	# callbacks are connected to process_frame
	await get_tree().process_frame
	await get_tree().process_frame
	var img := get_viewport().get_texture().get_image()
	var err := img.save_png(path)
	if err != OK:
		push_error("capture: could not save %s (error %d)" % [path, err])
	else:
		print("capture: saved ", path)
	get_tree().quit()
