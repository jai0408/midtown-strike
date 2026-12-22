// Modelled street-level shop fronts: boxed signs, window frames, doors, sills, piers, awnings, lanterns and window
// surrounds, laid over the painted panels of shop_textures.js. Everything stands proud of the wall by less than a
// player's radius (awnings are above head height), so the building's box collider still fits.
import { C, mulC } from './geo.js';
import { SHOP_COLS, SHOP_ROWS, SHOP_DOORS, SHOP_SHUTTERED, SHOP_LAYOUT } from './shop_textures.js';

const STEEL = C('#23262b'), STEEL_LIGHT = C('#4b5057'), BRASS = C('#b99a5a'), STONE = C('#6d6a64'), LAMP = C('#ffdca4', 1.6);
const AWNING = [['#1f4a3a', '#e6e0d0'], ['#7a1f28', '#e9e2d2'], ['#1d2f55', '#d9dde4'], ['#3a3a3d', '#3a3a3d'], ['#8a5a1c', '#efe6d0'], ['#20262c', '#20262c']]
  .map((pair) => pair.map((h) => C(h)));
const FRONT = 1, TOP = 2, BOTTOM = 4, ENDS = 8;

/** Local frame of a wall: s runs left to right as seen from the street, o is the distance out from the wall. */
export function wallFrame(ax, az, bx, bz) {
  const length = Math.hypot(ax - bx, az - bz), sx = (ax - bx) / length, sz = (az - bz) / length;
  return { length, at: (s, y, o) => [bx + sx * s - sz * o, y, bz + sz * s + sx * o] };
}

/** Box standing on the wall from o = 0 (or o0) to o1. */
function wallBox(G, f, s0, s1, y0, y1, o1, col, { faces = FRONT | TOP | BOTTOM | ENDS, o0 = 0, top = col, uv = null } = {}) {
  const P = f.at;
  if (faces & FRONT) G.quad(P(s0, y0, o1), P(s1, y0, o1), P(s1, y1, o1), P(s0, y1, o1), col, uv);
  if (faces & TOP) G.quad(P(s0, y1, o1), P(s1, y1, o1), P(s1, y1, o0), P(s0, y1, o0), top);
  if (faces & BOTTOM) G.quad(P(s0, y0, o0), P(s1, y0, o0), P(s1, y0, o1), P(s0, y0, o1), mulC(col, 0.6));
  if (faces & ENDS) {
    G.quad(P(s1, y0, o1), P(s1, y0, o0), P(s1, y1, o0), P(s1, y1, o1), col);
    G.quad(P(s0, y0, o0), P(s0, y0, o1), P(s0, y1, o1), P(s0, y1, o0), col);
  }
}

/** Texture rectangle of a shop cell: fractions of the cell, v measured from the top. */
function cellUV(cell, u0, v0, u1, v1) {
  const c = cell % SHOP_COLS, r = Math.floor(cell / SHOP_COLS);
  return [(c + u0) / SHOP_COLS, 1 - (r + v1) / SHOP_ROWS, (c + u1) / SHOP_COLS, 1 - (r + v0) / SHOP_ROWS];
}

function signBox(ctx, f, x, z, bay, cell, y0, h) {
  const L = SHOP_LAYOUT, o = 0.26, top = y0 + h * (1 - L.sign[0]), low = y0 + h * (1 - L.sign[1]);
  const s0 = bay.s0 + 0.2, s1 = bay.s1 - 0.2, inset = 0.2 / (bay.s1 - bay.s0);
  const S = ctx.B('shop', x, z), G = ctx.B('flat', x, z, 3);
  S.quad(f.at(s0, low, o), f.at(s1, low, o), f.at(s1, top, o), f.at(s0, top, o), null, cellUV(cell, inset, L.sign[0], 1 - inset, L.sign[1]));
  G.setRM(0.75, 0.2);
  wallBox(G, f, s0, s1, low, top, o, STEEL, { faces: TOP | BOTTOM | ENDS });
  wallBox(G, f, s0 - 0.03, s1 + 0.03, top, top + 0.06, o + 0.05, STEEL_LIGHT);
  wallBox(G, f, s0 - 0.03, s1 + 0.03, low - 0.05, low, o + 0.03, STEEL_LIGHT);
}

function windowFrame(G, f, bay, cell, y0, h) {
  const L = SHOP_LAYOUT, w = bay.s1 - bay.s0, yAt = (v) => y0 + h * (1 - v);
  const s0 = bay.s0 + 0.16, s1 = bay.s1 - 0.16, base = yAt(L.glass[1]), top = yAt(L.glass[0]), transom = yAt(L.transom);
  G.setRM(0.72, 0.2);
  const bar = (a, b, lo, hi, o = 0.07, col = STEEL) => wallBox(G, f, a, b, lo, hi, o, col);
  bar(s0, s1, top - 0.05, top + 0.04);
  bar(s0, s0 + 0.07, base, top); bar(s1 - 0.07, s1, base, top);
  if (SHOP_SHUTTERED.has(cell)) {
    bar(s0, s1, top - 0.34, top - 0.02, 0.2);             // roller housing
    bar(s0, s1, base - 0.02, base + 0.12, 0.1);
    return;
  }
  const door = bay.s0 + SHOP_DOORS[cell] * w, half = 0.54;
  bar(s0, s1, transom - 0.045, transom + 0.045);
  bar(s0, door - half, base, base + 0.07); bar(door + half, s1, base, base + 0.07);
  for (const s of [door - half, door + half]) bar(s - 0.045, s + 0.045, base - 0.3, top, 0.09);
  for (const [a, b] of [[s0, door - half], [door + half, s1]]) {          // panes about 1.8 m wide
    const n = Math.round((b - a) / 1.8);
    for (let k = 1; k < n; k++) { const s = a + ((b - a) * k) / n; bar(s - 0.03, s + 0.03, base, top, 0.055); }
  }
  // stall riser under the windows, the door leaf with kick plate and pull handle, a stone step
  G.setRM(0.7, 0.1);
  wallBox(G, f, s0, door - half, y0, base, 0.12, STONE, { top: mulC(STONE, 1.3) });
  wallBox(G, f, door + half, s1, y0, base, 0.12, STONE, { top: mulC(STONE, 1.3) });
  wallBox(G, f, door - half, door + half, y0, y0 + 0.07, 0.24, mulC(STONE, 1.25));
  G.setRM(0.6, 0.35);
  bar(door - half, door + half, y0 + 0.07, y0 + 0.36, 0.05, STEEL_LIGHT);
  bar(door - half + 0.045, door - half + 0.11, y0 + 0.36, transom, 0.06); bar(door + half - 0.11, door + half - 0.045, y0 + 0.36, transom, 0.06);
  wallBox(G, f, door + half - 0.24, door + half - 0.2, y0 + 0.85, y0 + 1.5, 0.13, BRASS, { o0: 0.09 });
}

function awning(ctx, f, x, z, bay, y, pick) {
  const G = ctx.B('flat', x, z, 3), [a, b] = AWNING[pick % AWNING.length];
  const s0 = bay.s0 + 0.25, s1 = bay.s1 - 0.25, reach = 1.25, low = y - 0.62, P = f.at;
  const n = Math.max(4, Math.round((s1 - s0) / 0.42)), at = (k) => s0 + ((s1 - s0) * k) / n;
  G.setRM(0.95, 0);
  for (let k = 0; k < n; k++) {
    const col = k % 2 ? b : a, l = at(k), r = at(k + 1), under = mulC(col, 0.45), m = (l + r) / 2;
    G.quad(P(l, low, reach), P(r, low, reach), P(r, y, 0.02), P(l, y, 0.02), col);
    G.quad(P(r, low, reach), P(l, low, reach), P(l, y, 0.02), P(r, y, 0.02), under);
    G.quad(P(l, low - 0.17, reach), P(r, low - 0.17, reach), P(r, low, reach), P(l, low, reach), col);
    G.quad(P(r, low - 0.17, reach), P(l, low - 0.17, reach), P(l, low, reach), P(r, low, reach), under);
    G.tri(P(l, low - 0.17, reach), P(m, low - 0.25, reach), P(r, low - 0.17, reach), col);
  }
  for (const s of [s0, s1]) {
    const t = [P(s, low, reach), P(s, y, 0.02), P(s, low, 0.02)];
    G.tri(t[0], t[1], t[2], a); G.tri(t[2], t[1], t[0], mulC(a, 0.5));
  }
}

/** Pier between two bays with a base and a capital; every other one carries a lantern. */
function pier(ctx, f, x, z, s, y0, h, col, lantern) {
  const G = ctx.B('flat', x, z, 3);
  G.setRM(0.8, 0.05);
  const light = mulC(col, 1.25);
  wallBox(G, f, s - 0.17, s + 0.17, y0, y0 + h, 0.24, col);
  wallBox(G, f, s - 0.23, s + 0.23, y0, y0 + 0.5, 0.3, light, { faces: FRONT | TOP | ENDS });
  wallBox(G, f, s - 0.23, s + 0.23, y0 + h - 0.32, y0 + h - 0.05, 0.32, light);
  wallBox(G, f, s - 0.1, s + 0.1, y0 + 0.75, y0 + h - 0.6, 0.27, light, { faces: FRONT | TOP | ENDS });
  if (!lantern) return;
  G.setRM(0.4, 0.8);
  wallBox(G, f, s - 0.09, s + 0.09, y0 + 3.02, y0 + 3.08, 0.46, STEEL, { o0: 0.27 });
  wallBox(G, f, s - 0.07, s + 0.07, y0 + 2.64, y0 + 2.68, 0.44, STEEL, { o0: 0.3 });
  wallBox(ctx.B('glow', x, z), f, s - 0.055, s + 0.055, y0 + 2.68, y0 + 3.02, 0.425, LAMP, { o0: 0.315, faces: FRONT | ENDS });
}

/**
 * Dresses one shop wall. cells: the shop picked for each bay, in wall order from A to B.
 * o: { x, z (chunk key), y0, height, pierColor, awning(k) -> palette index or -1 }
 */
export function dressShopWall(ctx, wall, cells, o) {
  const f = wallFrame(...wall), n = cells.length, w = f.length / n;
  const G = ctx.B('flat', o.x, o.z, 3), rough = G.rough, metal = G.metal;
  cells.forEach((cell, k) => {
    const bay = { s0: (n - 1 - k) * w, s1: (n - k) * w };     // bays are listed from A, s runs from B
    signBox(ctx, f, o.x, o.z, bay, cell, o.y0, o.height);
    windowFrame(G, f, bay, cell, o.y0, o.height);
    const pick = SHOP_SHUTTERED.has(cell) ? -1 : o.awning(k);
    if (pick >= 0) awning(ctx, f, o.x, o.z, bay, o.y0 + o.height * (1 - SHOP_LAYOUT.sign[1]) - 0.06, pick);
    if (k > 0) pier(ctx, f, o.x, o.z, bay.s1, o.y0, o.height, o.pierColor, k % 2 === 1);
  });
  G.setRM(rough, metal);
}

/**
 * Stone sills and lintels round the painted windows of a masonry facade, for the storeys near the street.
 * uv: { u0 (facade u at the B end) }; def: entry of FACADES.
 */
export function dressWindows(G, wall, def, uv, y0, y1, col) {
  const f = wallFrame(...wall), cw = def.tileW / def.cols, ch = def.tileH / def.rows;
  const light = mulC(col, 1.2), half = cw * (0.5 - def.mx);
  const uB = uv.u0 * def.tileW;                          // Geo.wall puts the first u at B, where s = 0
  G.setRM(0.88, 0);
  for (let c = Math.ceil(uB / cw - 0.5); ; c++) {
    const s = (c + 0.5) * cw - uB;
    if (s + half + 0.12 > f.length) break;
    if (s - half < 0.12) continue;
    for (let r = Math.ceil(y0 / ch); (r + 1) * ch < y1; r++) {
      const lo = (r + def.my * 0.6) * ch, hi = (r + 1 - def.my) * ch;
      wallBox(G, f, s - half - 0.1, s + half + 0.1, lo - 0.16, lo, 0.17, col, { faces: FRONT | TOP | BOTTOM, top: light });
      wallBox(G, f, s - half - 0.06, s + half + 0.06, hi, hi + 0.2, 0.1, col, { faces: FRONT | TOP | BOTTOM, top: light });
    }
  }
}
