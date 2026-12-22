import * as THREE from 'three';

// The final look, shared by the full and the phone post pipelines so both quality
// tiers grade the same: AgX tone curve (bright signs and sunlit walls roll off to
// white instead of clipping to a flat hue), contrast, saturation, vignette, dither.
// AgX fit: Benjamin Wrensch's minimal AgX, as used by Filament and three.js.
const AGX_GLSL = `
  vec3 agxCurve(vec3 x) {
    vec3 x2 = x * x, x4 = x2 * x2;
    return 15.5 * x4 * x2 - 40.14 * x4 * x + 31.96 * x4 - 6.868 * x2 * x + 0.4298 * x2 + 0.1191 * x - 0.00232;
  }
  vec3 agx(vec3 c, float contrast, float sat) {
    const mat3 inset = mat3(0.842479062253094, 0.0423282422610123, 0.0423756549057051,
                            0.0784335999999992, 0.878468636469772, 0.0784336,
                            0.0792237451477643, 0.0791661274605434, 0.879142973793104);
    const mat3 outset = mat3(1.19687900512017, -0.0528968517574562, -0.0529716355144438,
                             -0.0980208811401368, 1.15190312990417, -0.0980434501171241,
                             -0.0990297440797205, -0.0989611768448433, 1.15107367264116);
    c = inset * max(c, vec3(1e-6));
    c = clamp((log2(max(c, vec3(1e-6))) + 12.47393) / 16.5, 0.0, 1.0);
    c = agxCurve(c);
    c = pow(max(c, vec3(1e-5)), vec3(contrast));
    float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
    c = max(vec3(l) + (c - vec3(l)) * sat, vec3(0.0));
    return clamp(outset * c, 0.0, 1.0);   // already display-encoded
  }
`;

export const GRADE_GLSL = `
  ${AGX_GLSL}
  vec3 gradeFinal(vec3 hdr, float exposure, float sat, float contrast, vec2 uv, vec2 px) {
    vec3 c = agx(hdr * exposure, contrast, sat);
    float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
    c *= mix(vec3(0.975, 0.995, 1.025), vec3(1.015, 1.0, 0.98), smoothstep(0.1, 0.75, l));
    vec2 v = uv - 0.5;
    c *= 1.0 - dot(v, v) * 0.26;
    // half an 8-bit step of noise: skies and dusk gradients do not band
    c += (fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715)))) - 0.5) / 255.0;
    return c;
  }
`;

const LOW_CONTRAST = 1.4, LOW_SAT = 1.22;   // between the two maps' grades
const CUSTOM_STUB = 'vec3 CustomToneMapping( vec3 color ) { return color; }';

/**
 * Low quality has no post pass, so the same curve runs inside each material as three's custom tone mapping.
 * Names are prefixed: the post shaders carry their own copy of the curve. Returns the tone mapping to use.
 */
export function installLowToneMapping() {
  const src = THREE.ShaderChunk.tonemapping_pars_fragment;
  if (src.includes('lowAgx')) return THREE.CustomToneMapping;
  if (!src.includes(CUSTOM_STUB)) { console.warn('grade: three.js tone mapping chunk changed, using its AgX'); return THREE.AgXToneMapping; }
  THREE.ShaderChunk.tonemapping_pars_fragment = src.replace(CUSTOM_STUB, `${AGX_GLSL.replace(/\bagx/g, 'lowAgx')}
  vec3 CustomToneMapping( vec3 color ) {   // decoded again: three encodes to sRGB afterwards
    return pow( max( lowAgx( color * toneMappingExposure, ${LOW_CONTRAST.toFixed(2)}, ${LOW_SAT.toFixed(2)} ), vec3( 1e-5 ) ), vec3( 2.2 ) );
  }`);
  return THREE.CustomToneMapping;
}
