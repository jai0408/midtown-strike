// Painted shop interiors seen through the storefront glass. One atlas: the top half holds the back wall of every shop,
// the bottom half (transparent) what stands just behind the glass. facade_shader.js traces a room box and samples it on
// High/Ultra; shop_textures.js paints the same pictures flat into the window for Medium/Low.
import { RNG } from '../core/util.js';
import { makeCanvas } from './textures.js';

export const INTERIOR_CELL = { w: 512, h: 204 };

const PACK = ['#c9472f', '#e0a63a', '#3f7d4e', '#2f6a9c', '#e7dfcf', '#7c3f63', '#d9722e', '#4a5a66', '#b9c9b2', '#8c2f2a'];
const BOOKS = ['#6b2a26', '#2c4a5e', '#8a6a34', '#33513d', '#4d3a5a', '#a38a63', '#1f2a38', '#96432f'];
const BOTTLES = ['#dfe8ea', '#9fc3c9', '#e4c9a0', '#7fa58a', '#d88f7a', '#f0ece0'];

const rect = (g, col, x, y, w, h, a = 1) => { g.globalAlpha = a; g.fillStyle = col; g.fillRect(x, y, w, h); g.globalAlpha = 1; };

function backdrop(g, w, h, wall, trim) {
  const gr = g.createLinearGradient(0, 0, 0, h);
  gr.addColorStop(0, wall[0]); gr.addColorStop(1, wall[1]);
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
  rect(g, trim, 0, h - 9, w, 9);
}

/** Soft light on the wall below a ceiling lamp. */
function wash(g, x, y, r, col, a) {
  const gr = g.createRadialGradient(x, y, 1, x, y, r);
  gr.addColorStop(0, col); gr.addColorStop(1, 'rgba(0,0,0,0)');
  g.globalCompositeOperation = 'lighter'; g.globalAlpha = a; g.fillStyle = gr; g.fillRect(x - r, y - r, r * 2, r * 2);
  g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
}

function shelfUnit(g, rng, x, y, w, h, rows, cols, item, frame = '#3a2c20') {
  rect(g, frame, x, y, w, h);
  rect(g, '#0d0b0a', x + 3, y + 3, w - 6, h - 6, 0.72);
  const rh = (h - 6) / rows;
  for (let r = 0; r < rows; r++) {
    const base = y + 3 + (r + 1) * rh - 3;
    for (let px = x + 5; px < x + w - 8;) {
      const iw = item[0] + rng.next() * item[1], ih = rh * (0.5 + rng.next() * 0.34), col = rng.pick(cols);
      rect(g, col, px, base - ih, iw, ih, 0.95);
      rect(g, '#fff', px, base - ih, Math.max(1, iw * 0.22), ih, 0.14);
      if (iw > 7) rect(g, '#f4efe4', px + iw * 0.2, base - ih * 0.62, iw * 0.6, ih * 0.24, 0.6);
      px += iw + (rng.chance(0.08) ? 9 : 0.8);
    }
    rect(g, frame, x, base, w, 3);
    rect(g, '#ffe9c4', x + 3, base + 3, w - 6, 1.2, 0.35);
  }
}

function counter(g, x, w, h, top, front, tall = 58) {
  rect(g, front, x, h - tall, w, tall);
  for (let k = x + 14; k < x + w - 4; k += 26) rect(g, '#000', k, h - tall + 9, 1.5, tall - 14, 0.35);
  rect(g, top, x - 4, h - tall - 5, w + 8, 7);
  rect(g, '#15171a', x + w * 0.72, h - tall - 22, 20, 17);
  rect(g, '#7fd0e8', x + w * 0.72 + 2, h - tall - 20, 16, 11, 0.85);
}

function menuBoards(g, rng, x, y, n) {
  for (let i = 0; i < n; i++) {
    const bx = x + i * 78;
    rect(g, '#141210', bx, y, 72, 42);
    rect(g, rng.pick(['#e8b04a', '#d9522e', '#efe4c8']), bx + 5, y + 5, 36, 5);
    for (let k = 0; k < 5; k++) { rect(g, '#efe8d8', bx + 5, y + 14 + k * 5, 22 + rng.next() * 18, 1.8, 0.8); rect(g, '#e8b04a', bx + 58, y + 14 + k * 5, 9, 1.8, 0.8); }
  }
}

function pendants(g, w, n, col) {
  for (let i = 0; i < n; i++) {
    const x = w * (i + 0.5) / n;
    rect(g, '#0c0c0c', x - 0.7, 0, 1.4, 26);
    g.fillStyle = '#1c1b1a'; g.beginPath(); g.moveTo(x - 11, 36); g.lineTo(x + 11, 36); g.lineTo(x + 4, 25); g.lineTo(x - 4, 25); g.fill();
    rect(g, '#fff3d6', x - 9, 35, 18, 3);
    wash(g, x, 44, 74, col, 0.5);
  }
}

function plant(g, rng, x, h, s) {
  rect(g, '#6d4b36', x - 8 * s, h - 17 * s, 16 * s, 17 * s);
  for (let k = 0; k < 26; k++) {
    const a = -Math.PI * (0.1 + 0.8 * rng.next()), l = (22 + rng.next() * 26) * s;
    g.strokeStyle = rng.pick(['#2f5a34', '#3f7440', '#24472b', '#5b8a4a']); g.lineWidth = 3.2 * s;
    g.beginPath(); g.moveTo(x, h - 16 * s); g.quadraticCurveTo(x + Math.cos(a) * l * 0.5, h - 26 * s + Math.sin(a) * l, x + Math.cos(a) * l, h - 16 * s + Math.sin(a) * l * 0.8); g.stroke();
  }
}

function stoolsAndTables(g, rng, w, h, n) {
  for (let i = 0; i < n; i++) {
    const x = w * (i + 0.5) / n + rng.range(-8, 8);
    rect(g, '#8a5f3a', x - 24, h - 48, 48, 4); rect(g, '#16171a', x - 1.8, h - 44, 3.6, 42); rect(g, '#16171a', x - 13, h - 4, 26, 4);
    for (const s of [-1, 1]) { rect(g, '#2a2522', x + s * 34 - 8, h - 31, 16, 4); rect(g, '#16171a', x + s * 34 - 7, h - 27, 2.4, 27); rect(g, '#16171a', x + s * 34 + 5, h - 27, 2.4, 27); rect(g, '#2a2522', x + s * 41 - 1.5, h - 56, 3, 27); }
    rect(g, '#f3efe6', x - 9, h - 54, 6, 6); rect(g, '#c9472f', x + 6, h - 57, 4, 9);
  }
}

function crates(g, rng, w, h, cols) {
  for (let x = 14; x < w - 50; x += 62 + rng.next() * 46) {
    rect(g, '#7a5836', x, h - 26, 46, 26); rect(g, '#4d3520', x, h - 14, 46, 2); rect(g, '#4d3520', x, h - 26, 46, 2);
    for (let k = 0; k < 16; k++) { g.fillStyle = rng.pick(cols); g.beginPath(); g.arc(x + 4 + rng.next() * 38, h - 28 - rng.next() * 7, 4, 0, 7); g.fill(); }
  }
}

function clothesRails(g, rng, w, h, cols) {
  for (let i = 0; i < 3; i++) {
    const x = w * (i + 0.5) / 3 - 58;
    rect(g, '#2b2d31', x, h - 92, 116, 2.5); rect(g, '#2b2d31', x + 4, h - 92, 2.5, 90); rect(g, '#2b2d31', x + 110, h - 92, 2.5, 90);
    for (let k = 0; k < 11; k++) {
      const cx = x + 13 + k * 9, l = 46 + rng.next() * 16;
      g.fillStyle = rng.pick(cols); g.beginPath(); g.moveTo(cx - 2, h - 88); g.lineTo(cx + 6, h - 84); g.lineTo(cx + 7, h - 88 + l); g.lineTo(cx - 3, h - 88 + l); g.fill();
      rect(g, '#000', cx + 5, h - 84, 1.5, l - 4, 0.3);
    }
  }
}

/** Light falls off towards the floor and the corners; takes the drawn look off the flat colours. */
function shade(g, w, h) {
  g.globalCompositeOperation = 'source-atop';
  const down = g.createLinearGradient(0, 0, 0, h);
  down.addColorStop(0, 'rgba(14,9,5,0.10)'); down.addColorStop(0.45, 'rgba(14,9,5,0.16)'); down.addColorStop(1, 'rgba(8,6,5,0.62)');
  g.fillStyle = down; g.fillRect(0, 0, w, h);
  const across = g.createLinearGradient(0, 0, w, 0);
  across.addColorStop(0, 'rgba(6,5,5,0.5)'); across.addColorStop(0.14, 'rgba(6,5,5,0)'); across.addColorStop(0.86, 'rgba(6,5,5,0)'); across.addColorStop(1, 'rgba(6,5,5,0.5)');
  g.fillStyle = across; g.fillRect(0, 0, w, h);
  g.globalCompositeOperation = 'source-over';
}

// ---- the twelve shops, in the order of SHOP_NAMES in shop_textures.js ------------------------------------------
const WARM = '#ffb765', COOL = '#bcdcff';
const eatery = (wall, front) => ({
  back(g, w, h, rng) {
    backdrop(g, w, h, wall, '#1c1512');
    for (let y = 60; y < h - 62; y += 9) for (let x = (y / 9 % 2) * 9; x < w; x += 18) rect(g, rng.chance(0.5) ? '#fff' : '#000', x + 0.5, y + 0.5, 17, 8, 0.05);
    menuBoards(g, rng, 96, 14, 4);
    shelfUnit(g, rng, 10, 58, 78, 82, 3, BOTTLES, [5, 4]);
    shelfUnit(g, rng, w - 92, 58, 80, 82, 3, PACK, [6, 6]);
    counter(g, 70, w - 140, h, '#c9b48c', front);
    pendants(g, w, 5, WARM);
  },
  front(g, w, h, rng) { stoolsAndTables(g, rng, w, h, 3); },
});
const shelves = (wall, cols, item, light, display) => ({
  back(g, w, h, rng) {
    backdrop(g, w, h, wall, '#17171a');
    for (let i = 0; i < 5; i++) shelfUnit(g, rng, 6 + i * 101, 22, 96, h - 30, 5, cols, item);
    counter(g, w * 0.62, 130, h, '#8b6c48', '#33241a', 54);
    for (let i = 0; i < 5; i++) wash(g, 54 + i * 101, 18, 92, light, 0.5);
  },
  front: display,
});
const lobby = (panel, brass) => ({
  back(g, w, h, rng) {
    backdrop(g, w, h, panel, '#120e0b');
    for (let x = 6; x < w; x += 50) { rect(g, '#000', x, 14, 44, h - 30, 0.2); rect(g, brass, x, 14, 44, 1.4, 0.55); rect(g, brass, x, 14, 1.4, h - 30, 0.4); }
    rect(g, '#ece4d2', w / 2 - 58, 34, 116, 46); rect(g, brass, w / 2 - 60, 32, 120, 50, 0.35);
    counter(g, w * 0.26, w * 0.48, h, '#d8cfbd', '#4a2f20', 62);
    plant(g, rng, 34, h, 1.3); plant(g, rng, w - 34, h, 1.3);
    for (const x of [0.12, 0.34, 0.66, 0.88]) { rect(g, '#fff0cf', w * x - 4, 60, 8, 14); wash(g, w * x, 66, 66, WARM, 0.6); }
  },
  front(g, w, h, rng) {
    for (const x of [0.2, 0.74]) { rect(g, '#5a2b2a', w * x - 44, h - 44, 88, 20); rect(g, '#6f3734', w * x - 48, h - 30, 96, 24); rect(g, '#14100e', w * x - 42, h - 6, 5, 6); rect(g, '#14100e', w * x + 37, h - 6, 5, 6); }
    plant(g, rng, w * 0.47, h, 1);
  },
});
const audio = {
  back(g, w, h, rng) {
    backdrop(g, w, h, ['#232a36', '#12161d'], '#0a0c10');
    for (let i = 0; i < 9; i++) {      // guitars on the wall
      const x = 34 + i * 55, y = 70, col = rng.pick(['#a5431f', '#1f4d78', '#d8a13a', '#1a1a1c', '#8d1f26', '#e6dcc4']);
      g.fillStyle = col; g.beginPath(); g.ellipse(x, y + 30, 12, 14, 0, 0, 7); g.ellipse(x, y + 12, 9, 10, 0, 0, 7); g.fill();
      rect(g, '#5b3a22', x - 2, y - 40, 4, 50); rect(g, '#2a1a10', x - 4, y - 48, 8, 10); g.fillStyle = '#0b0b0c'; g.beginPath(); g.arc(x, y + 22, 4, 0, 7); g.fill();
      wash(g, x, 20, 46, COOL, 0.45);
    }
    for (let i = 0; i < 6; i++) { const x = 16 + i * 84; rect(g, '#0f1012', x, h - 66, 62, 64); g.fillStyle = '#2b2e33'; g.beginPath(); g.arc(x + 31, h - 28, 19, 0, 7); g.arc(x + 31, h - 55, 7, 0, 7); g.fill(); rect(g, '#46c8ff', x + 6, h - 62, 5, 2); }
  },
  front(g, w, h, rng) {
    for (const x of [0.16, 0.5, 0.84]) { rect(g, '#1a1c20', w * x - 26, h - 40, 52, 40); rect(g, '#e8eef5', w * x - 26, h - 42, 52, 3); g.strokeStyle = '#d8dde4'; g.lineWidth = 4; g.beginPath(); g.arc(w * x, h - 56, 11, Math.PI, 0); g.stroke(); rect(g, rng.pick(['#e4562c', '#f0f0f0', '#2f8fd0']), w * x - 15, h - 58, 7, 13); rect(g, '#f0f0f0', w * x + 8, h - 58, 7, 13); }
  },
};
const SHUT = { back(g, w, h) { rect(g, '#0b0c0e', 0, 0, w, h); }, front() {} };

const SHOPS = [
  shelves(['#4b4034', '#241d17'], PACK, [7, 7], WARM, (g, w, h, rng) => crates(g, rng, w, h, ['#c8402c', '#e39a2d', '#6f9a3a', '#d8c23c'])),
  eatery(['#6b3527', '#2a1712'], '#4a2620'),
  shelves(['#3f342a', '#1c1712'], BOOKS, [3, 3], WARM, (g, w, h, rng) => { for (let i = 0; i < 5; i++) shelfUnit(g, rng, 12 + i * 100, h - 46, 74, 46, 2, BOOKS, [4, 4], '#6a4a2e'); }),
  SHUT,
  eatery(['#54524c', '#25231f'], '#2d3b36'),
  audio,
  eatery(['#8a7a5e', '#3a3226'], '#5a4026'),
  shelves(['#444a52', '#20242a'], PACK, [9, 5], COOL, (g, w, h, rng) => clothesRails(g, rng, w, h, ['#7a2f35', '#2e4256', '#4b4a45', '#8b7a58'])),
  eatery(['#7a8a8c', '#2d3639'], '#5d2a25'),
  SHUT,
  lobby(['#5a3a26', '#26170f'], '#d9b36a'),
  lobby(['#5e1f24', '#250c0f'], '#e0b860'),
];

let cached = null;
/** The atlas canvas (cols x rows*2 cells), painted once. */
export function shopInteriorCanvas(cols, rows) {
  if (cached) return cached;
  const { w, h } = INTERIOR_CELL, c = makeCanvas(cols * w, rows * 2 * h), g = c.getContext('2d');
  SHOPS.forEach((shop, i) => {
    const x = (i % cols) * w, y = Math.floor(i / cols) * h;
    [[shop.back, y], [shop.front, y + rows * h]].forEach(([paint, top], k) => {
      const cell = makeCanvas(w, h), cg = cell.getContext('2d');
      paint(cg, w, h, new RNG(500 + i * 7 + k));
      shade(cg, w, h);
      // filter the finished cell once: a filter left on while painting is applied to every stroke,
      // which stalls the GPU long enough to lose the WebGL context
      g.save();
      g.beginPath(); g.rect(x, top, w, h); g.clip();
      g.filter = 'saturate(0.72) blur(0.7px)';
      g.drawImage(cell, x, top);
      g.restore();
    });
  });
  cached = c;
  return c;
}

/** Paints shop i flat (back wall, then the window display) into a rectangle of another canvas. */
export function drawShopInterior(g, i, cols, rows, x, y, w, h) {
  const c = shopInteriorCanvas(cols, rows), W = INTERIOR_CELL.w, H = INTERIOR_CELL.h;
  const sx = (i % cols) * W, sy = Math.floor(i / cols) * H;
  g.drawImage(c, sx, sy, W, H, x, y, w, h);
  g.drawImage(c, sx, sy + rows * H, W, H, x, y, w, h);
}
