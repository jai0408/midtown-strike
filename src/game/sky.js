// The sky, baked once per map into a cube map: single-scattered Rayleigh / Mie
// atmosphere with ozone, plus ray-marched, self-shadowed cumulus. The dome then
// costs one texture fetch per pixel, so phones get the same sky as desktops, and
// the reflection environment is prefiltered from it.
import * as THREE from 'three';
import { FullScreenQuad } from 'three/examples/jsm/postprocessing/Pass.js';

const FACES = 6;
const BAKE_TILES = 8;   // strips per face, so no single draw is long enough to trip a phone GPU watchdog

const ATMOSPHERE_GLSL = `
  const float PI = 3.14159265;
  const float RE = 6360e3, RA = 6420e3;
  const vec3 BR = vec3(5.8e-6, 13.5e-6, 33.1e-6);
  const vec3 BO = vec3(1.5e-6, 4.4e-6, 0.2e-6);
  const float BM = 4.0e-6;

  float toShell(vec3 o, vec3 d, float r) {
    float b = dot(o, d), c = dot(o, o) - r * r;
    return -b + sqrt(max(b * b - c, 0.0));
  }
  // rgb = in-scattered radiance along d for a unit sun
  vec3 atmosphere(vec3 d) {
    vec3 o = vec3(0.0, RE + 60.0, 0.0);
    float len = toShell(o, d, RA), ds = len / float(SKY_STEPS);
    vec3 sumR = vec3(0.0), sumM = vec3(0.0);
    float odR = 0.0, odM = 0.0, bm = BM * turbidity;
    for (int i = 0; i < SKY_STEPS; i++) {
      vec3 p = o + d * (float(i) + 0.5) * ds;
      float h = max(length(p) - RE, 0.0);
      float hr = exp(-h / 8000.0) * ds, hm = exp(-h / 1200.0) * ds;
      odR += hr; odM += hm;
      float ll = toShell(p, sunDir, RA) / 6.0, lr = 0.0, lm = 0.0;
      for (int j = 0; j < 6; j++) {
        float lh = max(length(p + sunDir * (float(j) + 0.5) * ll) - RE, 0.0);
        lr += exp(-lh / 8000.0) * ll; lm += exp(-lh / 1200.0) * ll;
      }
      vec3 att = exp(-((BR + BO) * (odR + lr) + bm * 1.1 * (odM + lm)));
      sumR += att * hr; sumM += att * hm;
    }
    float mu = dot(d, sunDir);
    float pr = 3.0 / (16.0 * PI) * (1.0 + mu * mu);
    float g = 0.76, g2 = g * g;
    float pm = 3.0 / (8.0 * PI) * ((1.0 - g2) * (1.0 + mu * mu)) / ((2.0 + g2) * pow(max(1.0 + g2 - 2.0 * g * mu, 1e-3), 1.5));
    // the last term stands in for multiple scattering, which keeps the horizon and dusk zenith from going black
    return 22.0 * (sumR * BR * (pr + 0.035) + sumM * bm * (pm + 0.02));
  }
`;

// the zenith colour that lights the clouds is the same for every pixel, so the vertex shader works it out
const bakeVertex = `
  precision highp float;
  uniform vec3 sunDir;
  uniform float turbidity;
  varying vec3 vZenith;
  ${ATMOSPHERE_GLSL}
  void main() { vZenith = atmosphere(vec3(0.0, 1.0, 0.0)); gl_Position = vec4(position.xy, 0.0, 1.0); }
`;

const bakeFragment = `
  precision highp float;
  varying vec3 vZenith;
  uniform int face;
  uniform float size;
  uniform vec3 sunDir, skyTint, cloudTint;
  uniform float turbidity, cloudCover, cloudScale, cloudBright;

  ${ATMOSPHERE_GLSL}
  vec3 faceDir(vec2 st) {
    vec2 c = st * 2.0 - 1.0;
    if (face == 0) return vec3(1.0, -c.y, -c.x);
    if (face == 1) return vec3(-1.0, -c.y, c.x);
    if (face == 2) return vec3(c.x, 1.0, c.y);
    if (face == 3) return vec3(c.x, -1.0, -c.y);
    if (face == 4) return vec3(c.x, -c.y, 1.0);
    return vec3(-c.x, -c.y, -1.0);
  }
  float hash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  float noise(vec3 x) {
    vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z);
  }
  const float BASE = 1500.0, TOP = 3000.0;
  float density(vec3 p, bool fine) {
    float h = (p.y - BASE) / (TOP - BASE);
    if (h < 0.0 || h > 1.0) return 0.0;
    vec3 q = p * cloudScale;
    float mass = noise(q * 0.00042 + 7.3) * 0.62 + noise(q * 0.00105 + 2.1) * 0.38;
    float shape = smoothstep(0.0, 0.12, h) * (1.0 - smoothstep(0.35, 1.0, h));   // flat base, rounded top
    float d = mass - (1.0 - cloudCover) - (1.0 - shape) * 0.42;
    if (d <= 0.0) return 0.0;
    float e = noise(q * 0.0031) * 0.55 + noise(q * 0.0072) * 0.3;
    if (fine) e += noise(q * 0.0167) * 0.15; else e += 0.075;
    return clamp(d * 3.4 - e * 0.62, 0.0, 1.0);
  }
  float hg(float mu, float g) { float g2 = g * g; return (1.0 - g2) / (4.0 * PI * pow(max(1.0 + g2 - 2.0 * g * mu, 1e-3), 1.5)); }

  void main() {
    vec3 d = normalize(faceDir(gl_FragCoord.xy / size));
    vec3 up = normalize(vec3(d.x, max(d.y, 0.004), d.z));
    vec3 col = atmosphere(up) * skyTint;
    if (cloudCover > 0.0 && d.y > 0.02) {
      float t0 = BASE / d.y, t1 = min(TOP / d.y, t0 + 9000.0);
      float dt = (t1 - t0) / float(CLOUD_STEPS);
      float jitter = hash(vec3(gl_FragCoord.xy, float(face)));
      float mu = dot(d, sunDir);
      float phase = mix(hg(mu, 0.62), hg(mu, -0.12), 0.45) * 4.0 * PI;
      vec3 sunC = exp(-(BR + BO) * 8000.0 / max(sunDir.y + 0.06, 0.05) * 0.8) * 3.1;
      vec3 amb = vZenith * 2.4 + col * 0.45;
      float T = 1.0; vec3 L = vec3(0.0);
      for (int i = 0; i < CLOUD_STEPS; i++) {
        vec3 p = d * (t0 + (float(i) + jitter) * dt);
        float den = density(p, true);
        if (den > 0.002) {
          float od = 0.0;
          for (int j = 1; j <= CLOUD_LIGHT; j++) od += density(p + sunDir * (float(j) * float(j) * 26.0), false) * (26.0 * float(j) * 2.0);
          // two extinction octaves: the slow one is the light that bounces around inside
          float beer = exp(-od * 0.017) + 0.34 * exp(-od * 0.0035);
          float h = clamp((p.y - BASE) / (TOP - BASE), 0.0, 1.0);
          vec3 S = (sunC * beer * phase * 0.5 + amb * (0.42 + 0.75 * h)) * cloudTint * cloudBright;
          float a = 1.0 - exp(-den * dt * 0.021);
          L += T * a * S; T *= 1.0 - a;
          if (T < 0.02) break;
        }
      }
      float fade = exp(-t0 / 26000.0) * smoothstep(0.02, 0.09, d.y);   // far clouds sink into the haze
      col = mix(col, col * T + L, fade);
    }
    gl_FragColor = vec4(clamp(col, 0.0, 40.0), 1.0);
  }
`;

/** The dome mesh plus bake(look, sunDir). */
export function createSky(renderer) {
  const phone = renderer.capabilities.maxTextureSize < 8192 || /Android|iPhone|iPad/i.test(navigator.userAgent)
    || navigator.maxTouchPoints > 1;   // iPads call themselves Macs;
  const size = phone ? 512 : 1024;
  const ext = renderer.extensions;
  const type = ext.has('EXT_color_buffer_float') || ext.has('EXT_color_buffer_half_float') ? THREE.HalfFloatType : THREE.UnsignedByteType;
  const cube = new THREE.WebGLCubeRenderTarget(size, {
    type, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false,
  });
  cube.scissorTest = true;

  const bakeMat = new THREE.ShaderMaterial({
    defines: { SKY_STEPS: phone ? 12 : 20, CLOUD_STEPS: phone ? 28 : 64, CLOUD_LIGHT: phone ? 4 : 6 },
    uniforms: {
      face: { value: 0 }, size: { value: size }, sunDir: { value: new THREE.Vector3(0, 1, 0) },
      skyTint: { value: new THREE.Color(1, 1, 1) }, cloudTint: { value: new THREE.Color(1, 1, 1) },
      turbidity: { value: 1 }, cloudCover: { value: 0 }, cloudScale: { value: 1 }, cloudBright: { value: 1 },
    },
    vertexShader: bakeVertex,
    fragmentShader: bakeFragment, depthTest: false, depthWrite: false, toneMapped: false,
  });
  const quad = new FullScreenQuad(bakeMat);

  const domeUniforms = {
    tSky: { value: cube.texture }, sunDir: { value: new THREE.Vector3(0, 1, 0) },
    sunCol: { value: new THREE.Color(1, 1, 1) }, gain: { value: 1 }, sunDisc: { value: 1 },
  };
  const dome = new THREE.Mesh(
    new THREE.SphereGeometry(1, 24, 12),
    new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false, uniforms: domeUniforms,
      vertexShader: `
        varying vec3 vDir;
        void main() {
          vDir = position;
          vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          gl_Position = p.xyww;
        }`,
      fragmentShader: `
        uniform samplerCube tSky;
        uniform vec3 sunDir, sunCol;
        uniform float gain, sunDisc;
        varying vec3 vDir;
        void main() {
          vec3 d = normalize(vDir);
          vec3 col = textureCube(tSky, d).rgb * gain;
          float mu = max(dot(d, sunDir), 1e-4);
          float lum = dot(col, vec3(0.3333));
          float veil = 1.0 - smoothstep(1.1, 2.6, lum) * 0.75;   // a cloud in front of the sun hides the disc
          col += sunCol * (smoothstep(0.99985, 0.99996, mu) * 30.0 + pow(mu, 900.0) * 1.2) * sunDisc * veil;
          gl_FragColor = vec4(col, 1.0);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
    }),
  );
  dome.frustumCulled = false;
  dome.renderOrder = -10;

  /** look: { tint, turbidity, clouds, cloudScale, cloudTint, cloudBright, gain, sunCol, sunDisc, sunElevation? } */
  function bake(look, sunDir) {
    const u = bakeMat.uniforms;
    u.sunDir.value.copy(sunDir);
    if (look.sunElevation !== undefined) {
      // the light comes in over the rooftops, but the sky may show a lower sun (dusk)
      const flat = Math.hypot(sunDir.x, sunDir.z) || 1, c = Math.cos(look.sunElevation), s = Math.sin(look.sunElevation);
      u.sunDir.value.set((sunDir.x / flat) * c, s, (sunDir.z / flat) * c);
    }
    u.skyTint.value.set(look.tint || 0xffffff);
    u.cloudTint.value.set(look.cloudTint || 0xffffff);
    u.turbidity.value = look.turbidity || 1;
    u.cloudCover.value = look.clouds || 0;
    u.cloudScale.value = look.cloudScale || 1;
    u.cloudBright.value = look.cloudBright || 1;
    domeUniforms.sunDir.value.copy(u.sunDir.value);
    domeUniforms.sunCol.value.set(look.sunCol);
    domeUniforms.gain.value = look.gain;
    domeUniforms.sunDisc.value = look.sunDisc === undefined ? 1 : look.sunDisc;

    const prev = renderer.getRenderTarget(), tm = renderer.toneMapping;
    renderer.toneMapping = THREE.NoToneMapping;
    const strip = size / BAKE_TILES;
    for (let f = 0; f < FACES; f++) {
      u.face.value = f;
      for (let i = 0; i < BAKE_TILES; i++) {
        cube.scissor.set(0, i * strip, size, strip);
        renderer.setRenderTarget(cube, f);
        quad.render(renderer);
        renderer.getContext().flush();
      }
    }
    renderer.setRenderTarget(prev);
    renderer.toneMapping = tm;
  }

  return { dome, bake, cube };
}
