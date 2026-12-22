// The square mile round Cedar Lodge (tools/valley/build_valley.py): ground, forest, places and the big map picture.
import { VALLEY as V } from './valley_asset.js';
import { createValleyGround } from '../world/valley_ground.js';
import { makeCanvas } from '../world/textures.js';

export const YARD = 88;                // the yard keeps its own ground up to +-YARD metres
export const PLAY = { x0: V.cx - V.play, x1: V.cx + V.play, z0: V.cz - V.play, z1: V.cz + V.play };
export const PLACES = V.places;
const LAKE_MARGIN = 1.16;
export const LAKE_RECT = { x0: V.lake[0] - V.lake[2] * LAKE_MARGIN, x1: V.lake[0] + V.lake[2] * LAKE_MARGIN, z0: V.lake[1] - V.lake[3] * LAKE_MARGIN, z1: -48 };

const inYard = (x, z) => x > -YARD && x < YARD && z > -YARD && z < YARD;

function decodeTrees(b64) {
  const bin = atob(b64), u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  return new Int16Array(u8.buffer);     // x, z (5 cm from the centre), scale (1/100), leafy
}

/** 0..1: how near the river or the lake a point is. Looked up in an 8 m grid. */
function moistureGrid() {
  const cell = 8, n = Math.ceil((2 * V.play) / cell) + 1, grid = new Float32Array(n * n);
  for (let j = 0, k = 0; j < n; j++) for (let i = 0; i < n; i++, k++) {
    const x = PLAY.x0 + i * cell, z = PLAY.z0 + j * cell;
    let d2 = 1e9;
    for (let s = 1; s < V.river.length; s++) {
      const [ax, az] = V.river[s - 1], bx = V.river[s][0] - ax, bz = V.river[s][1] - az;
      const t = Math.min(1, Math.max(0, ((x - ax) * bx + (z - az) * bz) / (bx * bx + bz * bz || 1)));
      d2 = Math.min(d2, (x - ax - bx * t) ** 2 + (z - az - bz * t) ** 2);
    }
    const lake = Math.hypot((x - V.lake[0]) / V.lake[2], (z - V.lake[1]) / V.lake[3]);
    grid[k] = Math.min(1, Math.exp(-Math.sqrt(d2) / 45) + Math.exp(-Math.max(lake - 1, 0) * 4));
  }
  const at = (v) => Math.min(n - 1, Math.max(0, Math.round(v / cell)));
  return (x, z) => grid[at(z - PLAY.z0) * n + at(x - PLAY.x0)];
}

/** The whole valley from above, with the yard's own picture pasted in: 512 px reads well in both map views. */
function drawMap(ground, water, yardMap) {
  const S = 1024, scale = (2 * V.play) / S, c = makeCanvas(S, S), g = c.getContext('2d'), img = g.createImageData(S, S);
  for (let j = 0, o = 0; j < S; j++) {
    for (let i = 0; i < S; i++, o += 4) {
      const x = PLAY.x0 + (i + 0.5) * scale, z = PLAY.z0 + (j + 0.5) * scale, y = ground.heightAt(x, z);
      const sx = ground.heightAt(x + 2, z) - y, sz = ground.heightAt(x, z + 2) - y;
      const shade = Math.max(0.45, Math.min(1.5, 1 + sx * 0.28 - sz * 0.28)) * (0.82 + y / 700);
      const [path, meadow] = ground.zoneAt(x, z), steep = Math.hypot(sx, sz) > 1.5;
      let r = 52, gr = 70, b = 42;
      if (meadow > 0.4) { r = 92; gr = 106; b = 58; }
      if (steep) { r = 104; gr = 101; b = 96; }
      if (path > 0.45) { r = 158; gr = 141; b = 108; }
      if (y < water) { r = 38; gr = 74; b = 92; }
      const line = y > 0 && Math.floor(y / 20) !== Math.floor((y + Math.max(Math.abs(sx), Math.abs(sz)) * 0.8) / 20) ? 0.8 : 1;   // contours every 20 m
      img.data[o] = r * shade * line; img.data[o + 1] = gr * shade * line; img.data[o + 2] = b * shade * line; img.data[o + 3] = 255;
    }
  }
  g.putImageData(img, 0, 0);
  const m = YARD, sx = (-m - yardMap.x0) / yardMap.scale, size = (2 * m) / yardMap.scale;
  g.filter = 'saturate(0.6) brightness(0.72)';     // the yard's picture is brighter than the forest round it
  g.drawImage(yardMap.canvas, sx, (-m - yardMap.z0) / yardMap.scale, size, size, (-m - PLAY.x0) / scale, (-m - PLAY.z0) / scale, (2 * m) / scale, (2 * m) / scale);
  g.filter = 'none';
  return { canvas: c, scale, size: S, x0: PLAY.x0, z0: PLAY.z0, radius: 85 };
}

/**
 * @param {{arrays:object, rock:object, yardGroundAt:Function, waterY:number}} o arrays = the yard terrain's scan layers
 */
export async function buildValley({ arrays, rock, litter, lichen, yardGroundAt, waterY }) {
  const ground = await createValleyGround(V, { arrays, rock, litter, lichen, hole: [-YARD, -YARD, YARD, YARD] });
  const groundAt = (x, z) => (inYard(x, z) ? yardGroundAt(x, z) : ground.heightAt(x, z));

  const trees = [], farTrees = [];
  V.trees.forEach((b64, rim) => {
    const t = decodeTrees(b64);
    for (let i = 0; i < t.length; i += 4) {
      const x = V.cx + t[i] / 20, z = V.cz + t[i + 1] / 20, s = t[i + 2] / 100, n = i >> 2;
      const y = Math.min(ground.heightAt(x - 0.5, z), ground.heightAt(x + 0.5, z), ground.heightAt(x, z - 0.5), ground.heightAt(x, z + 0.5)) - 0.12;
      if (rim) farTrees.push([x, y, z, s]);
      else trees.push([x, y, z, s, (n * 2.399) % 6.283, t[i + 3] ? (n % 3 ? 'birch' : 'maple') : (n % 10 < (y > 120 ? 3 : 7) ? 'spruce' : 'pine')]);   // pines take over higher up
    }
  });

  /** Grass density 0..1 outside the yard: thick in meadows, sparse on the forest floor and the heights. */
  const grassAt = (x, z) => {
    const y = ground.heightAt(x, z);
    if (y < waterY + 0.25) return 0;
    const [path, meadow] = ground.zoneAt(x, z);
    if (path > 0.4) return 0;
    const sx = ground.heightAt(x + 1, z) - y, sz = ground.heightAt(x, z + 1) - y;
    if (sx * sx + sz * sz > 0.45) return 0;
    return Math.max(meadow, 0.13) * (1 - path) * (y > 170 ? 0.35 : 1);
  };

  const moistAt = moistureGrid();
  /** For world/undergrowth.js: how much grows at a point, and of what sort. */
  const siteAt = (x, z, out) => {
    out.density = 0;
    if (inYard(x, z)) return;
    const y = out.y = ground.heightAt(x, z);
    if (y < waterY + 0.3) return;
    const [path, meadow] = ground.zoneAt(x, z);
    if (path > 0.35) return;
    const slope = Math.hypot(ground.heightAt(x + 1, z) - y, ground.heightAt(x, z + 1) - y);
    if (slope > 0.95) return;
    out.meadow = meadow;
    out.moist = moistAt(x, z);
    out.density = Math.min(1, (0.72 - 0.38 * meadow + 0.3 * out.moist) * (1 - path * 2) * (slope > 0.6 ? 0.5 : 1) * (y > 185 ? 0.45 : 1));
  };

  // boulders and dead wood keep off the yard, the places, the water and the trunks
  const trunks = new Set(trees.map((t) => `${Math.floor(t[0] / 2)},${Math.floor(t[2] / 2)}`));
  const clear = (x, z) => {
    if (Math.max(Math.abs(x), Math.abs(z)) < YARD + 8 || ground.heightAt(x, z) < waterY + 0.4) return false;
    if (PLACES.some((p) => Math.hypot(p.x - x, p.z - z) < (p.y > 200 ? 9 : 32))) return false;
    const i = Math.floor(x / 2), j = Math.floor(z / 2);
    for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) if (trunks.has(`${i + a},${j + b}`)) return false;
    return true;
  };

  /** The place a point belongs to, or null. */
  const placeAt = (x, z) => {
    for (const p of PLACES) if (Math.hypot(p.x - x, p.z - z) < 60) return p.name;
    return null;
  };
  const regionAt = (x, z) => {
    const y = ground.heightAt(x, z);
    return y > 170 ? 'HIGH RIDGE' : y > 80 ? 'UPPER FOREST' : 'CEDAR VALLEY';
  };

  const { x0, z0, cell, n } = V.height;
  return { span: { x0, z0, size: cell * (n - 1) }, ground, groundAt, trees, farTrees, grassAt, siteAt, clear, inYard, placeAt, regionAt, drawMap: (yardMap) => drawMap(ground, waterY, yardMap) };
}
