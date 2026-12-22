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
export async function buildValley({ arrays, rock, yardGroundAt, waterY }) {
  const ground = await createValleyGround(V, { arrays, rock, hole: [-YARD, -YARD, YARD, YARD] });
  const groundAt = (x, z) => (inYard(x, z) ? yardGroundAt(x, z) : ground.heightAt(x, z));

  const trees = [], farTrees = [];
  V.trees.forEach((b64, rim) => {
    const t = decodeTrees(b64);
    for (let i = 0; i < t.length; i += 4) {
      const x = V.cx + t[i] / 20, z = V.cz + t[i + 1] / 20, s = t[i + 2] / 100, n = i >> 2;
      const y = Math.min(ground.heightAt(x - 0.5, z), ground.heightAt(x + 0.5, z), ground.heightAt(x, z - 0.5), ground.heightAt(x, z + 0.5)) - 0.12;
      if (rim) farTrees.push([x, y, z, s]);
      else trees.push([x, y, z, s, (n * 2.399) % 6.283, t[i + 3] ? (n % 3 ? 'birch' : 'maple') : (n % 5 < 3 ? 'spruce' : 'pine')]);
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

  /** The place a point belongs to, or null. */
  const placeAt = (x, z) => {
    for (const p of PLACES) if (Math.hypot(p.x - x, p.z - z) < 60) return p.name;
    return null;
  };
  const regionAt = (x, z) => {
    const y = ground.heightAt(x, z);
    return y > 170 ? 'HIGH RIDGE' : y > 80 ? 'UPPER FOREST' : 'CEDAR VALLEY';
  };

  return { ground, groundAt, trees, farTrees, grassAt, inYard, placeAt, regionAt, drawMap: (yardMap) => drawMap(ground, waterY, yardMap) };
}
