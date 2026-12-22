// Backdrop mountains (eroded relief map, scanned rock, forest, snow) and the hills between them and the map.
// Mali/Adreno safe: no derivatives in non-uniform branches, guarded normalizes, pow-free weights.
import * as THREE from 'three';
import { getMaxAnisotropy } from './textures.js';

export const MOUNTAIN_NOISE_GLSL = `
        float mHash(vec2 p) {
          vec3 p3 = fract(vec3(p.xyx) * 0.1031);
          p3 += dot(p3, p3.yzx + 33.33);
          return fract((p3.x + p3.y) * p3.z);
        }
        float mNoise(vec2 p) {
          vec2 i = floor(p), f = fract(p);
          f = f * f * (3.0 - 2.0 * f);
          return mix(
            mix(mHash(i), mHash(i + vec2(1.0, 0.0)), f.x),
            mix(mHash(i + vec2(0.0, 1.0)), mHash(i + vec2(1.0, 1.0)), f.x),
            f.y
          );
        }
        float mFbm(vec2 p) {
          float s = mNoise(p) * 0.54;
          p = mat2(0.8, -0.6, 0.6, 0.8) * p * 2.07;
          s += mNoise(p) * 0.30;
          p = mat2(0.8, -0.6, 0.6, 0.8) * p * 2.03;
          s += mNoise(p) * 0.16;
          return s;
        }`;

/** Loads an image as a texture; top row at v = 0. */
export async function loadMap(src, srgb, wrap) {
  const img = new Image();
  img.src = src;
  await img.decode();
  const t = new THREE.Texture(img);
  t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  t.wrapS = t.wrapT = wrap;
  t.anisotropy = getMaxAnisotropy();
  t.flipY = false;
  t.needsUpdate = true;
  return t;
}
