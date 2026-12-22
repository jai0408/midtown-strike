// Writes the pieces of the Cedar Lodge asset that the offline light bake needs into a folder:
//   node tools/dump_lodge.mjs <dir>    -> lodge.glb, splat.png, foliage.json, lodge.json
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { LODGE_DATA as D, LODGE_GLB } from '../src/maps/lodge_asset.js';
import { FOLIAGE_MODELS } from '../src/world/foliage_asset.js';

const dir = process.argv[2];
if (!dir) throw new Error('usage: node tools/dump_lodge.mjs <dir>');
mkdirSync(dir, { recursive: true });
const b64 = (s) => Buffer.from(s.slice(s.indexOf(',') + 1), 'base64');
const T = D.terrainLayers;
writeFileSync(join(dir, 'lodge.glb'), Buffer.from(LODGE_GLB, 'base64'));
writeFileSync(join(dir, 'splat.png'), b64(T.splat));
const trees = Object.fromEntries(Object.entries(FOLIAGE_MODELS).filter(([, m]) => m.cls === 'tree').map(([k, m]) => [k, m.lod[0]]));
writeFileSync(join(dir, 'foliage.json'), JSON.stringify({ models: trees, trees: D.foliage.trees }));
writeFileSync(join(dir, 'lodge.json'), JSON.stringify({ height: D.height, colliders: D.colliders, sun: D.sun.dir, splat: { x0: T.x0, z0: T.z0, size: T.size } }));
