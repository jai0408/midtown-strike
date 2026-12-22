// Draws every street vehicle with instancing: one InstancedMesh per kind and level of detail, refilled as the camera moves.
// The meshes come from tools/blender/build_vehicles.py; the material is in vehicle_material.js.
import * as THREE from 'three';
import { VEHICLE_ASSETS } from './vehicles_asset.js';
import { vehicleGeometry } from './vehicle_material.js';

/** Metres at drawScale 1 up to which each level of detail is used; the last one is the draw distance. */
export const VEHICLE_LOD = [20, 62, 300];
const LOD_SCALE_MAX = 1.3;      // a long draw distance does not need equally long close-up detail
const KEEP_NEAR = 45;           // kept even behind the camera: their shadows can fall into view
const CULL_PAD = 3;             // metres added to the bounds, hides the one-frame lag of the camera
const SHADOW_MARGIN = 20;       // metres: long low-sun shadows reaching into the shadow box
const PAINT_STRIDE = 8;         // tint rgb + burnt, second tint rgb + unused

const _mat = new THREE.Matrix4(), _frustum = new THREE.Frustum(), _sphere = new THREE.Sphere();

function makeSlot(kind, lod, capacity, material) {
  const geometry = vehicleGeometry(VEHICLE_ASSETS[kind].lods[lod]);
  const paint = new THREE.InstancedInterleavedBuffer(new Float32Array(capacity * PAINT_STRIDE), PAINT_STRIDE);
  paint.setUsage(THREE.DynamicDrawUsage);
  geometry.setAttribute('iTint', new THREE.InterleavedBufferAttribute(paint, 4, 0));
  geometry.setAttribute('iTint2', new THREE.InterleavedBufferAttribute(paint, 4, 4));
  const mesh = new THREE.InstancedMesh(geometry, material, capacity);
  mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  mesh.name = `veh|${kind}|${lod}`;
  mesh.frustumCulled = false;
  mesh.matrixAutoUpdate = false;
  mesh.receiveShadow = true;
  mesh.userData.shadowHigh = true;   // midtown.js setQuality(): casts shadows on High/Ultra only
  mesh.count = 0;
  mesh.visible = false;
  return { mesh, paint };
}

function upload(buffer, count) {
  buffer.clearUpdateRanges();
  buffer.addUpdateRange(0, count);
  buffer.needsUpdate = true;
}

function makeCar({ kind, x, y, z, yaw, tint, tint2, burnt }) {
  const radius = VEHICLE_ASSETS[kind].radius || (VEHICLE_ASSETS[kind].radius = vehicleGeometry(VEHICLE_ASSETS[kind].lods[2]).boundingSphere.radius);
  return {
    kind, x, y, z, radius,
    matrix: new THREE.Matrix4().makeRotationY(yaw).setPosition(x, y, z).toArray(),
    paint: [...tint, burnt ? 1 : 0, ...tint2, 0],
  };
}

/** list: [{ kind, x, y, z, yaw, tint, tint2, burnt }]. Returns { group, update(camPos, drawScale, camera?), fillForStaticShadow(on, x, z, radius) }. */
export function createFleet(list, material) {
  const group = new THREE.Group();
  group.name = 'vehicles';
  let cars = list.map(makeCar);
  const slots = new Map();
  for (const kind of new Set(cars.map((c) => c.kind))) {
    const n = cars.filter((c) => c.kind === kind).length;
    const s = VEHICLE_LOD.map((_, lod) => makeSlot(kind, lod, n, material));
    slots.set(kind, s);
    group.add(...s.map((q) => q.mesh));
  }
  cars = cars.map((c) => ({ ...c, slots: slots.get(c.kind) }));

  const last = { pos: new THREE.Vector3(1e9, 0, 0), scale: 0, camera: null, view: new THREE.Matrix4() };

  function fill(pickLod) {
    for (const s of slots.values()) for (const q of s) q.mesh.count = 0;
    for (const car of cars) {
      const lod = pickLod(car);
      if (lod < 0) continue;
      const { mesh, paint } = car.slots[lod];
      mesh.instanceMatrix.array.set(car.matrix, mesh.count * 16);
      paint.array.set(car.paint, mesh.count * PAINT_STRIDE);
      mesh.count++;
    }
    for (const s of slots.values()) {
      for (const { mesh, paint } of s) {
        mesh.visible = mesh.count > 0;
        if (!mesh.visible) continue;
        upload(mesh.instanceMatrix, mesh.count * 16);
        upload(paint, mesh.count * PAINT_STRIDE);
      }
    }
  }

  function update(camPos, drawScale = 1, camera = null) {
    if (camera) {
      camera.updateMatrixWorld();     // the menu and photo cameras were moved this frame
      _mat.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    }
    if (last.camera === camera && last.scale === drawScale && last.pos.equals(camPos) && (!camera || last.view.equals(_mat))) return;
    last.pos.copy(camPos); last.scale = drawScale; last.camera = camera;
    if (camera) last.view.copy(_mat);
    const near = Math.min(drawScale, LOD_SCALE_MAX);
    const [d0, d1, d2] = [VEHICLE_LOD[0] * near, VEHICLE_LOD[1] * near, VEHICLE_LOD[2] * drawScale];
    if (camera) _frustum.setFromProjectionMatrix(_mat);
    fill((car) => {
      const d = Math.hypot(car.x - camPos.x, car.y - camPos.y, car.z - camPos.z);
      if (d > d2) return -1;
      if (camera && d > KEEP_NEAR) {
        _sphere.center.set(car.x, car.y, car.z);
        _sphere.radius = car.radius + CULL_PAD;
        if (!_frustum.intersectsSphere(_sphere)) return -1;
      }
      return d < d0 ? 0 : d < d1 ? 1 : 2;
    });
  }

  /** The far sun shadow is drawn once and kept: it needs every vehicle within its radius, not just the ones in view. */
  function fillForStaticShadow(on, x = 0, z = 0, radius = Infinity) {
    if (on) {
      const reach = radius * Math.SQRT2 + SHADOW_MARGIN;    // the shadow box is a square
      fill((car) => (Math.hypot(car.x - x, car.z - z) < reach ? 2 : -1));
      return;
    }
    const { camera, scale } = last;
    last.scale = 0;                   // force the refill
    if (scale) update(last.pos, scale, camera);
  }

  const tris = cars.reduce((n, c) => n + VEHICLE_ASSETS[c.kind].lods[2].meta.tris, 0);
  return { group, update, fillForStaticShadow, tris };
}
