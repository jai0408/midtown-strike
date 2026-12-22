// Baked bounced light: a grid of ambient cubes (six directional irradiance values per 1 m cell) in one 3D texture.
//
//   const vol = await createLightVolume(LODGE_LIGHT);
//   vol.apply(root);        // patch every lit material below root (safe to call again: new materials only)
//   vol.setEnabled(on);     // off: materials fall back to the hemisphere light and the sky environment
//
// Inside the grid it replaces the flat ambient light, so shade under trees, porches and cars is really dark, sunlit
// gravel throws warm light up the walls, and rooms are lit through their doors. Made by tools/blender/bake_light_volume.py.
import * as THREE from 'three';
import { makeCanvas } from './textures.js';
import { HILL_PARS, hillLights } from './hill_shade.js';

const FACES = 6;
const NORMAL_PUSH = 0.6;    // metres off the surface: keeps a wall from reading the cells on its other side
const EDGE_FADE = 5;        // metres over which the grid gives way to the flat ambient light
const TOP_FADE = 2.5;
const OPEN_SKY = 1.35;      // SKY in bake_light_volume.py: irradiance where nothing blocks the sky

const VERTEX = `
  {
    vec4 giP = vec4(transformed, 1.0);
    #ifdef USE_INSTANCING
      giP = instanceMatrix * giP;
    #endif
    vGiPos = (modelMatrix * giP).xyz;
  }`;

const FRAGMENT_PARS = `
varying vec3 vGiPos;
uniform highp sampler3D uGiMap;
uniform vec3 uGiOrigin, uGiSize;
uniform vec2 uGiLook;   // range, on / off
vec3 giFace(vec3 q, float face) {
  return texture(uGiMap, vec3(q.xy, (face + q.z) / ${FACES}.0)).rgb;
}`;

// after three.js has gathered the hemisphere light and the environment, before they reach the surface
const FRAGMENT = `
#if defined(RE_IndirectDiffuse)
  if (uGiLook.y > 0.0) {
    vec3 giN = inverseTransformDirection(nonPerturbedNormal, viewMatrix);
    vec3 giL = vGiPos + giN * ${NORMAL_PUSH.toFixed(2)} - uGiOrigin;
    vec2 giE = min(giL.xz, uGiSize.xz - giL.xz) / ${EDGE_FADE.toFixed(1)};
    float giW = clamp(min(giE.x, giE.y), 0.0, 1.0) * clamp((uGiSize.y - giL.y) / ${TOP_FADE.toFixed(1)}, 0.0, 1.0) * uGiLook.y;
    if (giW > 0.0) {
      vec3 giD = inverseTransformDirection(geometryNormal, viewMatrix), giQ = giD * giD;
      vec3 giC = vec3(giL.x / uGiSize.x, giL.z / uGiSize.z, clamp(giL.y, 0.5, uGiSize.y - 0.5) / uGiSize.y);
      vec3 giE3 = uGiLook.x * (giQ.x * giFace(giC, giD.x < 0.0 ? 1.0 : 0.0)
                             + giQ.y * giFace(giC, giD.y < 0.0 ? 3.0 : 2.0)
                             + giQ.z * giFace(giC, giD.z < 0.0 ? 5.0 : 4.0));
      irradiance = mix(irradiance, giE3, giW);
      iblIrradiance *= 1.0 - giW;
      #if defined(USE_ENVMAP) && defined(RE_IndirectSpecular)
        // what the sky cannot reach cannot mirror the sky either
        radiance *= mix(1.0, clamp(dot(giE3, vec3(0.3333)) / ${(OPEN_SKY * 0.7).toFixed(3)}, 0.06, 1.0), giW);
      #endif
    }
  }
#endif`;

async function volumeTexture({ size: [nx, ny, nz], sheet }) {
  const img = new Image();
  img.src = sheet;
  await img.decode();
  const c = makeCanvas(img.width, img.height), g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const px = new Uint32Array(g.getImageData(0, 0, c.width, c.height).data.buffer);
  const out = new Uint32Array(nx * ny * nz * FACES);
  let o = 0;
  for (let f = 0; f < FACES; f++) {
    for (let y = 0; y < ny; y++) {
      for (let z = 0; z < nz; z++, o += nx) {
        const from = (f * nz + z) * c.width + y * nx;
        out.set(px.subarray(from, from + nx), o);
      }
    }
  }
  const t = new THREE.Data3DTexture(new Uint8Array(out.buffer), nx, nz, ny * FACES);
  t.format = THREE.RGBAFormat;
  t.type = THREE.UnsignedByteType;
  t.colorSpace = THREE.SRGBColorSpace;
  t.minFilter = t.magFilter = THREE.LinearFilter;
  t.needsUpdate = true;
  return t;
}

/** hill: optional createHillShade() result, applied to the same materials. */
export async function createLightVolume(data, hill = null) {
  const map = await volumeTexture(data);
  const uniforms = {
    uGiMap: { value: map },
    uGiOrigin: { value: new THREE.Vector3(...data.origin) },
    uGiSize: { value: new THREE.Vector3(...data.size) },
    uGiLook: { value: new THREE.Vector2(data.range, 1) },
  };
  const seen = new WeakSet();

  const patch = (m) => {
    if (seen.has(m) || !(m.isMeshStandardMaterial || m.isMeshLambertMaterial || m.isMeshPhongMaterial)) return;
    seen.add(m);
    const compile = m.onBeforeCompile, key = m.customProgramCacheKey;
    const through = (m.userData.lightThrough || 0).toFixed(2);   // leaves let this share of the open ambient light in
    const ownKey = key.call(m);   // three's default key is the text of onBeforeCompile: read it before wrapping
    m.onBeforeCompile = function (shader, renderer) {
      compile.call(this, shader, renderer);
      Object.assign(shader.uniforms, uniforms, hill ? hill.uniforms : {});
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', '#include <common>\nvarying vec3 vGiPos;')
        .replace('#include <project_vertex>', '#include <project_vertex>' + VERTEX);
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', '#include <common>' + FRAGMENT_PARS + (hill ? HILL_PARS : ''))
        .replace('#include <lights_fragment_begin>', hill ? hillLights() : '#include <lights_fragment_begin>')
        .replace('#include <lights_fragment_maps>', '#include <lights_fragment_maps>' + FRAGMENT.replace('* uGiLook.y;', `* uGiLook.y * ${(1 - through).toFixed(2)};`));
    };
    m.customProgramCacheKey = () => `${ownKey}|gi2|${through}|${hill ? 'h' : ''}`;
    m.needsUpdate = true;
  };

  return {
    apply(root) {
      root.traverse((o) => {
        if (!o.material) return;
        for (const m of Array.isArray(o.material) ? o.material : [o.material]) patch(m);
      });
    },
    setEnabled(on) { uniforms.uGiLook.value.y = on ? 1 : 0; },
    dispose() { uniforms.uGiLook.value.y = 0; uniforms.uGiMap.value = null; map.dispose(); if (hill) hill.dispose(); },
  };
}
