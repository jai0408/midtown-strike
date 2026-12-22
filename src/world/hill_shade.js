// The shadow the hills throw, for everything that is lit by the sun: a map of the height up to which that shadow
// reaches at every point ("ceiling", world metres). A soldier or a tree above the ceiling stands in the sun.
//
//   const shade = createHillShade({ heightAt, x0, z0, size, sunDir });
//   shade.uniforms, shade.PARS, shade.LIGHT      // spliced into materials by light_volume.js
import * as THREE from 'three';

const N = 640;              // samples along a side: 4 m apart on the 2560 m square
const SOFT = 2.2;           // metres of half shadow above and below the edge

export const HILL_PARS = `
#define HILL_SHADE
uniform highp sampler2D uHill;
uniform highp vec4 uHillSpan;      // x0, z0, 1 / size, on
float gHill = 1.0;
float hillSun(highp vec3 p) {
  float c = texture2D(uHill, (p.xz - uHillSpan.xy) * uHillSpan.z).r;
  return mix(1.0, smoothstep(-${SOFT.toFixed(1)}, ${SOFT.toFixed(1)}, p.y - c), uHillSpan.w);
}`;

const SUN_LINE = 'getDirectionalLightInfo( directionalLight, directLight );';

/** three's light loop with the sun (light 0) dimmed by gHill. */
export function hillLights() {
  const src = THREE.ShaderChunk.lights_fragment_begin;
  if (!src.includes(SUN_LINE)) throw new Error('hill shade: three.js light chunk changed');
  return 'gHill = hillSun(vGiPos);\n' + src.replace(SUN_LINE, `${SUN_LINE}
		#if UNROLLED_LOOP_INDEX == 0
		directLight.color *= gHill;
		#endif`);
}

/** Walks away from the sun row by row: ceiling = max(ground, ceiling) one step nearer the sun, less the sun's drop. */
export function shadowCeiling(heightAt, x0, z0, size, sunDir, n = N) {
  const cell = size / n, h = new Float32Array(n * n), c = new Float32Array(n * n).fill(-1e4);
  for (let j = 0, k = 0; j < n; j++) for (let i = 0; i < n; i++, k++) h[k] = heightAt(x0 + (i + 0.5) * cell, z0 + (j + 0.5) * cell);
  const { x: sx, y: sy, z: sz } = sunDir, major = Math.abs(sx) >= Math.abs(sz);
  const a = major ? sx : sz, b = major ? sz : sx, dir = a > 0 ? 1 : -1, side = b / Math.abs(a);      // per step along the major axis
  const drop = (cell * Math.hypot(1, side) * sy) / Math.hypot(sx, sz);
  const at = major ? (p, q) => q * n + p : (p, q) => p * n + q;
  for (let s = 1; s < n; s++) {
    const p = dir > 0 ? n - 1 - s : s, from = p + dir;
    for (let q = 0; q < n; q++) {
      const f = q + side;
      if (f < 0 || f > n - 1) continue;          // the sun comes in past the edge of the map
      const q0 = Math.min(n - 2, Math.floor(f)), t = f - q0, k0 = at(from, q0), k1 = at(from, q0 + 1);
      c[at(p, q)] = (Math.max(h[k0], c[k0]) * (1 - t) + Math.max(h[k1], c[k1]) * t) - drop;
    }
  }
  return c;
}

export function createHillShade({ heightAt, x0, z0, size, sunDir }) {
  const c = shadowCeiling(heightAt, x0, z0, size, sunDir), half = new Uint16Array(c.length);
  for (let i = 0; i < c.length; i++) half[i] = THREE.DataUtils.toHalfFloat(Math.max(c[i], -100));
  const map = new THREE.DataTexture(half, N, N, THREE.RedFormat, THREE.HalfFloatType);
  map.minFilter = map.magFilter = THREE.LinearFilter;
  map.needsUpdate = true;
  return {
    uniforms: { uHill: { value: map }, uHillSpan: { value: new THREE.Vector4(x0, z0, 1 / size, 1) } },
    dispose() { map.dispose(); },
  };
}
