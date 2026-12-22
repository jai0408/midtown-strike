// The forest floor of the square mile: nettles, ferns, shrubs, flowers and young pines round the camera.
// One instanced draw call; every instance picks its photograph (a clump of scanned plants) from the atlas.
//
//   const under = await createUndergrowth({ site });       // site(x, z, out) fills { y, density, forest, meadow, moist } or density 0
//   scene.add(under.group); under.update(camPos); under.setQuality('high');
import * as THREE from 'three';
import { WILD } from './wild_asset.js';
import { windMaterial, hash, writeMatrix, loadImage } from './foliage.js';

// spacing between candidates and radius, metres
const QUALITY = {
  low: { reach: 22, spacing: 2.2 }, medium: { reach: 38, spacing: 1.7 },
  high: { reach: 60, spacing: 1.35 }, ultra: { reach: 80, spacing: 1.2 },
};
const PATCH = 17;                      // metres: plants of one kind stand together
const STRAY = 0.22;                    // share that ignores its patch
const MOVE = 5;                        // metres the camera moves before the field is laid out again
const BUDGET = 1600;                   // candidates per frame
const GAIN = [1.5, 1.45, 1.35];        // the photographs hold their own crevice shade
const SINK = 0.05;

// [picture, weight, smallest, largest scale] by habitat
const MIX = {
  wet: [['fernside0', 3, 0.9, 1.6], ['fernside1', 3, 0.9, 1.6], ['nettle0', 3, 0.9, 1.4], ['nettle1', 2, 0.9, 1.4], ['celandine0', 2, 0.8, 1.3], ['weed0', 1.5, 1, 1.6]],
  forest: [['fernside0', 3, 0.8, 1.5], ['fernside1', 3, 0.8, 1.5], ['shrub0', 2, 0.8, 1.3], ['shrub1', 2, 0.8, 1.3], ['nettle1', 1, 0.8, 1.2]],
  meadow: [['dandelion0', 2, 0.8, 1.3], ['celandine0', 2, 0.8, 1.2], ['celandine1', 2, 0.8, 1.2], ['periwinkle0', 2, 0.7, 1.1], ['shrub1', 0.7, 0.7, 1.1]],
  high: [['sage0', 3, 0.6, 1.1], ['sage1', 3, 0.6, 1.1], ['sapling1', 0.5, 0.6, 0.9], ['sapling2', 0.7, 0.6, 0.9], ['periwinkle0', 0.8, 0.5, 0.8]],
};
for (const list of Object.values(MIX)) {
  const total = list.reduce((s, m) => s + m[1], 0);
  let sum = 0;
  for (const m of list) { sum += m[1] / total; m.push(sum); }
}
const choose = (list, h) => list.find((m) => h <= m[4]) || list[list.length - 1];

/** Three upright cards, 60 degrees apart, one unit wide and high. */
function clumpGeometry() {
  const pos = [], nor = [], uv = [], col = [], sway = [], idx = [];
  for (let q = 0; q < 3; q++) {
    const a = (q * Math.PI) / 3, c = Math.cos(a), s = Math.sin(a), o = q * 4;
    for (const [u, v] of [[0, 0], [1, 0], [1, 1], [0, 1]]) {
      const w = u - 0.5, l = Math.hypot(0.35, 0.8);
      pos.push(c * w, v, s * w);
      nor.push((c * w * 0.7) / l, 0.8 / l, (s * w * 0.7) / l);
      uv.push(u, v);
      const shade = v ? 1 : 0.5;
      col.push(shade, shade, shade);
      sway.push(v * 0.8);
    }
    idx.push(o, o + 1, o + 2, o, o + 2, o + 3);
  }
  const g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  g.setAttribute('aSway', new THREE.Float32BufferAttribute(sway, 1));
  g.setIndex(idx);
  return g;
}

async function texture(uri, srgb) {
  const t = new THREE.Texture(await loadImage(uri));
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  t.needsUpdate = true;
  return t;
}

/** Smooth 0..1 noise. */
export function valueNoise(x, z, seed) {
  const i = Math.floor(x), j = Math.floor(z), u = x - i, v = z - j, a = u * u * (3 - 2 * u), b = v * v * (3 - 2 * v);
  return (hash(i, j, seed) * (1 - a) + hash(i + 1, j, seed) * a) * (1 - b) + (hash(i, j + 1, seed) * (1 - a) + hash(i + 1, j + 1, seed) * a) * b;
}

export async function createUndergrowth({ site }) {
  const [map, normalMap] = await Promise.all([texture(WILD.atlas, true), texture(WILD.normal, false)]);
  const mat = windMaterial({ map, normalMap, normalScale: 0.8, side: THREE.DoubleSide, amp: 0.07, flutter: 0.02, alphaTest: 0.42, roughness: 0.75, selfLit: 0, twoSidedLight: true, a2c: true });
  mat.color.setRGB(...GAIN);
  const wind = mat.onBeforeCompile, key = mat.customProgramCacheKey();
  mat.onBeforeCompile = (shader, renderer) => {
    wind(shader, renderer);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nattribute vec4 aCell;')
      .replace('#include <uv_vertex>', '#include <uv_vertex>\nvMapUv = vNormalMapUv = aCell.xy + uv * aCell.zw;')
      // a card the eye is standing in is only a smear: fold it away
      .replace('#include <project_vertex>', 'transformed *= smoothstep(0.5, 1.3, distance(instanceMatrix[3].xyz + vec3(0.0, 0.5, 0.0), cameraPosition));\n#include <project_vertex>');
  };
  mat.customProgramCacheKey = () => key + '|cells';
  const geo = clumpGeometry(), group = new THREE.Group(), here = { y: 0, density: 0, forest: 0, meadow: 0, moist: 0 };
  group.name = 'undergrowth';
  let field = null, job = null, last = null;

  function setQuality(name) {
    const q = QUALITY[name] || QUALITY.medium;
    if (field) { group.remove(field.mesh); field.mesh.dispose(); geo.dispose(); }   // geo: frees the old aCell buffer
    const cap = Math.ceil((Math.PI * (q.reach + 2) ** 2) / q.spacing ** 2);
    const mesh = new THREE.InstancedMesh(geo, mat, cap);
    mesh.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(cap * 3), 3);
    const cells = new THREE.InstancedBufferAttribute(new Float32Array(cap * 4), 4);
    geo.setAttribute('aCell', cells);
    for (const a of [mesh.instanceMatrix, mesh.instanceColor, cells]) a.setUsage(THREE.DynamicDrawUsage);
    mesh.count = 0;
    mesh.frustumCulled = false;
    mesh.receiveShadow = true;
    mesh.name = 'undergrowth';
    group.add(mesh);
    mat.userData.uniforms.uFadeR.value = q.reach;
    field = { mesh, cells, cap, ...q, m: new Float32Array(cap * 16), c: new Float32Array(cap * 3), r: new Float32Array(cap * 4) };
    job = last = null;
  }

  function plant(i, j) {
    const f = field, sp = f.spacing, x = (i + 0.05 + 0.9 * hash(i, j, 21)) * sp, z = (j + 0.05 + 0.9 * hash(i, j, 22)) * sp;
    if ((x - job.x) ** 2 + (z - job.z) ** 2 > (f.reach + 1) ** 2) return;
    site(x, z, here);
    // open and crowded spots alternate
    const crowd = 0.25 + 1.5 * valueNoise(x / 9, z / 9, 23);
    if (hash(i, j, 24) > here.density * crowd) return;
    const own = hash(i, j, 25) < STRAY, pick = own ? hash(i, j, 26) : Math.min(1, Math.max(0, (valueNoise(x / PATCH, z / PATCH, 27) - 0.15) / 0.7));
    const h = hash(i, j, 28);
    const list = here.y > 150 + 40 * h ? MIX.high : here.meadow > 0.3 + 0.4 * h ? MIX.meadow : here.moist > 0.35 + 0.4 * h ? MIX.wet : MIX.forest;
    const [name, , lo, hi] = choose(list, pick), cell = WILD.cells[name], o = job.count++;
    const s = lo + (hi - lo) * hash(i, j, 29), w = cell.w * s;
    writeMatrix(f.m, o * 16, x, here.y - SINK, z, hash(i, j, 30) * 6.283, w, cell.h * s * (0.85 + 0.3 * hash(i, j, 31)), w);
    const v = 0.8 + 0.35 * hash(i, j, 32), k = 1 / WILD.grid, inset = 0.002;
    f.c.set([v * (0.94 + 0.14 * hash(i, j, 33)), v, v * 0.94], o * 3);
    f.r.set([(cell.i % WILD.grid) * k + inset, 1 - (Math.floor(cell.i / WILD.grid) + 1) * k + inset, k - 2 * inset, k - 2 * inset], o * 4);
  }

  function step() {
    const f = field;
    for (let n = 0; job.j <= job.j1 && n < BUDGET; job.j++) {
      for (let i = job.i0; i <= job.i1 && job.count < f.cap; i++, n++) plant(i, job.j);
    }
    if (job.j <= job.j1) return;
    const n = job.count;
    for (const [attr, src, w] of [[f.mesh.instanceMatrix, f.m, 16], [f.mesh.instanceColor, f.c, 3], [f.cells, f.r, 4]]) {
      attr.array.set(src.subarray(0, n * w));
      attr.clearUpdateRanges(); attr.addUpdateRange(0, Math.max(1, n * w)); attr.needsUpdate = true;
    }
    f.mesh.count = n;
    last = { x: job.x, z: job.z };
    job = null;
  }

  function update(cam) {
    if (!field) return;
    if (!job && (!last || (cam.x - last.x) ** 2 + (cam.z - last.z) ** 2 > MOVE * MOVE)) {
      const r = field.reach + 1, sp = field.spacing;
      job = { x: cam.x, z: cam.z, i0: Math.floor((cam.x - r) / sp), i1: Math.ceil((cam.x + r) / sp), j: Math.floor((cam.z - r) / sp), j1: Math.ceil((cam.z + r) / sp), count: 0 };
      if (last && (cam.x - last.x) ** 2 + (cam.z - last.z) ** 2 > r * r) { while (job) step(); return; }    // jumped: no empty floor
      if (!last) { while (job) step(); return; }
    }
    if (job) step();
  }

  setQuality('medium');      // the light patch looks for materials on meshes

  return {
    group, update, setQuality,
    get count() { return field ? field.mesh.count : 0; },
    dispose() { if (field) field.mesh.dispose(); geo.dispose(); mat.dispose(); map.dispose(); normalMap.dispose(); },
  };
}
