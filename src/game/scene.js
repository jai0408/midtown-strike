// Renderer, sky, fog and lighting. setAtmosphere() swaps the look per map: a
// blue-hour Manhattan with the sunset glow lined up with the cross streets, or
// a clear sunny afternoon at the lake.
import * as THREE from 'three';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/examples/jsm/postprocessing/ShaderPass.js';
import { setMaxAnisotropy } from '../world/textures.js';
import { StreetReflectionPass } from './reflections.js';
import { MediumPostPipeline } from './medium_post.js';
import { createSky } from './sky.js';
import { createFarShadow, patchShadowCascade, SHADOW_EDGE } from './far_shadow.js';
import { SceneLightPass } from './light_pass.js';
import { GRADE_GLSL, installLowToneMapping } from './grade.js';

// Smooth distance fade at the outer 14% of directional shadow frustum so shadows never hard-clip
if (!THREE.ShaderChunk.shadowmap_pars_fragment.includes('_se_fade')) {
  THREE.ShaderChunk.shadowmap_pars_fragment = THREE.ShaderChunk.shadowmap_pars_fragment.replace(
    '\t\treturn mix( 1.0, shadow, shadowIntensity );\n\t}\n\tvec2 cubeToUV',
    '\t\tvec2 _se_fade = min( shadowCoord.xy, 1.0 - shadowCoord.xy );\n\t\tshadow = mix( 1.0, shadow, smoothstep( 0.0, ' + SHADOW_EDGE + ', min( _se_fade.x, _se_fade.y ) ) );\n\t\treturn mix( 1.0, shadow, shadowIntensity );\n\t}\n\tvec2 cubeToUV'
  );
}

const CASCADE = patchShadowCascade();
const LOW_TONE_MAPPING = installLowToneMapping();

export const QUALITY = {
  // shadow = sun shadow map size (0 = off), post = false | 'lite' (phone bloom+grade) | true (full composer),
  // farShadow = map-wide static shadow map size (0 = off),
  // ssr = wet-street screen-space reflections (needs full post; only on maps that set reflect)
  low: { height: 540, draw: 0.7, far: 900, aa: false, shadow: 0, farShadow: 0, post: false, ssr: false },
  medium: { height: 720, draw: 1.0, far: 1300, aa: false, shadow: 1024, farShadow: 0, post: 'lite', ssr: false },
  high: { height: 1080, draw: 1.25, far: 1700, aa: true, shadow: 2048, farShadow: 2048, post: true, ssr: true },
  ultra: { height: 1600, draw: 1.6, far: 2100, aa: true, shadow: 4096, farShadow: 4096, post: true, ssr: true },   // Retina laptops and desktops
};

const SHADOW_BIAS = 0.138;   // metres
const _fwd = new THREE.Vector3();

// One preset = everything that sets a map's mood. fog.far null = follow the draw distance.
// sky: see createSky().bake. light: see SceneLightPass.setLook (High / Ultra only).
export const ATMOSPHERES = {
  // dusk over Manhattan: a low sun behind thin cloud, the towers in cool sky light, the signs doing the rest
  midtown: {
    sky: { gain: 0.95, tint: 0xd2d0ff, turbidity: 1.8, sunElevation: 0.075, clouds: 0.46, cloudScale: 0.8, cloudBright: 0.55, sunCol: 0xffb070, sunDisc: 0.5 },
    sunDir: [-0.82, 0.44, 0.36], sunDistance: 800, sunColor: 0xffc9a0, sunIntensity: 1.5,
    hemi: { sky: 0xb2bdd4, ground: 0x5a4a40, intensity: 1.8 },
    fog: { color: 0x33425a, near: 140, far: 1100 },
    exposure: 2.0, envIntensity: 1.35, envFloor: 0x2a2826, shadowR: 42, shadowRadius: 2.2, shadowNormalBias: 0.032, shadowIntensity: 0.92,
    grade: { sat: 1.22, contrast: 1.3 },
    bloom: { strength: 0.22, threshold: 1.0, medStrength: 0.26, medThreshold: 0.95 },
    light: { ao: 0.9, aoRadius: 1.6, aoPower: 1.6, aoTint: 0xe8ecf8, haze: { density: 0.0009, height: 90, color: 0x35425c, sun: 0xffb48c, shafts: 1.6 } },
    reflect: { strength: 0.92, wetBase: 0.05 },   // damp NYC asphalt with patchy puddles & stretched neon streaks
  },
  // clear afternoon at Cedar Lodge: strong warm sun against blue sky light, cumulus over the peaks
  lodge: {
    sky: { gain: 1.0, turbidity: 1.0, clouds: 0.5, cloudScale: 1.0, cloudBright: 1.0, sunCol: 0xfff0d8 },
    sunDir: [-0.5003, 0.7204, 0.4803], sunDistance: 180, sunColor: 0xffe4bd, sunIntensity: 5.6,
    hemi: { sky: 0xc9d6e8, ground: 0x7a6a4a, intensity: 0.6 },
    fog: { color: 0x9db8d6, near: 120, far: 2300, uncapped: true },
    exposure: 2.4, envIntensity: 0.7, envFloor: 0x4c4a38, shadowR: 36, shadowRadius: 2.4, shadowNormalBias: 0.028, shadowIntensity: 0.94,
    grade: { sat: 1.24, contrast: 1.52 },
    bloom: { strength: 0.12, threshold: 1.6, medStrength: 0.12, medThreshold: 1.5 },
    light: { ao: 1.0, aoRadius: 1.4, aoPower: 1.7, aoTint: 0xf2eee2, haze: { density: 0.00075, height: 55, color: 0x9cadb8, sun: 0xfff0d2, shafts: 7.0 } },
    reflect: { strength: 0, wetBase: 0 },        // dry gravel and grass: no street reflections
  },
};

export function createScene(canvas, qualityName = 'medium') {
  const preset = QUALITY[qualityName] || QUALITY.medium;
  const renderer = new THREE.WebGLRenderer({
    canvas, antialias: preset.aa, alpha: false, stencil: false, powerPreference: 'high-performance',
  });
  // the post chains need a renderable half-float target; a GPU without one draws straight to the screen instead
  const hdr = renderer.extensions.has('EXT_color_buffer_float') || renderer.extensions.has('EXT_color_buffer_half_float');
  const supported = (p) => (hdr ? { ...p } : { ...p, post: false, ssr: false });
  // three.js cannot attach a depth texture to a target multisampled through this extension
  const msaa = !renderer.extensions.has('WEBGL_multisampled_render_to_texture');
  const q = supported(preset);
  renderer.setClearColor(0x1a1c24);
  renderer.toneMapping = LOW_TONE_MAPPING;
  renderer.toneMappingExposure = 1.0;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.info.autoReset = true;
  setMaxAnisotropy(renderer.capabilities.getMaxAnisotropy());

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(ATMOSPHERES.midtown.fog.color, 90, q.far * 0.82);

  const camera = new THREE.PerspectiveCamera(62, 16 / 9, 0.12, q.far);
  camera.rotation.order = 'YXZ';

  const sunDir = new THREE.Vector3(...ATMOSPHERES.midtown.sunDir).normalize();
  const skyBox = createSky(renderer), sky = skyBox.dome;
  scene.add(sky);

  // image-based lighting: the sky itself, prefiltered, so metal and glass
  // have something real to reflect. Rebuilt whenever the atmosphere changes.
  let envTarget = null;
  const envScene = new THREE.Scene();
  const envSky = sky.clone();   // shares the sky material, hence its uniforms
  envSky.scale.setScalar(50);
  envScene.add(envSky);
  // a dark ground half so reflections are not sky-bright from below
  const envFloor = new THREE.Mesh(new THREE.CircleGeometry(60, 16), new THREE.MeshBasicMaterial({ color: 0x25262a }));
  envFloor.rotation.x = -Math.PI / 2; envFloor.position.y = -1.5;
  envScene.add(envFloor);
  function buildEnvironment() {
    const pm = new THREE.PMREMGenerator(renderer);
    const tm = renderer.toneMapping;
    renderer.toneMapping = THREE.NoToneMapping;
    const rt = pm.fromScene(envScene, 0.02, 0.1, 100);
    renderer.toneMapping = tm;
    scene.environment = rt.texture;
    if (envTarget) envTarget.dispose();
    envTarget = rt;
    pm.dispose();
  }

  const hemi = new THREE.HemisphereLight(0xa9c4ee, 0x4a443e, 0.9);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xffdcb0, 3.4);
  sun.position.copy(sunDir).multiplyScalar(100);
  scene.add(sun);
  scene.add(sun.target);
  const farShadow = CASCADE ? createFarShadow(renderer, scene) : null;
  if (farShadow) farShadow.setSize(q.farShadow);
  let SHADOW_R = ATMOSPHERES.midtown.shadowR, shadowRadius = 2.5, shadowNormalBias = 0.05, shadowIntensity = 0.86;
  let sunDistance = ATMOSPHERES.midtown.sunDistance;
  let fogFar = null;   // the preset's own fog distance (null: follow the draw distance)
  let fogUncapped = false;
  // height the shadow boxes centre on, in coarse steps so that they stay put on gentle ground
  let groundAt = null;
  const LEVEL_STEP = 12;
  const level = (x, z) => (groundAt ? Math.round(groundAt(x, z) / LEVEL_STEP) * LEVEL_STEP : 0);
  const farNow = () => (fogUncapped && fogFar ? Math.max(q.far, fogFar) : q.far);
  const fogFarNow = () => (fogUncapped && fogFar ? fogFar : Math.min(fogFar || Infinity, q.far * 0.82));
  function setupShadow() {
    sun.castShadow = q.shadow > 0;
    const sh = sun.shadow;
    if (!sun.castShadow) {
      if (sh.map) { sh.map.dispose(); sh.map = null; }
      // render() moves the sun with the player only while it casts shadows: aim it afresh, or it keeps shining past the last spot
      sun.target.position.set(0, 0, 0);
      sun.position.copy(sunDir).multiplyScalar(100);
      sun.target.updateMatrixWorld();
      return;
    }
    if (sh.mapSize.x !== q.shadow) {
      sh.mapSize.set(q.shadow, q.shadow);
      if (sh.map) { sh.map.dispose(); sh.map = null; }
    }
    const c = sh.camera;
    c.left = -SHADOW_R; c.right = SHADOW_R; c.top = SHADOW_R; c.bottom = -SHADOW_R; c.near = 15; c.far = sunDistance + 180;
    c.updateProjectionMatrix();
    sh.bias = -SHADOW_BIAS / (c.far - c.near); sh.normalBias = shadowNormalBias;
    sh.radius = q.shadow >= 2048 ? shadowRadius : shadowRadius * 0.65;
    sh.intensity = shadowIntensity;
  }
  setupShadow();

  /**
   * Switch the mood: sky colours, sun, hemisphere light, fog, exposure and the
   * sky-derived reflection environment. `arg` is a preset name or
   * { preset, sunDir } (a map may bring its own sun direction).
   */
  function setAtmosphere(arg) {
    const name = typeof arg === 'string' ? arg : arg.preset;
    const A = ATMOSPHERES[name] || ATMOSPHERES.midtown;
    const sd = (typeof arg === 'object' && arg.sunDir) || A.sunDir;
    sunDir.set(sd[0], sd[1], sd[2]).normalize();
    skyBox.bake(A.sky, sunDir);
    if (farShadow) farShadow.invalidate();
    sun.color.set(A.sunColor);
    sun.intensity = A.sunIntensity;
    sun.position.copy(sunDir).multiplyScalar(100);
    hemi.color.set(A.hemi.sky); hemi.groundColor.set(A.hemi.ground); hemi.intensity = A.hemi.intensity;
    scene.fog.color.set(A.fog.color);
    scene.fog.near = A.fog.near;
    fogFar = A.fog.far; fogUncapped = !!A.fog.uncapped;
    scene.fog.far = fogFarNow();
    camera.far = farNow();
    camera.updateProjectionMatrix();
    renderer.toneMappingExposure = A.exposure;
    if (exposureU) exposureU.value = A.exposure;
    envFloor.material.color.set(A.envFloor);
    scene.environmentIntensity = A.envIntensity;
    sunDistance = A.sunDistance;
    if (farShadow) farShadow.setDistance(Math.max(420, sunDistance));
    SHADOW_R = A.shadowR; shadowRadius = A.shadowRadius; shadowNormalBias = A.shadowNormalBias;
    shadowIntensity = A.shadowIntensity !== undefined ? A.shadowIntensity : 0.85;
    pendingGrade = A.grade; pendingLight = A.light;
    pendingBloom = A.bloom;
    reflectLook = A.reflect;
    applyReflect();
    syncPostLook();
    setupShadow();
    buildEnvironment();
  }

  // post: bloom on the neon and sun glints, then tone map + a restrained film grade
  let pendingGrade = null, pendingBloom = null, pendingLight = null, lightPass = null;
  let composer = null, medPost = null, bloom = null, exposureU = null, gradeU = null;
  let streetRefl = null, reflectLook = ATMOSPHERES.midtown.reflect;
  function applyReflect() {
    if (!streetRefl) return;
    streetRefl.setLook(reflectLook.strength, reflectLook.wetBase);
    streetRefl.enabled = !!q.ssr && reflectLook.strength > 0;
  }
  function syncPostLook() {
    const g = pendingGrade || ATMOSPHERES.midtown.grade;
    const b = pendingBloom || ATMOSPHERES.midtown.bloom;
    if (exposureU) exposureU.value = renderer.toneMappingExposure;
    if (gradeU) { gradeU.sat.value = g.sat; gradeU.contrast.value = g.contrast; }
    if (bloom) { bloom.strength = b.strength; bloom.threshold = b.threshold; }
    if (lightPass) lightPass.setLook(pendingLight || ATMOSPHERES.midtown.light);
    if (medPost) {
      medPost.setLook({
        exposure: renderer.toneMappingExposure,
        sat: g.sat, contrast: g.contrast,
        bloomStrength: b.medStrength, bloomThreshold: b.medThreshold,
      });
    }
  }
  /** Frees the render targets of the chain this quality does not use (over 100 MB at High). */
  function dropUnusedPost() {
    if (medPost && q.post !== 'lite') { medPost.dispose(); medPost = null; }
    if (composer && q.post !== true) {
      for (const pass of composer.passes) pass.dispose();
      composer.dispose();
      composer = lightPass = streetRefl = bloom = exposureU = gradeU = null;
    }
  }
  function setupPost() {
    dropUnusedPost();
    if (q.post === 'lite') {
      if (!medPost) medPost = new MediumPostPipeline(renderer);
      syncPostLook();
      return;
    }
    if (q.post !== true) return;
    if (composer) { syncPostLook(); return; }
    // the scene itself is drawn (multisampled, with depth) by the light pass; the chain after it is plain HDR
    composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, depthBuffer: false }));
    lightPass = new SceneLightPass(scene, camera, { samples: q.aa && msaa ? 4 : 0 });
    lightPass.sunDir = sunDir;
    lightPass.farShadow = farShadow;
    composer.addPass(lightPass);
    streetRefl = new StreetReflectionPass(camera, lightPass.depthTexture);
    composer.addPass(streetRefl);
    applyReflect();
    bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.34, 0.55, 0.88);
    composer.addPass(bloom);
    const grade = new ShaderPass({
      uniforms: { tDiffuse: { value: null }, exposure: { value: renderer.toneMappingExposure }, sat: { value: 1 }, contrast: { value: 1 } },
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: `
        uniform sampler2D tDiffuse; uniform float exposure, sat, contrast; varying vec2 vUv;
        ${GRADE_GLSL}
        void main() { gl_FragColor = vec4(gradeFinal(texture2D(tDiffuse, vUv).rgb, exposure, sat, contrast, vUv, gl_FragCoord.xy), 1.0); }`,
    });
    exposureU = grade.uniforms.exposure;
    gradeU = grade.uniforms;
    composer.addPass(grade);
    syncPostLook();
  }
  setupPost();
  setAtmosphere('midtown');

  let w = 0, h = 0, scale = 1;
  function resize(force) {
    const cw = canvas.clientWidth || window.innerWidth, ch = canvas.clientHeight || window.innerHeight;
    if (!force && cw === w && ch === h) return;
    w = cw; h = ch;
    const dpr = window.devicePixelRatio || 1;
    const ratio = Math.min(dpr, Math.max(0.35, (q.height / Math.max(1, Math.min(cw, ch))) * scale));
    renderer.setPixelRatio(ratio);
    renderer.setSize(cw, ch, false);
    if (composer && q.post === true) { composer.setPixelRatio(ratio); composer.setSize(cw, ch); }
    camera.aspect = cw / ch;
    camera.updateProjectionMatrix();
  }
  resize();

  /** Dynamic resolution: 1 = the quality preset's target, lower = cheaper. */
  function setScale(s) {
    s = Math.max(0.5, Math.min(1, s));
    if (Math.abs(s - scale) < 0.01) return;
    scale = s;
    resize(true);
  }
  function setQuality(name) {
    Object.assign(q, supported(QUALITY[name] || QUALITY.medium));
    if (farShadow) farShadow.setSize(q.farShadow);
    setupShadow(); setupPost(); applyReflect();
    camera.far = farNow();
    scene.fog.far = fogFarNow();
    camera.updateProjectionMatrix();
    scale = 1;
    resize(true);
  }

  function render() {
    sky.position.copy(camera.position);
    sky.scale.setScalar(camera.far * 0.9);
    if (sun.castShadow) {
      // keep the shadow box tight around the player, snapped per texel so it does not shimmer
      const step = (SHADOW_R * 2) / q.shadow;
      camera.getWorldDirection(_fwd);
      _fwd.y = 0;
      if (_fwd.lengthSq() > 1e-4) _fwd.normalize(); else _fwd.set(0, 0, -1);
      const tx = Math.round((camera.position.x + _fwd.x * SHADOW_R * 0.62) / step) * step;
      const tz = Math.round((camera.position.z + _fwd.z * SHADOW_R * 0.62) / step) * step;
      const ty = level(tx, tz);
      sun.target.position.set(tx, ty, tz);
      sun.position.set(tx + sunDir.x * sunDistance, ty + sunDir.y * sunDistance, tz + sunDir.z * sunDistance);
      sun.target.updateMatrixWorld();
    }
    if (farShadow) farShadow.update(camera, sunDir, sun, level);
    if (q.post === true && composer) {
      renderer.toneMapping = THREE.NoToneMapping;
      composer.render();
      renderer.toneMapping = LOW_TONE_MAPPING;
    } else if (q.post === 'lite' && medPost) {
      medPost.render(renderer, scene, camera);
    } else renderer.render(scene, camera);
  }

  return { renderer, scene, camera, resize, render, setScale, setQuality, setAtmosphere, setGround: (f) => { groundAt = f; }, setStaticShadow: (o) => farShadow && farShadow.setMap(o), getScale: () => scale, quality: q, sunDir };
}
