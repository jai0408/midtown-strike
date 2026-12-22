// Boulders, dead wood and cliff faces of the square mile: scans, placed by rule from the ground itself.
//
//   const wild = await createWildProps({ ground: { heightAt, zoneAt }, area, clear });
//   wild.colliders      // boxes for the physics world, before it is finalized
//   wild.update(camPos)
import * as THREE from 'three';
import { SCAN_MODELS } from './scan_props_asset.js';
import { geometryOf, materialOf } from './scan_props.js';
import { hash } from './foliage.js';
import { F_DEFAULT, S_CONCRETE, S_WOOD } from '../core/physics.js';

const CELL = 11;                       // metres between candidate spots
const MOVE = 4;
const CLIFF_SLOPE = 1.02;              // rise per metre: 46 degrees
const OUTCROP_SLOPE = 0.8;             // above what anyone can climb
const BASE_SCALE = { cliff0: 2.0, cliff1: 3.0, cliff2: 1.25, cliff3: 1, cliff4: 0.8 };
const FOOT = 14;                       // metres downhill of a cliff where broken rock gathers
// model: distance of the full mesh, distance at which it goes, casts a shadow
const KINDS = {
  boulder: [38, 260, true], cliff0: [70, 900, true], cliff1: [60, 800, true], cliff2: [100, 1300, true], cliff3: [90, 1200, true], cliff4: [120, 1500, true],
  rock0: [80, 80, true], rock2: [80, 80, true], rock3: [80, 80, true], trunk: [120, 120, true], stump: [70, 70, true], stump2: [70, 70, true],
  branch0: [40, 40, false], branch1: [34, 34, false], branch2: [30, 30, false],
};
const GREY = [0.80, 0.84, 0.88], WOOD = /branch|stump|trunk|tree/;

const UP = new THREE.Vector3(0, 1, 0), RIGHT = new THREE.Vector3(1, 0, 0);

/** Where everything stands: { model: [[x, y, z, yaw, tilt, scale], ...] } plus collision boxes. */
export function placeWild({ heightAt, zoneAt }, area, clear) {
  const items = Object.fromEntries(Object.keys(KINDS).map((k) => [k, []])), colliders = [];
  const grade = (x, z, e) => [(heightAt(x + e, z) - heightAt(x - e, z)) / (2 * e), (heightAt(x, z + e) - heightAt(x, z - e)) / (2 * e)];
  const box = (x, y, z, r, h, surf) => colliders.push([x - r, y - 0.5, z - r, x + r, y + h, z + r, F_DEFAULT, surf]);
  const n = Math.floor((area.x1 - area.x0) / CELL), m = Math.floor((area.z1 - area.z0) / CELL);
  for (let j = 0; j < m; j++) {
    for (let i = 0; i < n; i++) {
      const R = (s) => hash(i, j, s), x = area.x0 + (i + R(41)) * CELL, z = area.z0 + (j + R(42)) * CELL;
      if (!clear(x, z)) continue;
      const y = heightAt(x, z), [gx, gz] = grade(x, z, 3), slope = Math.hypot(gx, gz), yaw = R(43) * 6.283;
      // jagged faces in the walls, rounded outcrops on the slopes just below that; both too steep to stand on
      const wall = slope > CLIFF_SLOPE;
      if (wall || (slope > OUTCROP_SLOPE && R(44) < 0.3)) {
        const kind = wall ? ['cliff0', 'cliff1', 'cliff2', 'cliff2'][Math.floor(R(44) * 4)] : R(45) < 0.6 ? 'cliff3' : 'cliff4', size = SCAN_MODELS[kind].size;
        const s = BASE_SCALE[kind] * (0.8 + 0.5 * R(45)), nx = -gx / slope, nz = -gz / slope, flat = 1 / Math.hypot(1, slope);
        const lean = Math.min(0.75, Math.PI / 2 - Math.atan(slope)), sunk = size[2] * s * (wall ? 0.16 : 0.22);
        // near a crest the scan's open back would show against the sky
        const top = size[1] * s * 0.5;
        if (heightAt(x + (gx / slope) * top, z + (gz / slope) * top) - y < top * 0.6) continue;
        // its middle sits a little inside the slope; the model's origin is the middle of its foot
        const turn = Math.atan2(nx, nz) + (R(46) - 0.5) * 0.4, up = (size[1] / 2) * s * Math.cos(lean), back = (size[1] / 2) * s * Math.sin(lean);
        items[kind].push([x + Math.sin(turn) * back - nx * slope * flat * sunk, y - up - flat * sunk, z + Math.cos(turn) * back - nz * slope * flat * sunk, turn, -lean, s]);
        continue;
      }
      const [path, meadow] = zoneAt(x, z);
      const bare = y > 200;                  // the summit counts as path: no plants, but stones
      if (path > 0.25 && !bare) continue;
      // broken rock below cliffs, loose stones on the heights, a few anywhere
      const above = slope > 0.05 ? grade(x + (gx / slope) * FOOT, z + (gz / slope) * FOOT, 3) : [0, 0];
      const rubble = Math.hypot(...above) > CLIFF_SLOPE ? 0.65 : bare ? 0.3 : y > 170 ? 0.18 : 0.05 * (1 - meadow);
      const tilt = Math.min(0.35, slope * 0.4) * (R(47) - 0.3);
      if (R(48) < rubble) {
        if (R(49) < 0.55) {
          const s = 0.45 + 1.0 * R(50) ** 2, r = 1.15 * s;
          items.boulder.push([x, y - 0.3 * s, z, yaw, tilt, s]);
          if (s > 0.55) box(x, y, z, r * 0.8, 1.0 * s, S_CONCRETE);
        } else {
          const s = 0.35 + 0.55 * R(50);
          items[['rock0', 'rock2', 'rock3'][Math.floor(R(51) * 3)]].push([x, y - 0.15 * s, z, yaw, tilt, s]);
        }
        continue;
      }
      if (meadow > 0.4 || y > 185 || slope > 0.6) continue;
      const w = R(52);
      if (w < 0.022) {
        const s = 0.8 + 0.5 * R(53), c = Math.cos(yaw), q = Math.sin(yaw);
        const ex = c * 1.6 * s, ez = -q * 1.6 * s, roll = Math.atan2(heightAt(x + ex, z + ez) - heightAt(x - ex, z - ez), 3.2 * s);
        if (Math.abs(roll) < 0.3) {
          items.trunk.push([x, y - 0.12, z, yaw, 0, s, roll]);
          for (const t of [-1.3, 0, 1.3]) box(x + c * t * s, heightAt(x + c * t * s, z - q * t * s), z - q * t * s, 0.42 * s, 0.75 * s, S_WOOD);
        }
      } else if (w < 0.05) {
        items[R(54) < 0.5 ? 'stump' : 'stump2'].push([x, y - 0.1, z, yaw, 0, 0.7 + 0.5 * R(53)]);
        box(x, y, z, 0.4, 0.45, S_WOOD);
      } else if (w < 0.42) {
        const e = 0.6, roll = Math.atan2(heightAt(x, z) - heightAt(x + Math.sin(yaw) * e, z + Math.cos(yaw) * e), e);
        items['branch' + Math.floor(R(54) * 3)].push([x, y - 0.03, z, yaw, roll, 0.8 + 0.8 * R(53)]);
      }
    }
  }
  return { items, colliders };
}

export async function createWildProps({ ground, area, clear }) {
  const { items, colliders } = placeWild(ground, area, clear), group = new THREE.Group(), materials = new Map(), sets = [];
  group.name = 'wild_props';
  const used = Object.keys(KINDS).filter((k) => items[k].length);
  const assets = [...new Set(used.map((k) => SCAN_MODELS[k].asset))];
  await Promise.all(assets.map(async (a) => {
    const m = await materialOf(a);
    if (!WOOD.test(a)) m.color.setRGB(...GREY);
    materials.set(a, m);
  }));
  const m4 = new THREE.Matrix4(), at = new THREE.Vector3(), turn = new THREE.Quaternion(), tip = new THREE.Quaternion(), size = new THREE.Vector3(), Z = new THREE.Vector3(0, 0, 1);
  for (const key of used) {
    const list = items[key], [near, far, casts] = KINDS[key], mats = new Float32Array(list.length * 16);
    list.forEach(([x, y, z, yaw, tilt, s, roll = 0], i) => {
      turn.setFromAxisAngle(UP, yaw).multiply(tip.setFromAxisAngle(RIGHT, tilt));
      if (roll) turn.multiply(tip.setFromAxisAngle(Z, roll));
      m4.compose(at.set(x, y, z), turn, size.setScalar(s)).toArray(mats, i * 16);
    });
    const lods = [key, key + '_far'].filter((k) => SCAN_MODELS[k]).map((k, l) => {
      const mesh = new THREE.InstancedMesh(geometryOf(SCAN_MODELS[k]), materials.get(SCAN_MODELS[k].asset), list.length);
      mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      mesh.frustumCulled = false;
      mesh.receiveShadow = true;
      mesh.castShadow = casts && l === 0;
      mesh.count = 0;
      mesh.name = 'wild_' + k;
      group.add(mesh);
      return mesh;
    });
    sets.push({ mats, n: list.length, near, far, lods });
  }

  let scale = 1;
  const last = new THREE.Vector3(1e9, 0, 0);
  function update(cam) {
    if (last.distanceToSquared(cam) < MOVE * MOVE) return;
    last.copy(cam);
    for (const { mats, n, near, far, lods } of sets) {
      const count = [0, 0], n2 = (near * scale) ** 2, f2 = (far * scale) ** 2;
      for (let i = 0; i < n; i++) {
        const o = i * 16, d = (mats[o + 12] - cam.x) ** 2 + (mats[o + 14] - cam.z) ** 2;
        if (d > f2) continue;
        const l = lods.length > 1 && d > n2 ? 1 : 0;
        lods[l].instanceMatrix.array.set(mats.subarray(o, o + 16), count[l]++ * 16);
      }
      lods.forEach((mesh, l) => {
        const a = mesh.instanceMatrix;
        mesh.count = count[l];
        mesh.visible = count[l] > 0;
        a.clearUpdateRanges(); a.addUpdateRange(0, Math.max(1, count[l] * 16)); a.needsUpdate = true;
      });
    }
  }
  return {
    group, colliders, update,
    placed: Object.fromEntries(used.map((k) => [k, items[k].length])),
    setQuality(name) { scale = { low: 0.45, medium: 0.7, high: 1, ultra: 1.35 }[name] || 1; last.set(1e9, 0, 0); },
    dispose() {
      for (const o of group.children) { o.geometry.dispose(); o.dispose(); }
      for (const m of materials.values()) { for (const t of [m.map, m.normalMap, m.aoMap]) t.dispose(); m.dispose(); }
    },
  };
}
