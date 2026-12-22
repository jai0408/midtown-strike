// Bot routes over open country: A* on a grid whose cells are tested only when a search first reaches them, so a square
// mile costs nothing to load and about 4 MB. A finer hand-placed graph (the yard's) takes over inside its own bounds.
import { F_SOLID, STEP_HEIGHT } from '../core/physics.js';

const RADIUS = 0.55, HEIGHT = 1.9, EYE = 0.9;
const MAX_STEPS = 150000;          // cells one search may open
const MARGIN = 0.92;              // keep a little off ground that is only just climbable
const GREED = 1.15;               // slightly greedy: far fewer cells, routes at most this much longer
const DX = [1, -1, 0, 0, 1, 1, -1, -1], DZ = [0, 0, 1, -1, 1, -1, 1, -1];

/**
 * @param world physics World with maxClimb set
 * @param {{x0,x1,z0,z1}} area
 * @param {{step?:number, minGround?:number, local?:{nav:object, bounds:{x0,x1,z0,z1}}}} o
 */
export function buildOpenNav(world, area, { step = 3.5, minGround = -Infinity, local = null } = {}) {
  const nx = Math.floor((area.x1 - area.x0) / step) + 1, nz = Math.floor((area.z1 - area.z0) / step) + 1, N = nx * nz;
  const ground = new Float32Array(N), state = new Uint8Array(N);     // 0 unknown, 1 free, 2 blocked
  const cost = new Float32Array(N), came = new Int32Array(N), seen = new Uint16Array(N), shut = new Uint16Array(N);
  const links = new Uint16Array(N);     // per direction: low byte = tested, high byte = walkable
  let run = 0;
  let heap = new Int32Array(4096), key = new Float32Array(4096), size = 0;
  const X = (i) => area.x0 + (i % nx) * step, Z = (i) => area.z0 + ((i / nx) | 0) * step;

  const free = (i) => {
    if (!state[i]) {
      const x = X(i), z = Z(i), y = (ground[i] = world.groundAt(x, z));
      state[i] = y >= minGround && world.slopeAt(x, z) < world.maxClimb * MARGIN && world.fits(x, world.supportAt(x, z, y, RADIUS), z, RADIUS, HEIGHT) ? 1 : 2;
    }
    return state[i] === 1;
  };
  const push = (v, k) => {
    if (size >= heap.length) {
      const h = new Int32Array(size * 2), q = new Float32Array(size * 2);
      h.set(heap); q.set(key); heap = h; key = q;
    }
    let i = size++;
    while (i) {
      const p = (i - 1) >> 1;
      if (key[p] <= k) break;
      key[i] = key[p]; heap[i] = heap[p]; i = p;
    }
    key[i] = k; heap[i] = v;
  };
  const pop = () => {
    const top = heap[0], k = key[--size], v = heap[size];
    let i = 0;
    for (;;) {
      let c = 2 * i + 1;
      if (c >= size) break;
      if (c + 1 < size && key[c + 1] < key[c]) c++;
      if (key[c] >= k) break;
      key[i] = key[c]; heap[i] = heap[c]; i = c;
    }
    key[i] = k; heap[i] = v;
    return top;
  };

  /** Can a body walk the straight line? Ground no steeper than it may climb, no deep water, nothing solid at chest height. */
  function walkable(x0, z0, x1, z1) {
    const d = Math.hypot(x1 - x0, z1 - z0), n = Math.max(1, Math.ceil(d / 1.5));
    let px = x0, py = world.groundAt(x0, z0), pz = z0;
    for (let k = 1; k <= n; k++) {
      const x = x0 + ((x1 - x0) * k) / n, z = z0 + ((z1 - z0) * k) / n, h = world.groundAt(x, z);
      if (h < minGround || world.slopeAt(x, z) > world.maxClimb * MARGIN) return false;
      if (!world.fits(x, h + STEP_HEIGHT, z, RADIUS * 0.85, HEIGHT - STEP_HEIGHT)) return false;
      if (k % 3 && k < n) continue;       // the chest-high ray follows the ground in pieces of up to 4.5 m
      if (!world.clear(px, py + EYE, pz, x, h + EYE, z, F_SOLID, false)) return false;
      px = x; py = h; pz = z;
    }
    return true;
  }

  const linked = (v, u, q) => {
    if (!(links[v] & (1 << q))) {
      const ok = walkable(X(v), Z(v), X(u), Z(u)), back = q ^ (q < 4 ? 1 : 3);    // DX / DZ: the opposite direction
      links[v] |= (1 << q) | (ok ? 256 << q : 0);
      links[u] |= (1 << back) | (ok ? 256 << back : 0);
    }
    return (links[v] & (256 << q)) !== 0;
  };

  /** Index of the closest free cell, or -1. */
  function nearest(x, z) {
    const ci = Math.round((x - area.x0) / step), cj = Math.round((z - area.z0) / step);
    // a cell that can be walked to straight away, else any free one
    let best = -1, bd = Infinity, any = -1, ad = Infinity;
    for (let r = 0; r <= 6 && best < 0 && (any < 0 || r < 3); r++) {
      for (let j = cj - r; j <= cj + r; j++) for (let i = ci - r; i <= ci + r; i++) {
        if (Math.max(Math.abs(i - ci), Math.abs(j - cj)) !== r || i < 0 || j < 0 || i >= nx || j >= nz) continue;
        const k = j * nx + i;
        if (!free(k)) continue;
        const d = Math.hypot(X(k) - x, Z(k) - z);
        if (d < ad) { ad = d; any = k; }
        if (d < bd && walkable(x, z, X(k), Z(k))) { bd = d; best = k; }
      }
    }
    return best >= 0 ? best : any;
  }

  function search(a, b) {
    if (++run > 65000) { seen.fill(0); shut.fill(0); run = 1; }
    size = 0;
    const bi = b % nx, bj = (b / nx) | 0;
    const guess = (i, j) => step * GREED * Math.hypot(i - bi, j - bj);
    cost[a] = 0; came[a] = -1; seen[a] = run;
    push(a, guess(a % nx, (a / nx) | 0));
    let steps = 0, close = a, cd = Infinity;
    while (size) {
      const v = pop();
      if (v === b) return b;
      if (shut[v] === run) continue;
      shut[v] = run;
      const vi = v % nx, vj = (v / nx) | 0, left = Math.hypot(vi - bi, vj - bj);
      if (left < cd) { cd = left; close = v; }
      if (++steps > MAX_STEPS) break;
      for (let q = 0; q < 8; q++) {
        const i = vi + DX[q], j = vj + DZ[q];
        if (i < 0 || j < 0 || i >= nx || j >= nz) continue;
        const u = j * nx + i;
        if (shut[u] === run || !free(u)) continue;
        const d = q < 4 ? step : step * Math.SQRT2, climb = Math.abs(ground[u] - ground[v]) / d;
        const t = cost[v] + d * (1 + 1.5 * climb);
        if (seen[u] === run && t >= cost[u]) continue;
        if (!linked(v, u, q)) continue;
        cost[u] = t; came[u] = v; seen[u] = run;
        push(u, t + guess(i, j));
      }
    }
    return close;       // no way through: as near as it gets
  }

  // where the yard's graph and the open grid meet: its nodes near the edge
  let doors = null;
  const gates = () => {
    if (doors) return doors;
    const b = local.bounds, E = 7, OUT = 2;      // only where a body can step straight out
    doors = local.nav.nodes.filter((n) => n.links.length && (
      (n.x - b.x0 < E && walkable(n.x, n.z, b.x0 - OUT, n.z)) || (b.x1 - n.x < E && walkable(n.x, n.z, b.x1 + OUT, n.z))
      || (n.z - b.z0 < E && walkable(n.x, n.z, n.x, b.z0 - OUT)) || (b.z1 - n.z < E && walkable(n.x, n.z, n.x, b.z1 + OUT))));
    return doors;
  };

  const within = (b, x, z) => x > b.x0 && x < b.x1 && z > b.z0 && z < b.z1;

  function findPath(x0, z0, x1, z1) {
    if (local) {
      const from = within(local.bounds, x0, z0), to = within(local.bounds, x1, z1);
      if (from && to) return local.nav.findPath(x0, z0, x1, z1);
      if (from || to) {
        // through the yard on its own graph, the rest on the grid
        const way = (g) => Math.hypot(g.x - x0, g.z - z0) + Math.hypot(g.x - x1, g.z - z1);
        for (const g of gates().slice().sort((p, q) => way(p) - way(q)).slice(0, 3)) {
          const open = from ? openPath(g.x, g.z, x1, z1) : openPath(x0, z0, g.x, g.z);
          if (!arrived) continue;
          return from ? [...local.nav.findPath(x0, z0, g.x, g.z), ...open] : [...open, ...local.nav.findPath(g.x, g.z, x1, z1)];
        }
      }
    }
    return openPath(x0, z0, x1, z1);
  }

  let arrived = false;      // did the last openPath get all the way?
  function openPath(x0, z0, x1, z1) {
    arrived = true;
    if (Math.hypot(x1 - x0, z1 - z0) < 60 && walkable(x0, z0, x1, z1)) return [{ x: x1, z: z1 }];
    const a = nearest(x0, z0), b = nearest(x1, z1);
    if (a < 0 || b < 0) { arrived = false; return [{ x: x1, z: z1 }]; }
    const end = search(a, b), raw = [];
    arrived = end === b;
    for (let c = end; c >= 0; c = came[c]) raw.push({ x: X(c), z: Z(c) });
    raw.reverse();
    if (end === b) raw.push({ x: x1, z: z1 });
    // keep only the corners: skip ahead while the straight line stays walkable
    const path = [];
    let at = { x: x0, z: z0 };
    for (let i = 0; i < raw.length;) {
      let k = i;
      while (k + 1 < raw.length && k - i < 10 && walkable(at.x, at.z, raw[k + 1].x, raw[k + 1].z)) k++;
      path.push((at = raw[k]));
      i = k + 1;
    }
    return path;
  }

  function randomNode(x, z, rMin, rMax) {
    for (let k = 0; k < 40; k++) {
      const a = Math.random() * 6.283, r = rMin + Math.random() * (rMax - rMin), px = x + Math.cos(a) * r, pz = z + Math.sin(a) * r;
      if (!within(area, px, pz)) continue;
      const c = nearest(px, pz);
      if (c >= 0) return { x: X(c), z: Z(c) };
    }
    return null;
  }

  // `nodes[nearest()]` is how the bots look up a place to stand
  const nodes = new Proxy({}, { get: (_, k) => { const i = typeof k === 'string' ? Number(k) : -1; return Number.isInteger(i) && i >= 0 && i < N ? { x: X(i), z: Z(i) } : undefined; } });
  /** Call it after colliders changed. */
  const refresh = () => { state.fill(0); links.fill(0); doors = null; };
  return { nodes, findPath, nearest, randomNode, walkable, refresh };
}
