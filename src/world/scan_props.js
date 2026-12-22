// Scanned props (crates, barrels, tyres, rocks) as instanced meshes, one draw call per model.
//
//   const props = await buildScanProps(placements);     // [[model, x, y, z, yaw, scale or [sx, sy, sz]], ...]
//   scene.add(props.group);  props.dispose();
//
// Models and textures: src/world/scan_props_asset.js (tools/blender/build_scan_props.py + tools/pack_props.py).
import * as THREE from 'three';
import { SCAN_MODELS, SCAN_TEXTURES } from './scan_props_asset.js';

const TINT = { rock_moss_set_01: [0.74, 0.84, 1.0] };   // desert ochre -> the grey granite of the mountains
const UP = new THREE.Vector3(0, 1, 0);

/** position int16 x3 | uv uint16 x2 | index uint16 x3 per triangle | normal int8 x3 */
export function geometryOf(m) {
  const buf = Uint8Array.from(atob(m.d), (c) => c.charCodeAt(0)).buffer;
  const uvAt = m.v * 6, idxAt = uvAt + m.v * 4, norAt = idxAt + m.t * 6;
  const pos = Float32Array.from(new Int16Array(buf, 0, m.v * 3), (n) => n * m.s);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.BufferAttribute(new Uint16Array(buf, uvAt, m.v * 2), 2, true));
  g.setAttribute('normal', new THREE.BufferAttribute(Float32Array.from(new Int8Array(buf, norAt, m.v * 3), (n) => n / 127), 3));
  g.setIndex(new THREE.BufferAttribute(new Uint16Array(buf, idxAt, m.t * 3), 1));
  return g;
}

async function textureOf(uri, srgb) {
  const img = new Image();
  img.src = uri;
  await img.decode();
  const t = new THREE.Texture(img);
  t.flipY = false;
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  t.needsUpdate = true;
  return t;
}

export async function materialOf(name) {
  const T = SCAN_TEXTURES[name];
  const [map, normalMap, orm] = await Promise.all([textureOf(T.albedo, true), textureOf(T.normal, false), textureOf(T.orm, false)]);
  const m = new THREE.MeshStandardMaterial({ map, normalMap, aoMap: orm, roughnessMap: orm, metalnessMap: orm, roughness: 1, metalness: 1 });
  m.name = 'scan_' + name;
  if (TINT[name]) m.color.setRGB(...TINT[name]);
  return m;
}

export async function buildScanProps(placements) {
  const group = new THREE.Group();
  group.name = 'scan_props';
  const byModel = new Map();
  for (const p of placements) byModel.set(p[0], [...(byModel.get(p[0]) || []), p]);
  const names = [...new Set([...byModel.keys()].map((k) => SCAN_MODELS[k].asset))];
  const materials = new Map(await Promise.all(names.map(async (n) => [n, await materialOf(n)])));

  const m4 = new THREE.Matrix4(), at = new THREE.Vector3(), turn = new THREE.Quaternion(), size = new THREE.Vector3();
  for (const [key, list] of byModel) {
    const model = SCAN_MODELS[key];
    const mesh = new THREE.InstancedMesh(geometryOf(model), materials.get(model.asset), list.length);
    list.forEach(([, x, y, z, yaw, scale], i) => {
      mesh.setMatrixAt(i, m4.compose(at.set(x, y, z), turn.setFromAxisAngle(UP, yaw), Array.isArray(scale) ? size.set(...scale) : size.setScalar(scale)));
    });
    mesh.computeBoundingSphere();
    mesh.name = 'scan_' + key;
    mesh.castShadow = !/^pebble/.test(key);   // too small for the shadow map
    mesh.receiveShadow = true;
    group.add(mesh);
  }
  return {
    group,
    dispose() {
      for (const o of group.children) { o.geometry.dispose(); o.dispose(); }
      for (const m of materials.values()) { for (const t of [m.map, m.normalMap, m.aoMap]) t.dispose(); m.dispose(); }
    },
  };
}
