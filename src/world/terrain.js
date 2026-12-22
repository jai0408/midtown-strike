// Terrain splat shading, patched into the GLB's own terrain material.
//
// LODGE_DATA.terrainLayers = {
//   x0, z0, size,            // the square (metres) the splat covers
//   splat,                   // base64 PNG, RGBA weights: R grass, G soil, B gravel, A rock
//   layers: [4 x { name, tile, albedo, surface, ao }]   // scans packed by tools/pack_ground.py; tile = metres per
//                            // repeat, surface = normal x / y (OpenGL) + roughness, ao = crevice shading
// }
// Albedos and surfaces live in two texture arrays (3 sampler units in total, phones have 16); the AO rides in the
// surface array's alpha. The baked terrain colour stays on as soft macro colour, and the detail fades with distance.
import * as THREE from 'three';
import { makeCanvas, getMaxAnisotropy } from './textures.js';
import { POND_GLSL } from './pond_shape.js';

const LAYER_PX = 1024, LAYER_PX_TOUCH = 512;   // texels per layer side; phones get a quarter of the memory
// 1: every layer is sampled twice so its repeat never shows; 0 (phones): once
const twoCopies = { value: 1 };
export function setTerrainDetail(high) { twoCopies.value = high ? 1 : 0; }

const layerSize = () => (typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches ? LAYER_PX_TOUCH : LAYER_PX);

function blobOf(s) {
  const b64 = s.indexOf(',') >= 0 ? s.slice(s.indexOf(',') + 1) : s;
  const bin = atob(b64), u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  const png = u8[0] === 0x89;
  return new Blob([u8], { type: png ? 'image/png' : 'image/jpeg' });
}

const imageOf = (uri) => new Promise((resolve, reject) => {
  const img = new Image();
  img.onload = () => resolve(img);
  img.onerror = reject;
  img.src = uri;
});

/** Images (data URIs or canvases) -> one RGBA8 texture array; `alphas` (same count) fill the alpha channel. */
async function arrayOf(images, srgb, alphas = null) {
  const size = layerSize();
  const data = new Uint8Array(size * size * 4 * images.length);
  const c = makeCanvas(size, size), g = c.getContext('2d', { willReadFrequently: true });
  const pixels = async (src) => {
    g.drawImage(typeof src === 'string' ? await imageOf(src) : src, 0, 0, size, size);
    return g.getImageData(0, 0, size, size).data;
  };
  for (let i = 0; i < images.length; i++) {
    const offset = i * size * size * 4;
    data.set(await pixels(images[i]), offset);
    if (!alphas) continue;
    const a = await pixels(alphas[i]);
    for (let k = 0; k < a.length; k += 4) data[offset + k + 3] = a[k];
  }
  const t = new THREE.DataArrayTexture(data, size, size, images.length);
  t.format = THREE.RGBAFormat;
  t.type = THREE.UnsignedByteType;
  t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.magFilter = THREE.LinearFilter;
  t.generateMipmaps = true;
  t.anisotropy = getMaxAnisotropy();
  t.needsUpdate = true;
  return t;
}

async function splatTexture(png) {
  let source = png;
  // createImageBitmap with premultiplyAlpha 'none': alpha is the rock weight, not transparency,
  // so where it is 0 (most of the map) a premultiplied decode would wipe the other three weights.
  // The <img> path is only a fallback for WebViews without createImageBitmap options.
  if (typeof png === 'string' && typeof createImageBitmap === 'function') {
    try { source = await createImageBitmap(blobOf(png), { premultiplyAlpha: 'none', colorSpaceConversion: 'none' }); } catch (e) { source = png; }
  }
  if (typeof source === 'string') {
    source = await new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = reject;
      img.src = png.startsWith('data:') ? png : 'data:image/png;base64,' + (png.indexOf(',') >= 0 ? png.slice(png.indexOf(',') + 1) : png);
    });
  }
  const t = new THREE.Texture(source);
  t.flipY = false;   // image row 0 is z0
  t.premultiplyAlpha = false;
  t.colorSpace = THREE.NoColorSpace;
  t.minFilter = t.magFilter = THREE.LinearFilter;
  t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping;
  t.generateMipmaps = false;
  t.needsUpdate = true;
  return t;
}

/**
 * Patches `mat` (the GLB terrain MeshStandardMaterial, with its baked map / normalMap / aoMap) so that
 * the splat layers add the close-up detail. Returns the same material.
 */
export async function applyTerrainSplat(mat, T) {
  const L = T.layers;
  const splat = await splatTexture(T.splat);
  const albedo = await arrayOf(L.map((l) => l.albedo), true);
  const surface = await arrayOf(L.map((l) => l.surface), false, L.map((l) => l.ao));
  const uniforms = {
    uSplat: { value: splat }, uAlb: { value: albedo }, uTwo: twoCopies, uSurf: { value: surface },
    uRect: { value: new THREE.Vector4(T.x0, T.z0, 1 / T.size, 1 / T.size) },
    uTile: { value: new THREE.Vector4(...L.map((l) => 1 / (l.tile || 4))) },
    uFade: { value: new THREE.Vector2(30, 90) },   // detail fully on up to x m, gone by y m
  };
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vWPos;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
        varying vec3 vWPos;
        uniform sampler2D uSplat;
        uniform sampler2DArray uAlb, uSurf;
        uniform vec4 uRect, uTile;
        uniform float uTwo;
        uniform vec2 uFade;
        ${POND_GLSL}
        float tHash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
        float tNoise(vec2 p) {
          vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
          return mix(mix(tHash(i), tHash(i + vec2(1.0, 0.0)), f.x), mix(tHash(i + vec2(0.0, 1.0)), tHash(i + vec2(1.0, 1.0)), f.x), f.y);
        }
        const mat2 TROT = mat2(0.8, -0.6, 0.6, 0.8);   // the second, rotated copy that hides the repeat
        // one ground layer: albedo in a, surface (slope xz, roughness, crevice) in s. k picks between two copies.
        void groundLayer(float layer, float tile, vec2 p, vec2 gx, vec2 gy, float k, out vec3 a, out vec4 s) {
          if (uTwo < 0.5) {
            a = textureGrad(uAlb, vec3(p * tile, layer), gx * tile, gy * tile).rgb;
            s = textureGrad(uSurf, vec3(p * tile, layer), gx * tile, gy * tile);
            s.xy = s.xy * 2.0 - 1.0;
            return;
          }
          vec2 uv = p * tile, q = TROT * uv * 0.71 + 0.37, qx = TROT * gx * (tile * 0.71), qy = TROT * gy * (tile * 0.71);
          vec4 s1 = textureGrad(uSurf, vec3(uv, layer), gx * tile, gy * tile);
          vec4 s2 = textureGrad(uSurf, vec3(q, layer), qx, qy);
          // the copies swap along their own crevices instead of fading through each other, so stones stay whole
          float w = smoothstep(0.4, 0.6, k + (s2.a - s1.a) * 0.5);
          a = mix(textureGrad(uAlb, vec3(uv, layer), gx * tile, gy * tile).rgb, textureGrad(uAlb, vec3(q, layer), qx, qy).rgb, w);
          vec2 n1 = s1.xy * 2.0 - 1.0, n2 = (s2.xy * 2.0 - 1.0) * TROT;
          s = vec4(mix(n1, n2, w), mix(s1.zw, s2.zw, w));
        }`)
      .replace('#include <map_fragment>', `#include <map_fragment>
        // the koi pond basin: no terrain surface over it (shape from world/pond_shape.js)
        {
          vec2 pPond = vWPos.xz - POND_C;
          float pD = length(pPond);
          if (pD < 2.5 || pD < pondRadiusGL(atan(pPond.x, pPond.y + 1e-4)) - 0.15) discard;   // atan(0, 0) is undefined
        }
        vec2 dnTotal = vec2(0.0);
        float dRough = 1.0, dCrevice = 1.0, dFade = 1.0 - smoothstep(uFade.x, uFade.y, length(vViewPosition));
        vec2 p = vWPos.xz;
        vec2 gx = dFdx(p), gy = dFdy(p);   // taken outside the branch: derivatives need uniform flow
        if (dFade > 0.01) {
          // Break up sharp splat-map polygon edges with two-scale organic world-space noise warp
          vec2 uvS = clamp((vWPos.xz - uRect.xy) * uRect.zw, 0.0, 1.0);
          float sWarp = 0.55 * sin(p.x * 0.85 + p.y * 0.62) + 0.35 * sin(p.x * 2.1 - p.y * 1.9 + 1.4);
          vec2 warpUv = vec2(sin(p.y * 0.55 + 0.7), cos(p.x * 0.52 - 0.9)) * (0.0042 * uRect.z * 320.0);
          vec4 sw = texture2D(uSplat, clamp(uvS + warpUv * (0.4 + 0.6 * abs(sWarp)), 0.0, 1.0));
          // outside the splat's weights (or a black texel) = grass
          float sSum = sw.r + sw.g + sw.b + sw.a;
          sw = sSum > 0.01 ? sw / sSum : vec4(1.0, 0.0, 0.0, 0.0);
          // Inject dusty soil shoulder along the gravel-to-grass border so edges feather naturally
          float gvBorder = clamp(sw.z * (1.0 - sw.z) * 4.0, 0.0, 1.0);
          sw.y += gvBorder * (0.28 + 0.18 * sWarp);
          sw = max(sw, vec4(0.0));
          sw /= (sw.x + sw.y + sw.z + sw.w + 1e-4);
          float nBig = tNoise(p * 0.16 + 3.7), nMid = tNoise(p * 0.62 + 11.0), pick = nBig * 0.55 + nMid * 0.45;
          vec3 a0 = vec3(0.0), a1 = a0, a2 = a0, a3 = a0;
          vec4 s0 = vec4(0.0, 0.0, 0.9, 0.0), s1 = s0, s2 = s0, s3 = s0;
          if (sw.x > 0.01) groundLayer(0.0, uTile.x, p, gx, gy, pick, a0, s0);
          if (sw.y > 0.01) groundLayer(1.0, uTile.y, p, gx, gy, pick, a1, s1);
          if (sw.z > 0.01) groundLayer(2.0, uTile.z, p, gx, gy, pick, a2, s2);
          if (sw.w > 0.01) groundLayer(3.0, uTile.w, p, gx, gy, pick, a3, s3);
          // height-aware blend: the high spots of each layer (stones, tufts) stick out of its neighbour
          vec4 hb = sw + vec4(s0.a, s1.a, s2.a, s3.a) * 0.5;
          vec4 bw = max(hb - (max(max(hb.x, hb.y), max(hb.z, hb.w)) - 0.22), 0.0) * step(0.01, sw);
          bw /= (bw.x + bw.y + bw.z + bw.w + 1e-4);
          // a driven yard: fines gather in worn patches, damp stays in the hollows
          float dust = bw.z * smoothstep(0.46, 0.74, nBig * 0.5 + nMid * 0.34 + tNoise(p * 2.7) * 0.16);
          float damp = bw.z * smoothstep(0.5, 0.76, tNoise(p * 0.11 + 41.0) * 0.65 + tNoise(p * 0.47 + 23.0) * 0.35);
          a0 *= mix(vec3(0.8, 0.88, 0.76), vec3(1.14, 1.06, 0.88), pick);   // lush to sun-dried
          vec4 surf = s0 * bw.x + s1 * bw.y + s2 * bw.z + s3 * bw.w;
          vec3 detail = a0 * bw.x + a1 * bw.y + a2 * bw.z + a3 * bw.w;
          detail = mix(detail, detail * 0.35 + vec3(0.17, 0.145, 0.112), dust * 0.55 * (1.0 - surf.a * 0.5));
          detail *= mix(1.0, 0.52, damp);
          // the baked colour stays as soft macro variation
          vec3 macro = clamp(diffuseColor.rgb * 2.35, 0.55, 1.3);
          diffuseColor.rgb = mix(diffuseColor.rgb, detail * mix(vec3(1.0), macro, 0.4), dFade);
          dnTotal = surf.xy * (dFade * (1.0 - dust * 0.45));
          dRough = mix(1.0, surf.z * mix(1.0, 0.55, damp), dFade);
          dCrevice = mix(1.0, surf.a, dFade * 0.85);
        }`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        roughnessFactor = clamp(roughnessFactor * dRough, 0.12, 1.0);`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        {
          // image up is -z in texture space
          vec3 wn = inverseTransformDirection(normal, viewMatrix);
          wn = normalize(wn + vec3(dnTotal.x, 0.0, -dnTotal.y));
          normal = normalize(transformDirection(wn, viewMatrix));
        }`)
      .replace('#include <aomap_fragment>', `#include <aomap_fragment>
        // the lower tiers have no far tree shadows: without this, gravel facing the sun glares white
        reflectedLight.directSpecular *= uTwo > 0.5 ? 1.0 : 0.25;
        reflectedLight.indirectDiffuse *= dCrevice;
        reflectedLight.indirectSpecular *= dCrevice;
        reflectedLight.directDiffuse *= mix(1.0, dCrevice, 0.4);   // crevices are too fine for the shadow map`);
  };
  mat.customProgramCacheKey = () => 'lodge-terrain-splat-v4';
  mat.needsUpdate = true;
  return mat;
}

/** Dev-only stand-in layers (procedural noise) to exercise the shader before the real ones exist. */
export function testTerrainLayers(size = 256) {
  const noise = (seed, base, amp) => {
    const c = makeCanvas(size, size), g = c.getContext('2d');
    const img = g.createImageData(size, size);
    let s = seed;
    const r = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
    const grid = 32, v = new Float32Array(grid * grid).map(r);
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      let n = 0, a = 1, f = 4;
      for (let o = 0; o < 4; o++) {
        const fx = (x / size) * f, fy = (y / size) * f, ix = Math.floor(fx), iy = Math.floor(fy), u = fx - ix, w = fy - iy;
        const h = (i, j) => v[((j % grid) * grid + (i % grid))];
        n += a * ((h(ix, iy) * (1 - u) + h(ix + 1, iy) * u) * (1 - w) + (h(ix, iy + 1) * (1 - u) + h(ix + 1, iy + 1) * u) * w);
        a *= 0.5; f *= 2;
      }
      n = n / 1.875 - 0.5;
      const o = (y * size + x) * 4;
      for (let k = 0; k < 3; k++) img.data[o + k] = Math.max(0, Math.min(255, base[k] + n * amp));
      img.data[o + 3] = 255;
    }
    g.putImageData(img, 0, 0);
    return c;
  };
  const white = () => { const c = makeCanvas(8, 8), g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, 8, 8); return c; };
  const flat = () => { const c = makeCanvas(8, 8), g = c.getContext('2d'); g.fillStyle = '#8080e6'; g.fillRect(0, 0, 8, 8); return c; };
  // splat: grass everywhere, soil / gravel / rock in blobs
  const sc = makeCanvas(128, 128), sg = sc.getContext('2d'), si = sg.createImageData(128, 128);
  for (let y = 0; y < 128; y++) for (let x = 0; x < 128; x++) {
    const o = (y * 128 + x) * 4, a = Math.sin(x * 0.17) * Math.cos(y * 0.13), b = Math.sin(x * 0.07 + 2) * Math.sin(y * 0.09);
    si.data[o] = 200; si.data[o + 1] = a > 0.4 ? 255 : 0; si.data[o + 2] = b > 0.5 ? 255 : 0; si.data[o + 3] = a < -0.6 ? 255 : 0;
  }
  sg.putImageData(si, 0, 0);
  return {
    x0: -160, z0: -160, size: 320, splat: sc.toDataURL('image/png'),
    layers: [
      { name: 'grass', tile: 3, albedo: noise(1, [70, 110, 40], 90), surface: flat(), ao: white() },
      { name: 'soil', tile: 3, albedo: noise(2, [95, 70, 48], 70), surface: flat(), ao: white() },
      { name: 'gravel', tile: 2, albedo: noise(3, [130, 125, 115], 110), surface: flat(), ao: white() },
      { name: 'rock', tile: 4, albedo: noise(4, [105, 100, 98], 80), surface: flat(), ao: white() },
    ],
  };
}
