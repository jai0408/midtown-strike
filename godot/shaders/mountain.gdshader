// Distant mountain ring, ported from M_LodgeMountain (unreal/Scripts/ue_env_materials.py, removed 2026-12-10; in git history up to b689730), metres instead of cm:
// cool grey rock broken up by strata and streaks, dark conifer forest on the gentle lower slopes, snow on high flats.
shader_type spatial;
render_mode cull_back;

uniform sampler2D rock_alb : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D rock_nrm : hint_normal, filter_linear_mipmap;
uniform float snow_line = 140.0;     // metres above the lake where snow starts
uniform float snow_fade = 65.0;
uniform float forest_line = 52.0;    // conifer forest below this height
uniform float forest_fade = 14.0;

const vec3 ROCK_TINT = vec3(0.36, 0.39, 0.44);
const vec3 FOREST_TINT = vec3(0.015, 0.032, 0.020);
const vec3 SNOW_TINT = vec3(0.80, 0.84, 0.90);

varying vec3 w_pos;
varying vec3 w_nrm;

void vertex() {
	w_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	w_nrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec2 p = w_pos.xz;
	float h = w_pos.y;
	float nz = normalize(w_nrm).y;   // up-facing share (Unreal's normal Z)
	vec2 uv_macro = vec2(p.x + p.y, p.x - p.y) / 280.0;
	vec2 uv_med = vec2(p.y, -p.x) / 140.0 + vec2(0.31, 0.67);
	vec2 uv_streak = vec2(p.x - p.y, h * 2.2) / 65.0;
	vec2 uv_strata = vec2(p.x + p.y, h * 5.0) / 360.0;
	vec3 r_macro = texture(rock_alb, uv_macro).rgb;
	vec3 r_med = texture(rock_alb, uv_med).rgb;
	vec3 r_strata = texture(rock_alb, uv_strata).rgb;
	vec3 r_streak = texture(rock_alb, uv_streak).rgb;

	vec3 rock = mix(r_macro, r_med, 0.42) * mix(0.68, 1.32, r_strata.r) * mix(0.58, 1.24, r_streak.g);
	float steep = clamp((0.78 - nz) / 0.45, 0.0, 1.0);
	rock *= mix(1.0, mix(0.52, 1.05, r_streak.r), steep);          // dark crevices on cliffs
	rock *= ROCK_TINT * mix(0.42, 1.0, clamp(h / 4.5, 0.0, 1.0));   // wet, dark rock at the waterline

	float for_h = clamp((forest_line - (h + (r_streak.g - 0.5) * 20.0)) / forest_fade, 0.0, 1.0);
	float for_s = clamp((nz - 0.22) / 0.25, 0.0, 1.0);
	vec3 forest = FOREST_TINT * mix(0.55, 1.45, r_streak.r) * mix(0.75, 1.20, r_strata.g);

	float snw_h = clamp((h + (r_strata.r - 0.5) * 32.0 - snow_line) / snow_fade, 0.0, 1.0);
	float snw_s = clamp((nz - 0.42) / 0.28, 0.0, 1.0);
	float snow = snw_h * snw_s;

	vec3 c = mix(rock, forest, for_h * for_s);
	ALBEDO = mix(c, SNOW_TINT, snow);
	ROUGHNESS = mix(0.92, 0.65, snow);
	METALLIC = 0.0;
}
