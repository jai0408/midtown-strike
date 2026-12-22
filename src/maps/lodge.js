// Cedar Lodge: the Blender-built scenery (lodge_asset.js), foliage, a lake,
// physics colliders and a grid nav, packaged as a map object (docs/MAP_CONTRACT.md).
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { LODGE_GLB, LODGE_DATA as D } from './lodge_asset.js';
import { GROUND_LAYERS } from './lodge_ground_asset.js';
import { LODGE_LIGHT } from './lodge_light_asset.js';
import { createFleet } from '../world/vehicle_fleet.js';
import { vehicleMaterial } from '../world/vehicle_material.js';
import { buildScanProps } from '../world/scan_props.js';
import { WILD } from '../world/wild_asset.js';
import { createHillShade } from '../world/hill_shade.js';
import { createUndergrowth } from '../world/undergrowth.js';
import { createWildProps } from '../world/wild_props.js';
import { createLightVolume } from '../world/light_volume.js';
import { buildFoliage } from '../world/foliage.js';
import { createWater } from '../world/water.js';
import { smoothPaint } from '../world/paint.js';
import { scatterPlants, scatterStones } from './lodge_scatter.js';
import { buildGridNav } from '../world/gridnav.js';
import { applyTerrainSplat, setTerrainDetail, testTerrainLayers } from '../world/terrain.js';
import { MOUNTAIN_ROCK } from './lodge_mountain_asset.js';
import { loadMap } from '../world/mountain.js';
import { buildValley, LAKE_RECT, PLACES, PLAY } from './lodge_valley.js';
import { buildOpenNav } from '../world/open_nav.js';
import { World } from '../core/physics.js';
import { getMaxAnisotropy, makeCanvas } from '../world/textures.js';
import { createKoiPond } from '../world/pond.js';
import { POND, inPond, pondDrop } from '../world/pond_shape.js';
import { buildSchoolBuses } from '../world/school_bus.js';
import { createPhoenix } from '../world/phoenix.js';

const MAX_CLIMB = 0.78;       // 38 degrees
const WALL_FOOT = -7;         // only the invisible walls reach this deep
const WADE = 1.1;             // metres of water a body walks into

// let the loading screen repaint between the heavy steps
const tick = () => new Promise((r) => setTimeout(r, 0));

function decodeBase64(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out.buffer;
}

function parseGlb(buf) {
  return new Promise((resolve, reject) => {
    try { new GLTFLoader().parse(buf, '', resolve, reject); } catch (e) { reject(e); }
  });
}

/** Bilinear terrain height from the exported grid (n x n samples spanning `size` metres corner to corner). */
function makeGroundAt(h) {
  const data = new Float32Array(decodeBase64(h.data));
  const n = h.n, cell = h.size / (n - 1), inv = 1 / cell;
  return (x, z) => {
    let fx = (x - h.x0) * inv, fz = (z - h.z0) * inv;
    fx = fx < 0 ? 0 : fx > n - 1.001 ? n - 1.001 : fx;
    fz = fz < 0 ? 0 : fz > n - 1.001 ? n - 1.001 : fz;
    const i = fx | 0, j = fz | 0, u = fx - i, v = fz - j, k = j * n + i;
    return (data[k] * (1 - u) + data[k + 1] * u) * (1 - v) + (data[k + n] * (1 - u) + data[k + n + 1] * u) * v;
  };
}

/** Glass is told apart by mesh extras ({ glass: true }) or, failing that, by the material's name. */
const extras = (o) => ({ ...(o.parent && o.parent.userData), ...o.userData });

function prepareMaterial(m, glass, matName) {
  const aniso = getMaxAnisotropy();
  for (const k of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap']) {
    if (m[k]) m[k].anisotropy = aniso;
  }
  if (glass) {
    const isDark = /glass_dark/i.test(matName || m.name || '');
    m.transparent = true;
    m.depthWrite = false;
    m.roughness = 0.10;  // not lower: sharp sun glints overflow half-float targets on phones
    m.metalness = isDark ? 0.12 : 0.05;
    m.envMapIntensity = isDark ? 2.6 : 2.4;
    if (isDark) { m.color.set(0x162230); m.opacity = 0.76; }
    else if (m.opacity > 0.6) m.opacity = 0.4;
    // Architectural / automotive glass Fresnel shader (pow-free, Mali/Adreno safe)
    const minA = isDark ? '0.62' : '0.22';
    const maxA = isDark ? '0.96' : '0.92';
    m.customProgramCacheKey = () => (isDark ? 'lodge-glass-dark-v3' : 'lodge-glass-v3');
    m.onBeforeCompile = (shader) => {
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <opaque_fragment>', `
          {
            float f1 = 1.0 - clamp(dot(normal, normalize(vViewPosition)), 0.0, 1.0);
            float f2 = f1 * f1;
            float fresnel = 0.04 + 0.96 * f2 * f2;
            outgoingLight += reflectedLight.indirectSpecular * (fresnel * 2.2);
            diffuseColor.a = clamp(mix(${minA}, ${maxA}, fresnel), 0.0, 1.0);
            if (!(dot(outgoingLight, vec3(1.0)) < 20000.0)) outgoingLight = vec3(0.0);
            outgoingLight = clamp(outgoingLight, 0.0, 24.0);
          }
          #include <opaque_fragment>`);
    };
  } else {
    const name = (matName || m.name || '').toLowerCase();
    if (name.includes('carpaint')) {
      // Smooth metallic automotive clearcoat finish for Lodge vehicles
      m.roughness = 0.24;
      m.metalness = 0.28;
      m.envMapIntensity = 1.65;
      m.customProgramCacheKey = () => 'lodge-carpaint-v1';
      m.onBeforeCompile = (shader) => {
        shader.fragmentShader = shader.fragmentShader
          .replace('#include <opaque_fragment>', `
            {
              float f1 = 1.0 - clamp(dot(normal, normalize(vViewPosition)), 0.0, 1.0);
              float f2 = f1 * f1;
              float fres = f2 * f2;
              outgoingLight += reflectedLight.indirectSpecular * (fres * 0.85);
            }
            #include <opaque_fragment>`);
      };
    } else if (name.includes('carchrome')) {
      m.roughness = 0.22;
      m.metalness = 0.90;
      m.envMapIntensity = 2.0;
    } else if (name.includes('cartrim')) {
      m.roughness = 0.78;
      m.metalness = 0.06;
      m.envMapIntensity = 0.9;
    } else if (name.includes('metal')) {
      m.envMapIntensity = 2.2;
      m.roughness = Math.min(Math.max(m.roughness, 0.22), 0.35);   // >= 0.22: see the glass note above
      m.metalness = Math.max(m.metalness, 0.85);
    } else if (name.includes('shingle')) {
      m.envMapIntensity = 1.3;
      m.roughness = 0.75;
    } else if (name.includes('log') || name.includes('planks')) {
      m.envMapIntensity = 1.15;
      m.roughness = 0.82;
    } else if (name.includes('stone') || name.includes('rock')) {
      m.envMapIntensity = 0.9;
    } else if (name.includes('paint')) {
      m.envMapIntensity = 1.3;
      smoothPaint(m, 0.85);
      m.normalScale.multiplyScalar(0.4);   // the grunge normals read as camouflage too
    } else if (name.includes('glow')) {
      m.emissiveIntensity = 2.8;
    } else {
      m.envMapIntensity = 1.05;
    }
  }
}

const MIRROR_SIZE = { low: 256, medium: 512, high: 1024, ultra: 1024 };

async function loadMinimap(mm) {
  const S = 512;
  const c = makeCanvas(S, S), g = c.getContext('2d');
  g.fillStyle = '#20301c';
  g.fillRect(0, 0, S, S);
  try {
    const img = new Image();
    img.src = 'data:image/png;base64,' + mm.png;
    await img.decode();
    g.drawImage(img, 0, 0, S, S);
  } catch (e) { console.warn('lodge minimap failed', e); }
  return { canvas: c, scale: mm.size / S, size: S, x0: mm.x0, z0: mm.z0, radius: 48 };
}

export async function buildLodge(onProgress = () => {}) {
  onProgress(0.03);
  await tick();

  // -- scenery ---------------------------------------------------------------
  const gltf = await parseGlb(decodeBase64(LODGE_GLB));
  onProgress(0.4);
  await tick();
  const scene = gltf.scene;
  // the exported backdrop round the yard: the valley ground replaces it
  const old = [];
  scene.traverse((o) => { if (o.isMesh && /^(ground|mountain)$/.test(o.material.name)) old.push(o); });
  for (const o of old) { o.removeFromParent(); o.geometry.dispose(); o.material.dispose(); }
  const casters = [];   // [mesh, wants to cast]
  scene.traverse((o) => {
    if (!o.isMesh) return;
    const ex = extras(o);
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    const glass = !!ex.glass || mats.some((m) => /glass/i.test(m.name || ''));
    for (const m of mats) prepareMaterial(m, glass, m.name || o.name);
    o.receiveShadow = !glass;
    casters.push([o, !glass && ex.castShadow !== false]);
  });
  // terrain: splat layers over the baked colour (falls back to the GLB material as is)
  let layers = D.terrainLayers && { ...D.terrainLayers, layers: GROUND_LAYERS };
  if (!layers && __DEV__ && /splat/.test(location.hash)) layers = testTerrainLayers();
  if (layers) {
    const mats = [];
    scene.traverse((o) => { if (o.isMesh && o.material && o.material.name === 'terrain') mats.push(o.material); });
    try { for (const m of new Set(mats)) await applyTerrainSplat(m, layers); } catch (e) { console.warn('terrain splat failed', e); }
  }
  let scans = null;
  scene.traverse((o) => { if (o.isMesh && o.material.userData.scans) scans = o.material.userData.scans; });
  const rock = await loadMap(MOUNTAIN_ROCK, true, THREE.RepeatWrapping);
  const rawGroundAt = makeGroundAt(D.height);
  const [litter, lichen] = await Promise.all([loadMap(WILD.leaves, true, THREE.RepeatWrapping), loadMap(WILD.lichen, true, THREE.RepeatWrapping)]);
  const valley = await buildValley({ arrays: scans, rock, litter, lichen, yardGroundAt: rawGroundAt, waterY: D.water.y });
  // the baked terrain colour is oversaturated under the strong sun
  scene.traverse((o) => {
    if (o.isMesh && o.material && o.material.name === 'terrain') {
      // (the pond hole is cut in the splat shader itself, src/world/terrain.js: patching
      // the shader a second time here redeclared vWPos and the terrain failed to compile)
      o.material.color.set(0xe2e2da);
      o.material.aoMapIntensity = 1.0;
    }
  });
  // static: skip the per-frame matrix updates
  scene.updateMatrixWorld(true);
  scene.traverse((o) => { o.matrixAutoUpdate = false; });

  // -- physics ---------------------------------------------------------------
  // the koi pond basin is dug into the ground (shape shared via world/pond_shape.js)
  const groundAt = (x, z) => valley.groundAt(x, z) - pondDrop(x, z);
  const half = Math.max(-PLAY.x0, PLAY.x1, -PLAY.z0, PLAY.z1) + 4;
  const world = new World(half, 8);
  world.groundAt = groundAt;
  world.rough = true;   // terrain dips below 0 at the creek and the shore
  world.roof = valley.ground.top + 1;
  world.maxClimb = MAX_CLIMB;
  world.gentle = D.bounds;            // the pond and the creek banks of the yard stay climbable
  world.wade = D.water.y - WADE;
  world.limits = PLAY;
  // the exported data ends with invisible walls: round the yard and along its shore. Free roam lifts them.
  const walls = [];
  for (const c of D.colliders) {
    const i = world.addBox(c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7]);
    if (c[1] <= WALL_FOOT) walls.push([i, c[6]]);
  }
  onProgress(0.55);
  await tick();

  // -- foliage ---------------------------------------------------------------
  // nothing grows in the pond: drop trees and bushes inside its rim (grass via the exclude test)
  const dry = (list) => (list || []).filter((t) => !inPond(t[0], t[2], -0.6));
  const extra = scatterPlants(D, groundAt, world);   // reeds, lupine, ferns, maples ... (fixed seed)
  const near = (list) => list.filter((t) => valley.inYard(t[0], t[2]));
  const plants = {
    ...D.foliage, farTrees: valley.farTrees,
    trees: near(dry(D.foliage.trees)).concat(extra.trees, valley.trees),
    bushes: near(dry(D.foliage.bushes)).concat(extra.bushes).filter((b) => b[5] !== 'rock'),
  };
  // the small mossy rocks are scans too: [x, y, z, scale, yaw, kind] -> a scan placement
  const smallRocks = near(dry(D.foliage.bushes)).concat(extra.bushes).filter((b) => b[5] === 'rock')
    .map(([x, y, z, s, yaw], i) => [`rock${i % 6}`, x, y - 0.08 * s, z, yaw, 0.42 * s]);
  const foliage = await buildFoliage({ foliage: plants, heightAt: groundAt, quality: 'medium', grassAt: valley.grassAt, exclude: (x, z) => inPond(x, z, -0.4) });
  for (const c of foliage.colliders) world.addBox(c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7]);
  const wild = await createWildProps({ ground: valley.ground, area: PLAY, clear: valley.clear });
  for (const c of wild.colliders) world.addBox(...c);
  const under = await createUndergrowth({ site: valley.siteAt });
  // foliage reacts to sun / hemi like everything else (no extra self-lit glow). Its colours come
  // from the foliage textures: don't recolour here, the bark and leaf materials are shared by
  // every tree kind, so tinting by mesh name changed other trees too.
  foliage.group.traverse((o) => {
    const m = o.material;
    if (m && m.userData && m.userData.uniforms && m.userData.uniforms.uSelfLit) m.userData.uniforms.uSelfLit.value = 0;
    if (!o.isMesh) return;
    if (/_bark$/.test(o.name)) m.color.setRGB(1.75, 1.6, 1.45);   // shared by all trees
  });

  // -- school buses & koi pond ----------------------------------------------
  // Two American School Buses positioned between the lodges
  const buses = buildSchoolBuses(groundAt, world);

  // Natural uneven Koi Pond left side of the south yard lodge (~8m diameter, 5ft deep, 10 colorful Koi fish)
  const pond = createKoiPond({ x: POND.x, z: POND.z, groundAt, world });

  // Mythical Phoenix Bird soaring across the skies above the lodge and lake
  const phoenix = createPhoenix();

  world.finalize();
  onProgress(0.75);
  await tick();

  // -- nav -------------------------------------------------------------------
  const b = D.bounds;
  const yardNav = buildGridNav(world, { x0: b.x0 + 2, x1: b.x1 - 2, z0: b.z0 + 2, z1: b.z1 - 2 }, {
    step: 3.5, extra: D.hotspots, minGround: D.water.y + 0.2,
  });
  const nav = buildOpenNav(world, PLAY, { minGround: D.water.y + 0.1, local: { nav: yardNav, bounds: b } });
  onProgress(0.88);
  await tick();

  // -- water, minimap --------------------------------------------------------
  const water = createWater({ y: D.water.y, ...LAKE_RECT }, groundAt, D.sun && D.sun.dir);
  const minimap = await loadMinimap(D.minimap);
  const minimapWide = valley.drawMap(minimap);

  const props = await buildScanProps([...(D.props || []), ...smallRocks, ...scatterStones(D, groundAt)]);
  props.group.traverse((o) => { if (o.isMesh) casters.push([o, !/pebble/.test(o.name)]); });

  const vehMat = vehicleMaterial();
  const fleet = createFleet((D.fleet || []).map(([kind, x, y, z, yaw, tint]) => {
    const c = new THREE.Color(tint).toArray();
    return { kind, x, y, z, yaw, tint: c, tint2: c };
  }), vehMat);
  fleet.group.traverse((o) => { if (o.isMesh) casters.push([o, true]); });

  const group = new THREE.Group();
  group.name = 'lodge';
  group.add(scene, valley.ground.mesh, props.group, fleet.group, foliage.group, wild.group, under.group, water.mesh, pond.group, buses.group, phoenix.group);
  const hill = createHillShade({ heightAt: valley.groundAt, ...valley.span, sunDir: new THREE.Vector3(...D.sun.dir).normalize() });
  const light = await createLightVolume(LODGE_LIGHT, hill);   // baked bounced light
  light.apply(group);

  // the lodge interior gets almost no sky light: a few warm point lights, no shadows.
  // They are only switched on near the lodge (every lit pixel pays for each light).
  const inside = [[-5, 2.3, 0, 18], [4.5, 2.3, -1.5, 18], [0, 2.4, 2.4, 12]].map(([x, y, z, i]) => {
    const l = new THREE.PointLight(0xffb36b, i, 10, 2);
    l.position.set(x, y, z);
    l.visible = false;
    group.add(l);
    return l;
  });
  let lit = false;
  const setInterior = (on) => { lit = on; for (const l of inside) l.visible = on; };
  onProgress(1);

  // smallest zone containing the point (including Koi Pond and School Buses)
  const allZones = [
    { name: 'KOI POND', x0: -23.5, z0: 15.5, x1: -13.5, z1: 24.5 },
    { name: 'SCHOOL BUSES', x0: -28.0, z0: 25.0, x1: -12.0, z1: 42.0 },
    ...D.zones,
  ];
  const zones = allZones.map((z) => ({ ...z, area: (z.x1 - z.x0) * (z.z1 - z.z0) }));
  const zoneName = (x, z) => {
    let best = null;
    for (const q of zones) if (x >= q.x0 && x <= q.x1 && z >= q.z0 && z <= q.z1 && (!best || q.area < best.area)) best = q;
    if (best) return best.name;
    if (valley.inYard(x, z)) return z < D.water.z1 ? 'LAKESHORE' : D.name;
    return valley.placeAt(x, z) || valley.regionAt(x, z);
  };

  return {
    id: 'lodge',
    name: D.name,
    deploy: 'DEPLOYING TO CEDAR LODGE',
    group, world, nav, light,
    ctx: { emitters: [], stations: [], buildings: [], parks: [] },
    wild, hill,
    setInterior,
    /** true: the whole valley is open; false: the invisible walls hold everyone in the yard. */
    setRoam(on) {
      for (const [i, flags] of walls) world.setFlags(i, on ? 0 : flags);
      nav.refresh();
    },
    update(dt, camPos, drawScale = 1, camera = null) {
      const d = Math.hypot(camPos.x, camPos.z);
      if (!lit && d < 30) setInterior(true); else if (lit && d > 36) setInterior(false);
      valley.ground.update(camPos, camera);
      under.update(camPos);
      wild.update(camPos);
      foliage.update(dt, camPos, drawScale);   // no camera: trees behind the player still cast shadows
      fleet.update(camPos, drawScale);
      water.update(dt);
      pond.update(dt);
      phoenix.update(dt);
    },
    /** After the atmosphere and quality are set: the lake photographs what it mirrors. */
    captureReflections(renderer, scene3, quality) {
      const from = new THREE.Vector3(0, D.water.y + 3, -75);
      valley.ground.update(from);
      foliage.update(0, from, 1);
      wild.update(from);
      fleet.update(from, 1);
      water.capture(renderer, scene3, from, MIRROR_SIZE[quality] || 256);
    },
    /** Where the player stands: grass and shrubs part around it (foliage.setFocus when present). */
    setFocus(x, y, z) { if (foliage.setFocus) foliage.setFocus(x, y, z); },
    half,
    places: PLACES,
    bounds: D.bounds,
    groundAt,
    zoneName,
    subName: (x, z) => (zoneName(x, z) === D.name ? '' : D.name),
    minimap,
    minimapWide,
    atmosphere: { preset: 'lodge', sunDir: D.sun && D.sun.dir },
    staticShadow: { radius: 125, follow: 45, home: 82, prepare(on, x, z, reach) { foliage.fillForStaticShadow(on, x, z, reach); fleet.fillForStaticShadow(on); } },
    photoBox: PLAY,        // where the camera drone may fly, and its ceiling
    photoMaxY: 420,
    // menu background: a slow orbit round the lodge
    flyover(t, cam) {
      const a = t * 0.05 + 0.4;
      cam.position.set(Math.sin(a) * 62, 14 + Math.sin(t * 0.11) * 4, Math.cos(a) * 70 + 4);
      cam.lookAt(0, 3, 0);
    },
    warmCam: [[0, 18, 70], [0, 2, 0]],
    setQuality(name) {
      const on = name !== 'low';
      for (const [m, wants] of casters) m.castShadow = on && wants;
      foliage.setQuality(name);
      under.setQuality(name);
      wild.setQuality(name);
      valley.ground.setQuality(name);
      light.setEnabled(on);
      setTerrainDetail(name === 'high' || name === 'ultra');
    },
    dispose() { rock.dispose(); litter.dispose(); lichen.dispose(); wild.dispose(); under.dispose(); valley.ground.dispose(); light.dispose(); props.dispose(); for (const o of fleet.group.children) { o.geometry.dispose(); o.dispose(); }
      for (const t of [vehMat.map, vehMat.normalMap, vehMat.roughnessMap]) t.dispose(); vehMat.dispose(); foliage.dispose(); water.dispose(); pond.dispose(); buses.dispose(); phoenix.dispose(); },
  };
}
