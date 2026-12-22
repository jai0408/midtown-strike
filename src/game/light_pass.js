// Renders the scene, then relights it from depth (High / Ultra):
//   - ambient obscurance, so things sit on the ground instead of floating
//   - sun shafts and haze, marched through the map-wide shadow map, so light
//     really does break through the trees and between the towers
// Both run at half resolution in one shader, share one depth-aware blur and are
// joined back to the full-size picture along depth edges.
import * as THREE from 'three';
import { Pass, FullScreenQuad } from 'three/examples/jsm/postprocessing/Pass.js';

const AO_SAMPLES = 14;
const SHAFT_STEPS = 16;
const SHAFT_RANGE = 110;   // metres marched for the shafts

const VERT = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';

const DEPTH_GLSL = `
  uniform sampler2D tDepth;
  uniform vec2 nearFar;
  float viewDist(vec2 uv) {   // positive metres in front of the camera
    float d = texture2D(tDepth, uv).x;
    return nearFar.x * nearFar.y / max(nearFar.y - d * (nearFar.y - nearFar.x), 1e-4);
  }
`;

const gatherFragment = `
  #include <packing>
  ${DEPTH_GLSL}
  uniform vec2 invSize, tanHalf;
  uniform float aoRadius, aoPower, shaftOn;
  uniform mat4 camWorld, shadowMatrix;
  uniform sampler2D tShadow;
  varying vec2 vUv;

  vec3 viewPos(vec2 uv) { float z = viewDist(uv); return vec3((uv * 2.0 - 1.0) * tanHalf * z, -z); }
  float ign(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }

  void main() {
    vec3 P = viewPos(vUv);
    float z = -P.z;
    float rnd = ign(gl_FragCoord.xy);
    float ao = 1.0;
    if (z < nearFar.y * 0.95) {
      vec3 r = viewPos(vUv + vec2(invSize.x, 0.0)) - P, l = P - viewPos(vUv - vec2(invSize.x, 0.0));
      vec3 u = viewPos(vUv + vec2(0.0, invSize.y)) - P, b = P - viewPos(vUv - vec2(0.0, invSize.y));
      vec3 dx = abs(r.z) < abs(l.z) ? r : l, dy = abs(u.z) < abs(b.z) ? u : b;
      vec3 N = cross(dx, dy);
      N /= max(length(N), 1e-7);
      // screen-space size of the world radius, capped so close-ups stay cache friendly
      float rad = min(aoRadius / (z * tanHalf.y) * 0.5, 0.16);
      if (rad > invSize.y * 1.5) {
        float sum = 0.0, r2 = aoRadius * aoRadius, bias = 0.012 + z * 0.0012;
        for (int i = 0; i < ${AO_SAMPLES}; i++) {
          float k = (float(i) + 0.5) / ${AO_SAMPLES}.0;
          float a = 6.2831853 * (k * 5.0 + rnd);
          vec2 o = vec2(cos(a), sin(a)) * rad * k * k + vec2(cos(a), sin(a)) * invSize * 1.5;
          o.x *= tanHalf.y / tanHalf.x;
          vec3 v = viewPos(vUv + o) - P;
          float vv = dot(v, v), f = max(r2 - vv, 0.0) / r2;
          sum += f * f * max(dot(v, N) - bias, 0.0) / (sqrt(vv) + 0.02);
        }
        ao = pow(clamp(1.0 - sum * 2.6 / ${AO_SAMPLES}.0, 1e-4, 1.0), aoPower);   // some GPUs return NaN for pow(0, x)
        ao = mix(ao, 1.0, smoothstep(90.0, 190.0, z));
      }
    }
    // share of the ray in sunlight (0..1), from the static shadow map
    float lit = 1.0;
    if (shaftOn > 0.5) {
      vec3 o = camWorld[3].xyz;
      vec3 ray = (camWorld * vec4(P, 0.0)).xyz;
      float len = length(ray);
      ray *= min(len, ${SHAFT_RANGE}.0) / max(len, 1e-4) / ${SHAFT_STEPS}.0;
      lit = 0.0;
      for (int i = 0; i < ${SHAFT_STEPS}; i++) {
        vec4 s = shadowMatrix * vec4(o + ray * (float(i) + rnd), 1.0);
        vec3 c = s.xyz / s.w;
        bool inside = c.x > 0.0 && c.x < 1.0 && c.y > 0.0 && c.y < 1.0;
        lit += inside ? step(c.z - 0.0015, unpackRGBAToDepth(texture2D(tShadow, c.xy))) : 1.0;
      }
      lit /= ${SHAFT_STEPS}.0;
    }
    gl_FragColor = vec4(ao, min(z, 4000.0), lit, 1.0);
  }
`;

const blurFragment = `
  uniform sampler2D tIn;
  uniform vec2 dir;
  varying vec2 vUv;
  void main() {
    vec4 c = texture2D(tIn, vUv);
    vec2 acc = c.xz; float w = 1.0;
    for (int i = 1; i <= 4; i++) {
      float g = 1.0 - float(i) * 0.18;
      vec4 a = texture2D(tIn, vUv + dir * float(i)), b = texture2D(tIn, vUv - dir * float(i));
      float tol = 0.05 + c.y * 0.03;
      float wa = g * max(0.0, 1.0 - abs(a.y - c.y) / tol), wb = g * max(0.0, 1.0 - abs(b.y - c.y) / tol);
      acc += a.xz * wa + b.xz * wb; w += wa + wb;
    }
    acc /= w;
    gl_FragColor = vec4(acc.x, c.y, acc.y, 1.0);
  }
`;

const composeFragment = `
  ${DEPTH_GLSL}
  uniform sampler2D tDiffuse, tGather;
  uniform vec2 halfTexel, tanHalf;
  uniform vec3 sunDirV, sunCol, hazeCol, aoTint;
  uniform float aoAmount, hazeDensity, shaftGain;
  uniform mat4 camWorld;
  uniform float hazeHeight;
  varying vec2 vUv;
  void main() {
    vec3 c = texture2D(tDiffuse, vUv).rgb;
    // Phone and laptop GPUs can leave NaN / inf pixels in a half-float target; bloom would smear them.
    float s = c.r + c.g + c.b;
    if (!(s >= 0.0 && s < 60000.0)) c = vec3(0.0);
    c = clamp(c, 0.0, 48.0);

    float z = viewDist(vUv);
    vec2 g = vec2(0.0); float w = 0.0;
    for (int i = 0; i < 4; i++) {
      vec2 o = vec2(i == 0 || i == 2 ? -0.5 : 0.5, i < 2 ? -0.5 : 0.5) * halfTexel;
      vec4 t = texture2D(tGather, vUv + o);
      float k = 1.0 / (0.02 + abs(t.y - min(z, 4000.0)) / (0.1 + z * 0.02));
      g += t.xz * k; w += k;
    }
    g /= w;

    bool sky = z > nearFar.y * 0.95;
    if (!sky) {
      // lamps, screens and lit windows are light sources: obscurance does not dim them
      float peak = max(c.r, max(c.g, c.b));
      float ao = mix(1.0, g.x, aoAmount * (1.0 - smoothstep(0.9, 2.2, peak) * 0.85));
      c *= mix(aoTint, vec3(1.0), ao) * ao + (1.0 - ao) * 0.04;
    }
    vec3 rayV = normalize(vec3((vUv * 2.0 - 1.0) * tanHalf, -1.0));
    vec3 rayW = (camWorld * vec4(rayV, 0.0)).xyz;
    float dist = sky ? 900.0 : z / max(-rayV.z, 0.05);
    // haze thins with height: analytic integral of exp(-y / H) along the ray
    float y0 = max(camWorld[3].y, 0.0), k = rayW.y / hazeHeight;
    float od = hazeDensity * exp(-y0 / hazeHeight) * (abs(k * dist) > 1e-3 ? (1.0 - exp(-clamp(k * dist, -8.0, 60.0))) / k : dist);
    float fog = 1.0 - exp(-max(od, 0.0));
    float mu = dot(rayV, sunDirV);
    float phase = 0.32 / (4.0 * 3.14159265) + 0.6 * (1.0 - 0.5625) / (4.0 * 3.14159265 * pow(max(1.5625 - 1.5 * mu, 1e-3), 1.5));
    vec3 inscatter = hazeCol + sunCol * phase * shaftGain * g.y * g.y;
    c = mix(c, inscatter, sky ? fog * 0.35 : fog);
    s = c.r + c.g + c.b;
    if (!(s >= 0.0 && s < 60000.0)) c = vec3(0.0);
    gl_FragColor = vec4(c, 1.0);
  }
`;

export class SceneLightPass extends Pass {
  constructor(scene, camera, { samples = 4 } = {}) {
    super();
    this.scene = scene;
    this.camera = camera;
    this.sceneRT = new THREE.WebGLRenderTarget(4, 4, {
      type: THREE.HalfFloatType, samples, depthTexture: new THREE.DepthTexture(4, 4),
    });
    const half = { type: THREE.HalfFloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: false };
    this.rtA = new THREE.WebGLRenderTarget(2, 2, half);
    this.rtB = new THREE.WebGLRenderTarget(2, 2, half);
    this.farShadow = null;

    const depth = { tDepth: { value: this.sceneRT.depthTexture }, nearFar: { value: new THREE.Vector2(0.1, 1000) } };
    const tanHalf = { value: new THREE.Vector2(1, 1) }, camWorld = { value: new THREE.Matrix4() };
    const mat = (uniforms, fragmentShader) => new THREE.ShaderMaterial({ uniforms, vertexShader: VERT, fragmentShader, depthTest: false, depthWrite: false });
    this.gather = mat({
      ...depth, tanHalf, camWorld, invSize: { value: new THREE.Vector2() },
      aoRadius: { value: 1.3 }, aoPower: { value: 1.5 }, shaftOn: { value: 0 },
      shadowMatrix: { value: new THREE.Matrix4() }, tShadow: { value: null },
    }, gatherFragment);
    this.blur = mat({ tIn: { value: null }, dir: { value: new THREE.Vector2() } }, blurFragment);
    this.compose = mat({
      ...depth, tanHalf, camWorld,
      tDiffuse: { value: this.sceneRT.texture }, tGather: { value: this.rtA.texture }, halfTexel: { value: new THREE.Vector2() },
      sunDirV: { value: new THREE.Vector3() }, sunCol: { value: new THREE.Color() }, hazeCol: { value: new THREE.Color() },
      aoTint: { value: new THREE.Color(1, 1, 1) }, aoAmount: { value: 1 }, hazeDensity: { value: 0 }, hazeHeight: { value: 60 }, shaftGain: { value: 1 },
    }, composeFragment);
    this.quad = new FullScreenQuad(this.compose);
  }

  get depthTexture() { return this.sceneRT.depthTexture; }

  /** L: { ao, aoRadius, aoPower, aoTint, haze: { density, height, color, sun, shafts } } */
  setLook(L) {
    const g = this.gather.uniforms, c = this.compose.uniforms;
    c.aoAmount.value = L.ao; c.aoTint.value.set(L.aoTint || 0xffffff);
    g.aoRadius.value = L.aoRadius; g.aoPower.value = L.aoPower;
    c.hazeDensity.value = L.haze.density; c.hazeHeight.value = L.haze.height;
    c.hazeCol.value.set(L.haze.color); c.sunCol.value.set(L.haze.sun); c.shaftGain.value = L.haze.shafts;
  }

  setSize(w, h) {
    const hw = Math.max(2, w >> 1), hh = Math.max(2, h >> 1);
    this.sceneRT.setSize(w, h); this.rtA.setSize(hw, hh); this.rtB.setSize(hw, hh);
    this.gather.uniforms.invSize.value.set(1 / hw, 1 / hh);
    this.compose.uniforms.halfTexel.value.set(1 / hw, 1 / hh);
  }

  render(renderer, writeBuffer) {
    const cam = this.camera, g = this.gather.uniforms, c = this.compose.uniforms;
    renderer.setRenderTarget(this.sceneRT);
    renderer.clear();
    renderer.render(this.scene, cam);

    c.nearFar.value.set(cam.near, cam.far);
    const ty = Math.tan((cam.fov * Math.PI) / 360) / cam.zoom;
    c.tanHalf.value.set(ty * cam.aspect, ty);
    c.camWorld.value.copy(cam.matrixWorld);
    c.sunDirV.value.copy(this.sunDir).transformDirection(cam.matrixWorldInverse);
    const fs = this.farShadow;
    g.shaftOn.value = fs && fs.active ? 1 : 0;
    if (fs && fs.active) { g.tShadow.value = fs.light.shadow.map.texture; g.shadowMatrix.value.copy(fs.light.shadow.matrix); }

    const draw = (m, rt) => { this.quad.material = m; renderer.setRenderTarget(rt); this.quad.render(renderer); };
    const px = g.invSize.value, b = this.blur.uniforms;
    draw(this.gather, this.rtA);
    b.tIn.value = this.rtA.texture; b.dir.value.set(px.x, 0); draw(this.blur, this.rtB);
    b.tIn.value = this.rtB.texture; b.dir.value.set(0, px.y); draw(this.blur, this.rtA);
    draw(this.compose, this.renderToScreen ? null : writeBuffer);
  }

  dispose() {
    for (const o of [this.sceneRT, this.rtA, this.rtB, this.gather, this.blur, this.compose, this.quad]) o.dispose();
  }
}
