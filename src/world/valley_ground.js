// The square mile of ground around the yard: one small grid patch, instanced over a quadtree and lifted by a height
// texture in the vertex shader. Each level slides into the next coarser one before the switch, so no seams or pops.
//
//   const v = await createValleyGround(VALLEY, { arrays, rock, litter, lichen, hole });
//   scene.add(v.mesh);  v.update(camPos, camera);  v.heightAt(x, z)
import * as THREE from 'three';
import { makeCanvas } from './textures.js';
import { loadMap, MOUNTAIN_NOISE_GLSL } from './mountain.js';

const SIDE = 32;                       // cells along a patch
const MAX_LEVEL = 4;                   // patches of 64 m .. 1024 m
const REACH = { low: 80, medium: 100, high: 130, ultra: 190 };   // metres of finest detail; must exceed a patch diagonal / 1.2
const MORPH_FROM = 0.72;
const SKIRT = 1.5;                     // cells a patch's rim hangs down, behind any gap to a coarser neighbour
const MAX_NODES = 700;

/** 2 cm heights stored as neighbour differences in two PNG channels (tools/valley/build_valley.py). */
async function decodeHeights(H) {
  const img = new Image();
  img.src = H.png;
  await img.decode();
  const n = H.n, c = makeCanvas(n, n), g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const px = g.getImageData(0, 0, n, n).data, out = new Float32Array(n * n);
  let first = 0;
  for (let j = 0; j < n; j++) {
    let v = 0;
    for (let i = 0; i < n; i++) {
      const o = (j * n + i) * 4, d = ((px[o] << 8) | px[o + 1]) - 0x80;
      v = ((i ? v : first) + d) & 0xffff;
      if (!i) first = v;
      out[j * n + i] = v * H.step + H.base;
    }
  }
  return out;
}

const VERTEX_PARS = `
attribute vec3 aNode;                  // corner x, z and cell size
uniform highp sampler2D uHeights;
uniform highp vec4 uGrid;              // x0, z0, 1 / cell, last index
uniform vec3 uEye;
uniform float uReach;
uniform vec4 uHole;
varying highp vec3 vWPos;
float heightTexel(vec2 p) { return texelFetch(uHeights, ivec2(clamp((p - uGrid.xy) * uGrid.z + 0.5, 0.0, uGrid.w)), 0).r; }`;

const VERTEX = `
vec3 transformed;
{
  vec2 g = position.xz;
  highp vec2 fine = aNode.xy + g * aNode.z;
  highp vec2 coarse = aNode.xy + (g - mod(g, 2.0)) * aNode.z, rim = uGrid.xy + uGrid.w / uGrid.z;
  fine = min(fine, rim); coarse = min(coarse, rim);      // the largest patches reach past the map
  float r = uReach * aNode.z * 0.5;    // cells of 2 m reach uReach, every level doubles
  float k = clamp((distance(fine, uEye.xz) / r - ${MORPH_FROM.toFixed(2)}) / ${(0.97 - MORPH_FROM).toFixed(2)}, 0.0, 1.0);
  if (aNode.z > ${(2 ** (MAX_LEVEL + 1) - 1).toFixed(1)}) k = 0.0;
  transformed = mix(vec3(fine.x, heightTexel(fine), fine.y), vec3(coarse.x, heightTexel(coarse), coarse.y), k);
  transformed.y += position.y * aNode.z;
  // under the yard's own ground: out of its way
  vec2 inset = min(transformed.xz - uHole.xy, uHole.zw - transformed.xz);
  transformed.y -= 0.9 * smoothstep(0.0, 6.0, min(inset.x, inset.y));
}
vWPos = transformed;`;

const FRAGMENT_PARS = `
varying highp vec3 vWPos;
uniform sampler2D uRelief, uZones, uRock, uLitter, uLichen;
uniform highp sampler2DArray uAlb, uSurf;
uniform highp vec4 uSpan;              // x0, z0, 1 / size
uniform vec4 uHole;
uniform vec3 uTile;
${MOUNTAIN_NOISE_GLSL}
float vgCrevice = 1.0, vgRough = 0.95;
vec3 vgN = vec3(0.0, 1.0, 0.0);
vec3 lichenAt(highp vec3 p, vec3 w) {
  return texture2D(uLichen, p.zy).rgb * w.x + texture2D(uLichen, p.xz).rgb * w.y + texture2D(uLichen, p.xy).rgb * w.z;
}
vec3 rockAt(highp vec3 p, vec3 w) {
  return texture2D(uRock, p.zy).rgb * w.x + texture2D(uRock, p.xz).rgb * w.y + texture2D(uRock, p.xy).rgb * w.z;
}
void layer(float id, float tile, highp vec2 p, highp vec2 gx, highp vec2 gy, float w, inout vec3 a, inout vec4 s) {
  if (w < 0.02) return;
  a += w * textureGrad(uAlb, vec3(p * tile, id), gx * tile, gy * tile).rgb;
  s += w * textureGrad(uSurf, vec3(p * tile, id), gx * tile, gy * tile);
}`;

const COLOR = `#include <color_fragment>
{
  vec2 inset = min(vWPos.xz - uHole.xy, uHole.zw - vWPos.xz);
  if (min(inset.x, inset.y) > 0.6) discard;       // the yard has its own ground
  highp vec2 uv = (vWPos.xz - uSpan.xy) * uSpan.z;
  highp vec2 gx = dFdx(vWPos.xz), gy = dFdy(vWPos.xz);
  vec3 rel = texture2D(uRelief, uv).rgb, zone = texture2D(uZones, uv).rgb;
  vgN.xz = rel.rg * 2.0 - 1.0;
  vgN.y = sqrt(max(1.0 - dot(vgN.xz, vgN.xz), 0.02));
  vgN = normalize(vgN);
  float big = mFbm(vWPos.xz * 0.011), mid = mFbm(vWPos.xz * 0.06 + 7.3), small = mNoise(vWPos.xz * 0.45);
  float alp = smoothstep(120.0, 195.0, vWPos.y + (big - 0.5) * 70.0);        // above the trees
  float steep = 1.0 - smoothstep(0.76, 0.88, vgN.y + (mid - 0.5) * 0.14 - alp * 0.05);

  float path = smoothstep(0.30, 0.62, zone.r + (small - 0.5) * 0.35);
  float grass = smoothstep(0.25, 0.65, zone.g + (small - 0.5) * 0.5) * (1.0 - 0.55 * alp);
  float gravel = max(path, alp * smoothstep(0.42, 0.62, mid));
  grass = max(grass, alp * 0.8) * (1.0 - gravel);
  float soil = max(1.0 - grass - gravel, 0.0);

  vec3 a = vec3(0.0); vec4 s = vec4(0.0);
  layer(1.0, uTile.y, vWPos.xz, gx, gy, soil, a, s);
  a = mix(vec3(dot(a, vec3(0.3333))), a, 0.38) * vec3(0.60, 0.66, 0.58);        // needles and leaf litter, not red earth
  // fallen leaves in drifts between bare needles
  float drift = soil * smoothstep(0.38, 0.66, mid * 0.65 + small * 0.35) * (1.0 - alp);
  vec3 leaves = texture2D(uLitter, vWPos.xz * 0.31).rgb;
  a = mix(a, mix(vec3(dot(leaves, vec3(0.3333))), leaves, 0.75) * vec3(0.86, 0.80, 0.72) * soil, drift * 0.85);
  vec3 g = vec3(0.0);
  layer(0.0, uTile.x, vWPos.xz, gx, gy, grass, g, s);
  a += mix(vec3(dot(g, vec3(0.3333))), g, 0.80) * vec3(0.80, 0.74, 0.76);
  g = vec3(0.0);
  layer(2.0, uTile.z, vWPos.xz, gx, gy, gravel, g, s);
  a += mix(g, dot(g, vec3(0.3333)) * vec3(0.78, 0.80, 0.82), max(alp, 0.35));      // grey scree on the heights
  s /= max(grass + soil + gravel, 0.01);
  a *= mix(vec3(0.72, 0.80, 0.62), vec3(1.16, 1.10, 0.96), mid) * mix(0.84, 1.14, big);
  a = mix(a, a * vec3(0.62, 0.80, 0.50), soil * smoothstep(0.45, 0.7, small * 0.4 + mid * 0.6));   // moss
  // from afar the floor of a forest is its undergrowth, not its soil
  float distant = smoothstep(45.0, 220.0, length(vViewPosition)) * soil * (1.0 - alp);
  a = mix(a, vec3(0.046, 0.062, 0.026) * mix(0.75, 1.3, mid), distant * 0.8);
  vgRough = mix(0.8, 1.0, s.b);
  vgCrevice = mix(0.55, 1.0, s.a);
  vec2 dn = (s.xy * 2.0 - 1.0) * (1.0 - smoothstep(25.0, 80.0, length(vViewPosition)));

  if (steep > 0.01) {
    vec3 w = vgN * vgN; w *= w; w /= w.x + w.y + w.z;
    vec3 r0 = rockAt(vWPos * 0.031, w), r1 = rockAt(vWPos * 0.14 + 0.37, w);
    float l1 = dot(r1, vec3(0.3333));
    vec3 rock = r0 * (0.7 + 2.6 * l1);
    float close = 1.0 - smoothstep(25.0, 70.0, length(vViewPosition));
    vec3 r2 = lichenAt(vWPos * 0.42, w);
    r2 = mix(vec3(dot(r2, vec3(0.3333))), r2, 0.4);
    rock *= mix(1.0, 0.35 + 1.9 * dot(r2, vec3(0.3333)), close);
    rock = mix(rock, r2 * 0.8, close * 0.35 * smoothstep(0.4, 0.7, mid));
    float grey = dot(rock, vec3(0.3333));
    rock = mix(grey * vec3(1.02, 1.0, 0.96), rock, 0.2) * mix(0.75, 1.3, big) * mix(0.8, 1.2, smoothstep(0.25, 0.7, rel.b));
    float ledge = smoothstep(0.55, 0.75, vgN.y + (l1 - 0.35) * 0.6) * (1.0 - alp) * smoothstep(0.35, 0.65, mid);
    rock = mix(rock, a * 0.8, ledge * 0.7);
    a = mix(a, rock, steep);
    dn *= 1.0 - steep;
    vgRough = mix(vgRough, 0.95, steep);
    vgCrevice = mix(vgCrevice, mix(0.6, 1.0, smoothstep(0.1, 0.5, l1)), steep);
  }
  float cold = smoothstep(205.0, 330.0, vWPos.y + (big - 0.5) * 60.0);
  float snow = smoothstep(0.95 - 0.33 * cold, 1.05 - 0.33 * cold, vgN.y + (0.52 - rel.b) * 0.7 + (mid - 0.5) * 0.18) * smoothstep(0.02, 0.2, cold);
  a = mix(a, vec3(0.80, 0.84, 0.90), snow);
  vgRough = mix(vgRough, 0.7, snow);
  vgCrevice *= mix(mix(0.55, 0.85, steep), 1.12, smoothstep(0.15, 0.6, rel.b));
  vgN = normalize(vgN + vec3(dn.x, 0.0, -dn.y) * 0.9);
  diffuseColor.rgb = a;
}`;

/** @param {{arrays:{albedo,surface,tile:number[]}, rock:THREE.Texture, hole:number[]}} o ground scans and the yard's rectangle */
export async function createValleyGround(V, { arrays, rock, litter, lichen, hole }) {
  const H = V.height, n = H.n, data = await decodeHeights(H);
  const [relief, zones] = await Promise.all([loadMap(V.relief, false, THREE.ClampToEdgeWrapping), loadMap(V.zones, false, THREE.ClampToEdgeWrapping)]);
  const heights = new THREE.DataTexture(data, n, n, THREE.RedFormat, THREE.FloatType);
  heights.needsUpdate = true;
  const size = H.cell * (n - 1), inv = 1 / H.cell;

  const heightAt = (x, z) => {
    let fx = (x - H.x0) * inv, fz = (z - H.z0) * inv;
    fx = fx < 0 ? 0 : fx > n - 1.001 ? n - 1.001 : fx;
    fz = fz < 0 ? 0 : fz > n - 1.001 ? n - 1.001 : fz;
    const i = fx | 0, j = fz | 0, u = fx - i, v = fz - j, k = j * n + i;
    return (data[k] * (1 - u) + data[k + 1] * u) * (1 - v) + (data[k + n] * (1 - u) + data[k + n + 1] * u) * v;
  };

  // path and meadow weights for the grass and the map
  const zw = zones.image.width, zc = makeCanvas(zw, zw), zg = zc.getContext('2d', { willReadFrequently: true });
  zg.drawImage(zones.image, 0, 0);
  const zpx = zg.getImageData(0, 0, zw, zw).data;
  const zoneAt = (x, z) => {
    const i = Math.min(zw - 1, Math.max(0, ((x - H.x0) / size) * zw | 0)), j = Math.min(zw - 1, Math.max(0, ((z - H.z0) / size) * zw | 0)), o = (j * zw + i) * 4;
    return [zpx[o] / 255, zpx[o + 1] / 255];
  };

  // lowest and highest ground of every node, finest level first
  const levels = [];
  for (let L = 0; L <= MAX_LEVEL; L++) {
    const cells = SIDE << L, m = Math.ceil((n - 1) / cells), lo = new Float32Array(m * m).fill(1e9), hi = new Float32Array(m * m).fill(-1e9);
    if (L === 0) {
      // a patch includes the samples it shares with the next one
      for (let k = 0; k < m * m; k++) {
        const i0 = (k % m) * cells, j0 = ((k / m) | 0) * cells;
        for (let j = j0; j <= Math.min(n - 1, j0 + cells); j++) for (let i = i0; i <= Math.min(n - 1, i0 + cells); i++) {
          const y = data[j * n + i];
          if (y < lo[k]) lo[k] = y;
          if (y > hi[k]) hi[k] = y;
        }
      }
    } else {
      const P = levels[L - 1];
      for (let j = 0; j < P.m; j++) for (let i = 0; i < P.m; i++) {
        const k = (j >> 1) * m + (i >> 1), q = j * P.m + i;
        lo[k] = Math.min(lo[k], P.lo[q]); hi[k] = Math.max(hi[k], P.hi[q]);
      }
    }
    levels.push({ m, lo, hi, size: cells * H.cell });
  }

  const geo = new THREE.InstancedBufferGeometry();
  const GRID = (SIDE + 1) ** 2, pos = new Float32Array((GRID + SIDE * 4) * 3), nor = new Float32Array(pos.length), idx = [];
  for (let j = 0, o = 0; j <= SIDE; j++) for (let i = 0; i <= SIDE; i++, o += 3) { pos[o] = i; pos[o + 2] = j; nor[o + 1] = 1; }
  for (let j = 0; j < SIDE; j++) for (let i = 0; i < SIDE; i++) {
    const a = j * (SIDE + 1) + i, b = a + 1, c = a + SIDE + 1, d = c + 1;
    idx.push(a, c, b, b, c, d);
  }
  // the skirt: every rim vertex again, lower, walked round so that the faces look outwards
  const ring = [];
  for (let i = 0; i < SIDE; i++) ring.push([i, 0]);
  for (let j = 0; j < SIDE; j++) ring.push([SIDE, j]);
  for (let i = SIDE; i > 0; i--) ring.push([i, SIDE]);
  for (let j = SIDE; j > 0; j--) ring.push([0, j]);
  ring.forEach(([i, j], q) => {
    const o = (GRID + q) * 3, r = (q + 1) % ring.length;
    pos[o] = i; pos[o + 1] = -SKIRT; pos[o + 2] = j; nor[o + 1] = 1;
    const a = j * (SIDE + 1) + i, b = ring[r][1] * (SIDE + 1) + ring[r][0], c = GRID + q, d = GRID + r;
    idx.push(a, b, c, b, d, c);
  });
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  geo.setIndex(idx);
  const nodes = new THREE.InstancedBufferAttribute(new Float32Array(MAX_NODES * 3), 3);
  nodes.setUsage(THREE.DynamicDrawUsage);
  geo.setAttribute('aNode', nodes);
  geo.instanceCount = 0;

  const uniforms = {
    uHeights: { value: heights }, uGrid: { value: new THREE.Vector4(H.x0, H.z0, inv, n - 1) }, uEye: { value: new THREE.Vector3() }, uReach: { value: REACH.medium },
    uRelief: { value: relief }, uZones: { value: zones }, uRock: { value: rock }, uLitter: { value: litter }, uLichen: { value: lichen }, uAlb: { value: arrays.albedo }, uSurf: { value: arrays.surface },
    uSpan: { value: new THREE.Vector4(H.x0, H.z0, 1 / size, 0) }, uHole: { value: new THREE.Vector4(...hole) }, uTile: { value: new THREE.Vector3(...arrays.tile.slice(0, 3).map((t) => 1 / t)) },
  };
  const mat = new THREE.MeshStandardMaterial({ roughness: 0.95, metalness: 0 });
  mat.name = 'valley';
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>' + VERTEX_PARS)
      .replace('#include <begin_vertex>', VERTEX);
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>' + FRAGMENT_PARS)
      .replace('#include <color_fragment>', COLOR)
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = vgRough;')
      .replace('#include <normal_fragment_maps>', 'normal = normalize((viewMatrix * vec4(vgN, 0.0)).xyz);')
      .replace('#include <aomap_fragment>', `
        reflectedLight.directDiffuse *= mix(1.0, vgCrevice, 0.4);
        reflectedLight.directSpecular *= 0.5;
        reflectedLight.indirectDiffuse *= vgCrevice;
        reflectedLight.indirectSpecular *= vgCrevice;`);
  };
  mat.customProgramCacheKey = () => 'valley-ground-v2';
  const mesh = new THREE.Mesh(geo, mat);
  mesh.name = 'valley';
  mesh.frustumCulled = false;
  mesh.receiveShadow = true;
  mesh.matrixAutoUpdate = false;

  const frustum = new THREE.Frustum(), pm = new THREE.Matrix4(), box = new THREE.Box3();
  let count = 0, reach = REACH.medium;

  function visit(L, i, j, eye, cull) {
    const N = levels[L];
    if (i >= N.m || j >= N.m) return;
    const x = H.x0 + i * N.size, z = H.z0 + j * N.size, k = j * N.m + i;
    if (cull) {
      box.min.set(x, N.lo[k] - 1, z); box.max.set(x + N.size, N.hi[k] + 1, z + N.size);
      if (!frustum.intersectsBox(box)) return;
    }
    if (L > 0) {
      const dx = Math.max(x - eye.x, 0, eye.x - x - N.size), dz = Math.max(z - eye.z, 0, eye.z - z - N.size);
      if (Math.hypot(dx, dz) < reach * 2 ** (L - 1)) {
        for (let q = 0; q < 4; q++) visit(L - 1, i * 2 + (q & 1), j * 2 + (q >> 1), eye, cull);
        return;
      }
    }
    if (count >= MAX_NODES) return;
    nodes.setXYZ(count++, x, z, H.cell * 2 ** L);
  }

  /** Picks the patches for this eye; without a camera nothing outside the view is dropped. */
  function update(eye, camera) {
    if (camera) {
      camera.updateMatrixWorld();
      pm.copy(camera.matrixWorld).invert().premultiply(camera.projectionMatrix);
      frustum.setFromProjectionMatrix(pm);
    }
    count = 0;
    const top = levels[MAX_LEVEL].m;
    for (let j = 0; j < top; j++) for (let i = 0; i < top; i++) visit(MAX_LEVEL, i, j, eye, !!camera);
    uniforms.uEye.value.copy(eye);
    geo.instanceCount = count;
    nodes.clearUpdateRanges(); nodes.addUpdateRange(0, Math.max(3, count * 3)); nodes.needsUpdate = true;
  }

  return {
    mesh, heightAt, zoneAt, update,
    top: Math.max(...levels[MAX_LEVEL].hi),
    get patches() { return count; },
    setQuality(name) { reach = uniforms.uReach.value = REACH[name] || REACH.medium; },
    dispose() { geo.dispose(); mat.dispose(); heights.dispose(); relief.dispose(); zones.dispose(); },
  };
}
