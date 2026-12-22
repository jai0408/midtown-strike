// Phone-safe lightweight post-processing for Medium quality:
// 1/6-res RGBA8 bright/neon extract (4-tap bilinear) -> composite + 4-tap Kawase bloom gather
// + AgX film grade + vignette (only 2 fullscreen passes total, low memory bandwidth).
import * as THREE from 'three';
import { GRADE_GLSL } from './grade.js';
import { FullScreenQuad } from 'three/examples/jsm/postprocessing/Pass.js';

const VERT = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';

const extractFragment = `
  uniform sampler2D tDiffuse;
  uniform vec2 texel;
  uniform float threshold;
  varying vec2 vUv;

  vec3 safeSample(vec2 uv) {
    vec3 c = texture2D(tDiffuse, clamp(uv, 0.001, 0.999)).rgb;
    float s = c.r + c.g + c.b;
    return (s >= 0.0 && s < 60000.0) ? clamp(c, vec3(0.0), vec3(16.0)) : vec3(0.0);
  }

  void main() {
    // 2 diagonal bilinear taps into 1/8-res RGBA8 target
    vec2 d = texel * 1.5;
    vec3 c = (safeSample(vUv - d) + safeSample(vUv + d)) * 0.5;
    float peak = max(c.r, max(c.g, c.b));
    float minC = min(c.r, min(c.g, c.b));
    // Chromaticity-weighted metric lets saturated neon signs bloom cleanly
    float metric = peak + (peak - minC) * 0.28;
    float knee = 0.25;
    float soft = clamp(metric - threshold + knee, 0.0, 2.0 * knee);
    soft = (soft * soft) / max(4.0 * knee, 1e-4);
    float contrib = max(soft, metric - threshold) / max(metric, 1e-4);
    // Pack into [0,1] RGBA8 with 4x HDR headroom
    gl_FragColor = vec4(clamp(c * max(contrib, 0.0) * 0.25, 0.0, 1.0), 1.0);
  }
`;

const compositeFragment = `
  uniform sampler2D tDiffuse, tBloom;
  uniform vec2 bloomStep;
  uniform float exposure, sat, contrast, bloomStrength;
  varying vec2 vUv;

  ${GRADE_GLSL}

  void main() {
    vec3 c = texture2D(tDiffuse, vUv).rgb;
    float s = c.r + c.g + c.b;
    if (!(s >= 0.0 && s < 60000.0)) c = vec3(0.0);
    c = clamp(c, 0.0, 48.0);

    // 4-tap symmetric Kawase tent gather from 1/8-res RGBA8 bloom buffer (unpack * 4.0)
    vec3 bloom = (texture2D(tBloom, clamp(vUv + bloomStep, 0.002, 0.998)).rgb
                + texture2D(tBloom, clamp(vUv - bloomStep, 0.002, 0.998)).rgb
                + texture2D(tBloom, clamp(vUv + vec2(bloomStep.x, -bloomStep.y), 0.002, 0.998)).rgb
                + texture2D(tBloom, clamp(vUv + vec2(-bloomStep.x, bloomStep.y), 0.002, 0.998)).rgb);
    c += bloom * bloomStrength;

    gl_FragColor = vec4(gradeFinal(c, exposure, sat, contrast, vUv, gl_FragCoord.xy), 1.0);
  }
`;

export class MediumPostPipeline {
  constructor(renderer) {
    // Rendering into a half-float target needs one of these extensions; some Mali/Adreno GPUs
    // lack both, and an incomplete framebuffer would leave the screen black, so fall back to RGBA8.
    const ext = renderer.extensions;
    const useHalf = ext.has('EXT_color_buffer_float') || ext.has('EXT_color_buffer_half_float');
    const sceneType = useHalf ? THREE.HalfFloatType : THREE.UnsignedByteType;
    // HDR HalfFloat sceneRT preserves full dynamic range & matches High RT format (zero pipeline stalls)
    this.sceneRT = new THREE.WebGLRenderTarget(4, 4, {
      type: sceneType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter,
      depthBuffer: true, stencilBuffer: false, samples: 0,
    });
    // Single 1/8-res RGBA8 bloom buffer (eliminates 2nd blur pass and stays L1-cache resident)
    this.bRT = new THREE.WebGLRenderTarget(2, 2, {
      type: THREE.UnsignedByteType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter,
      depthBuffer: false, stencilBuffer: false,
    });

    this.extractMat = new THREE.ShaderMaterial({
      uniforms: { tDiffuse: { value: this.sceneRT.texture }, texel: { value: new THREE.Vector2(0.25, 0.25) }, threshold: { value: 0.62 } },
      vertexShader: VERT, fragmentShader: extractFragment, depthTest: false, depthWrite: false,
    });
    this.compMat = new THREE.ShaderMaterial({
      uniforms: {
        tDiffuse: { value: this.sceneRT.texture },
        tBloom: { value: this.bRT.texture },
        bloomStep: { value: new THREE.Vector2(0.01, 0.01) },
        exposure: { value: 1.0 }, sat: { value: 0.95 }, contrast: { value: 1 }, bloomStrength: { value: 0.48 },
      },
      vertexShader: VERT, fragmentShader: compositeFragment, depthTest: false, depthWrite: false,
    });
    this.quad = new FullScreenQuad(this.compMat);
    this.w = 0; this.h = 0;
  }

  setLook({ exposure, sat, contrast, bloomStrength = 0.48, bloomThreshold = 0.62 }) {
    const cu = this.compMat.uniforms;
    if (exposure !== undefined) cu.exposure.value = exposure;
    if (sat !== undefined) cu.sat.value = sat;
    if (contrast !== undefined) cu.contrast.value = contrast;
    cu.bloomStrength.value = bloomStrength;
    this.extractMat.uniforms.threshold.value = bloomThreshold;
  }

  setSize(w, h) {
    const pw = Math.max(4, Math.floor(w));
    const ph = Math.max(4, Math.floor(h));
    if (pw === this.w && ph === this.h) return;
    this.w = pw; this.h = ph;
    // Slight 0.92x internal HDR scene scale (~15% fewer phone pixels, bilinear upsample in composite)
    const sw = Math.max(4, Math.round(pw * 0.92)), sh = Math.max(4, Math.round(ph * 0.92));
    const bw = Math.max(2, sw >> 3), bh = Math.max(2, sh >> 3);
    this.sceneRT.setSize(sw, sh);
    this.bRT.setSize(bw, bh);
    this.extractMat.uniforms.texel.value.set(1 / sw, 1 / sh);
    this.compMat.uniforms.bloomStep.value.set(1.45 / bw, 1.45 / bh);
  }

  render(renderer, scene, camera) {
    const size = renderer.getDrawingBufferSize(_sz);
    this.setSize(size.x, size.y);

    const prevTM = renderer.toneMapping;
    renderer.toneMapping = THREE.NoToneMapping;

    // 1. Render HDR scene into offscreen RT (no MSAA; keep autoClear=true for TBDR LoadActionClear)
    renderer.setRenderTarget(this.sceneRT);
    renderer.render(scene, camera);

    // 2. 1/8-res RGBA8 bright/neon extract with 2-tap diagonal bilinear filter
    this.quad.material = this.extractMat;
    renderer.setRenderTarget(this.bRT);
    this.quad.render(renderer);

    // 3. Composite with 4-tap Kawase gather + AgX film grade directly to screen
    this.quad.material = this.compMat;
    renderer.setRenderTarget(null);
    this.quad.render(renderer);

    renderer.toneMapping = prevTM;
  }

  dispose() {
    this.sceneRT.dispose();
    this.bRT.dispose();
    this.extractMat.dispose();
    this.compMat.dispose();
    this.quad.dispose();
  }
}

const _sz = new THREE.Vector2();
