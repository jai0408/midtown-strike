// Cedar Lodge playable terrain (176 m square), ported from M_LodgeTerrain (unreal/Scripts/ue_env_materials.py, removed 2026-12-10; in git history up to b689730).
// terrain_splat.png: R grass (lawns), G soil (under trees), B gravel (yard, roads, trails), A rock (steep).
// Layers tile in world metres; normals are world-aligned (tangent +X, bitangent +Z), since the mesh is a heightfield.
shader_type spatial;
render_mode depth_draw_opaque, cull_back;

uniform sampler2D splat_tex : hint_default_black, filter_linear, repeat_disable;
uniform sampler2D macro_tex : source_color, filter_linear_mipmap;
uniform sampler2D macro_orm : hint_default_white, filter_linear_mipmap;
uniform sampler2D grass_alb : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D grass_nrm : hint_normal, filter_linear_mipmap_anisotropic;
uniform sampler2D soil_alb : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D soil_nrm : hint_normal, filter_linear_mipmap_anisotropic;
uniform sampler2D gravel_alb : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D gravel_nrm : hint_normal, filter_linear_mipmap_anisotropic;
uniform sampler2D rock_alb : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D rock_nrm : hint_normal, filter_linear_mipmap_anisotropic;

const float HALF = 88.0;
const float SIZE = 176.0;
const float GRASS_TILE = 2.3, GRASS_TILE2 = 5.8, SOIL_TILE = 2.0, GRAVEL_TILE = 0.9, GRAVEL_TILE2 = 2.45;
const float ROCK_TILE = 3.0, GRAVEL_MACRO_TILE = 18.0, GRAVEL_KEEP = 0.38;

varying vec3 w_pos;
varying vec3 w_nrm;

void vertex() {
	w_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	w_nrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

vec2 rot90(vec2 xz, float tile, vec2 offs) {
	return vec2(xz.y, -xz.x) / tile + offs;
}

vec3 unpack(sampler2D t, vec2 uv) {
	return texture(t, uv).rgb * 2.0 - 1.0;
}

void fragment() {
	vec2 xz = w_pos.xz;
	vec4 s = texture(splat_tex, clamp((xz + HALF) / SIZE, 0.0, 1.0));
	float shoulder = s.b * (1.0 - s.b) * 1.4;   // soil edging along the gravel paths
	vec4 w = vec4(s.r, s.g + shoulder, s.b, s.a);
	w /= clamp(w.r + w.g + w.b + w.a, 0.001, 6.0);

	vec3 grass = mix(texture(grass_alb, xz / GRASS_TILE).rgb, texture(grass_alb, rot90(xz, GRASS_TILE2, vec2(0.29, 0.63))).rgb, 0.45)
		* vec3(0.85, 0.92, 0.78);
	vec3 soil = texture(soil_alb, xz / SOIL_TILE).rgb * vec3(0.85, 0.78, 0.68);
	vec3 gv = mix(texture(gravel_alb, xz / GRAVEL_TILE).rgb, texture(gravel_alb, rot90(xz, GRAVEL_TILE2, vec2(0.37, 0.71))).rgb, 0.48);
	float gv_macro = mix(0.80, 1.16, texture(rock_alb, xz / GRAVEL_MACRO_TILE).r);
	vec3 gravel = mix(vec3(0.088, 0.086, 0.082), gv, GRAVEL_KEEP) * gv_macro;
	vec3 rock = texture(rock_alb, xz / ROCK_TILE).rgb;
	vec3 alb = grass * w.r + soil * w.g + gravel * w.b + rock * w.a;

	vec3 n_ts = unpack(grass_nrm, xz / GRASS_TILE) * w.r + unpack(soil_nrm, xz / SOIL_TILE) * w.g
		+ mix(vec3(0.0, 0.0, 1.0), unpack(gravel_nrm, xz / GRAVEL_TILE), 0.28) * w.b + unpack(rock_nrm, xz / ROCK_TILE) * w.a;
	vec3 n = normalize(w_nrm);
	vec3 t = normalize(vec3(1.0, 0.0, 0.0) - n * n.x);
	vec3 b = cross(t, n);
	vec3 n_ws = normalize(t * n_ts.x + b * n_ts.y + n * max(n_ts.z, 0.05));

	vec2 macro_uv = clamp((xz + HALF) / SIZE, 0.0, 1.0);
	vec3 macro = clamp(texture(macro_tex, macro_uv).rgb * 1.45, 0.52, 1.15);
	ALBEDO = alb * mix(vec3(1.0), macro, 0.48);
	ROUGHNESS = 0.94 * w.r + 0.90 * w.g + 0.88 * w.b + 0.78 * w.a;
	METALLIC = 0.0;
	AO = texture(macro_orm, macro_uv).r;
	AO_LIGHT_AFFECT = 0.4;
	NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
}
