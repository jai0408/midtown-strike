extends Node
## Saves a screenshot after a delay, then quits. Enabled from the command line:
##   godot --path godot -- --capture=/abs/path.png [--capture-delay=4]

var path := ""
var delay := 4.0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	var vp := get_viewport().get_viewport_rid()
	RenderingServer.viewport_set_measure_render_time(vp, true)
	await get_tree().create_timer(delay, true, false, true).timeout
	await _report_gpu_time(vp)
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


## GPU and CPU render time of the last frames: a fair speed measure even when macOS throttles a background window.
func _report_gpu_time(vp: RID) -> void:
	var gpu := 0.0
	var cpu := 0.0
	const SAMPLES := 30
	for i in SAMPLES:
		await get_tree().process_frame
		gpu += RenderingServer.viewport_get_measured_render_time_gpu(vp)
		cpu += RenderingServer.viewport_get_measured_render_time_cpu(vp)
	print("capture: render gpu %.2f ms, cpu %.2f ms (%s)" % [gpu / SAMPLES, cpu / SAMPLES, RenderingServer.get_current_rendering_method()])
