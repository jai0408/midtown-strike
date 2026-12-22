// Lake surface: one plane on the standard material, with drifting ripples, Fresnel reflection of a cube map
// photographed once from the lake (mountains, forest, sky), a sun glint, and shallows that show the bed.
import * as THREE from 'three';
import { makeCanvas, getMaxAnisotropy } from './textures.js';
import { RNG } from '../core/util.js';

const MAX_DEPTH = 5;   // metres of water that map to depth = 1
const COVER = 300;     // the depth map covers at most +-COVER m; beyond it the lake counts as deep

/** Tileable ripple normals, from a few analytic sine waves (no per-pixel noise, so no seams). */
function rippleNormals(size = 256) {
  const c = makeCanvas(size, size), g = c.getContext('2d');
  const img = g.createImageData(size, size);
  const rng = new RNG(1701);
  const waves = [];
  for (let i = 0; i < 9; i++) {
    const fx = Math.round(rng.range(-9, 9)), fy = Math.round(rng.range(-9, 9));
    if (!fx && !fy) { i--; continue; }
    waves.push({ fx, fy, ph: rng.range(0, 6.283), a: 1 / (1 + Math.hypot(fx, fy) * 0.55) });
  }
  const T = Math.PI * 2, K = 0.55;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const u = x / size, v = y / size;
      let gx = 0, gy = 0;
      for (const w of waves) {
        const d = Math.cos(T * (w.fx * u + w.fy * v) + w.ph) * w.a * T;
        gx += d * w.fx; gy += d * w.fy;
      }
      gx *= K / 9; gy *= K / 9;
      const l = Math.hypot(gx, gy, 1);
      const o = (y * size + x) * 4;
      img.data[o] = Math.round((-gx / l * 0.5 + 0.5) * 255);
      img.data[o + 1] = Math.round((-gy / l * 0.5 + 0.5) * 255);
      img.data[o + 2] = Math.round((1 / l * 0.5 + 0.5) * 255);
      img.data[o + 3] = 255;
    }
  }
  g.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = getMaxAnisotropy();
  return t;
}

/** Water depth (0 at the shore, 1 at MAX_DEPTH) as an 8 bit texture over the lake rect. */
function depthMap(level, rect, heightAt) {
  const x0 = Math.max(rect.x0, -COVER), x1 = Math.min(rect.x1, COVER);
  const z0 = Math.max(rect.z0, -COVER), z1 = Math.min(rect.z1, COVER);
  const w = THREE.MathUtils.clamp(Math.round((x1 - x0) / 1.5), 8, 512);
  const h = THREE.MathUtils.clamp(Math.round((z1 - z0) / 1.5), 8, 512);
  const data = new Uint8Array(w * h);
  for (let j = 0; j < h; j++) {
    const z = z0 + ((j + 0.5) / h) * (z1 - z0);
    for (let i = 0; i < w; i++) {
      const x = x0 + ((i + 0.5) / w) * (x1 - x0);
      const d = (level - heightAt(x, z)) / MAX_DEPTH;
      data[j * w + i] = Math.round(THREE.MathUtils.clamp(d, 0, 1) * 255);
    }
  }
  const t = new THREE.DataTexture(data, w, h, THREE.RedFormat, THREE.UnsignedByteType);
  t.minFilter = t.magFilter = THREE.LinearFilter;
  t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping;
  t.unpackAlignment = 1;
  t.generateMipmaps = false;
  t.needsUpdate = true;
  return { texture: t, rect: new THREE.Vector4(x0, z0, 1 / (x1 - x0), 1 / (z1 - z0)) };
}

/**
 * @param {{y:number,x0:number,z0:number,x1:number,z1:number}} water lake plane in game space
 * @param {(x:number,z:number)=>number} heightAt terrain height, for the shoreline fade
 * @param {number[]} [sunDir] sun direction [x, y, z]
 */
export function createWater(water, heightAt, sunDir = [-0.5003, 0.7204, 0.4803]) {
  const { y, x0, z0, x1, z1 } = water;
  const normals = rippleNormals();
  const depth = depthMap(y, water, heightAt);
  let mirror = null;      // cube of the surroundings, see capture()
  const black = new THREE.CubeTexture();
  const uniforms = {
    uTime: { value: 0 },
    uNormalMap: { value: normals },
    uDepthMap: { value: depth.texture },
    uRect: { value: depth.rect },
    uMirror: { value: black },
    uMirrorOn: { value: 0 },
    uSunDir: { value: new THREE.Vector3(...sunDir).normalize() },
    uSunColor: { value: new THREE.Color(0xffedcc) },
  };
  const material = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.5, metalness: 0, transparent: true, depthWrite: false });
  material.customProgramCacheKey = () => 'lodge-water-v3';
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying highp vec3 vWPos;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
        varying highp vec3 vWPos;
        uniform highp float uTime;
        uniform sampler2D uNormalMap, uDepthMap;
        uniform samplerCube uMirror;
        uniform float uMirrorOn;
        uniform highp vec4 uRect;
        uniform vec3 uSunDir, uSunColor;
        vec2 ripple(highp vec2 uv) { return texture2D(uNormalMap, uv).xy * 2.0 - 1.0; }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        vec2 dUv = (vWPos.xz - uRect.xy) * uRect.zw;
        vec2 inside = step(vec2(0.0), dUv) * step(dUv, vec2(1.0));
        float depth = mix(1.0, texture2D(uDepthMap, clamp(dUv, 0.0, 1.0)).r, inside.x * inside.y);
        // clear mountain water: the bed shows through the shallows, dark green-blue beyond
        diffuseColor.rgb = mix(vec3(0.050, 0.085, 0.070), vec3(0.010, 0.030, 0.036), smoothstep(0.0, 0.5, depth));
        float wAlpha = mix(0.10, 0.97, smoothstep(0.0, 0.42, depth));
        vec3 wN;
        {
          highp vec2 p = vWPos.xz;
          float far = length(vWPos - cameraPosition);
          // a light breeze: four small wave sets in different directions; the finest fade out before they shimmer
          vec2 s = ripple(p * 0.021 + vec2(0.006, 0.004) * uTime) * 0.30
                 + ripple(mat2(0.80, -0.60, 0.60, 0.80) * p * 0.067 + vec2(-0.011, 0.008) * uTime) * 0.34
                 + ripple(mat2(0.28, -0.96, 0.96, 0.28) * p * 0.19 + vec2(0.020, 0.013) * uTime) * 0.26 * (1.0 - smoothstep(25.0, 90.0, far))
                 + ripple(mat2(-0.62, -0.78, 0.78, -0.62) * p * 0.53 + vec2(-0.031, 0.022) * uTime) * 0.16 * (1.0 - smoothstep(8.0, 35.0, far));
          // calm and ruffled patches drift across the lake
          float gust = 0.55 + 0.9 * texture2D(uNormalMap, p * 0.0043 + uTime * 0.0009).x;
          s *= 0.15 * gust * mix(0.35, 1.0, smoothstep(0.0, 0.25, depth)) / (1.0 + far * 0.008);
          wN = normalize(vec3(s.x, 1.0, s.y));
        }`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        normal = normalize((viewMatrix * vec4(wN, 0.0)).xyz);`)
      .replace('#include <opaque_fragment>', `
        {
          vec3 toEye = normalize(cameraPosition - vWPos);
          float c = clamp(dot(wN, toEye), 0.0, 1.0), f1 = 1.0 - c, f2 = f1 * f1;
          float fresnel = 0.02 + 0.98 * f2 * f2 * f1;
          vec3 r = reflect(-toEye, wN);
          r.y = max(abs(r.y), 0.012);
          vec3 sky = mix(vec3(0.42, 0.58, 0.78), textureCube(uMirror, r, 1.2).rgb, uMirrorOn);
          float spec = max(dot(wN, normalize(uSunDir + toEye)), 0.0);
          spec *= spec; spec *= spec; spec *= spec; spec *= spec; spec *= spec; spec *= spec; spec *= spec; spec *= spec;   // ^256
          vec3 body = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse;
          // thin bright line where the water laps the shore
          float lap = 0.012 + 0.008 * sin(uTime * 0.9 + vWPos.x * 0.35 + wN.x * 30.0);
          float foam = smoothstep(lap * 0.3, lap, depth) * (1.0 - smoothstep(lap, lap * 1.8, depth)) * 0.07;
          float a = max(mix(wAlpha, 1.0, fresnel), foam);
          // premultiplied by hand: the reflection must not fade with the see-through shallows
          outgoingLight = (body * wAlpha * (1.0 - fresnel) + sky * fresnel + uSunColor * min(spec * 6.0, 8.0) + vec3(0.55) * foam) / a;
          diffuseColor.a = a * smoothstep(0.0, 0.008, depth);
          if (!(dot(outgoingLight, vec3(1.0)) < 20000.0)) outgoingLight = vec3(0.0);   // NaN guard for phones
          outgoingLight = clamp(outgoingLight, 0.0, 24.0);
        }
        #include <opaque_fragment>`);
  };

  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), material);
  mesh.rotation.x = -Math.PI / 2;
  mesh.scale.set(x1 - x0, z1 - z0, 1);
  mesh.position.set((x0 + x1) / 2, y, (z0 + z1) / 2);
  mesh.renderOrder = 4;
  mesh.frustumCulled = false;
  mesh.name = 'water';

  /** Photographs the surroundings once, from just above the lake; the mountains are far enough for that to hold everywhere. */
  function capture(renderer, scene, from, size) {
    if (mirror) mirror.dispose();
    const ext = renderer.extensions;     // phones without HDR render targets get a clipped 8-bit mirror, not a black one
    const hdr = ext.has('EXT_color_buffer_float') || ext.has('EXT_color_buffer_half_float');
    mirror = new THREE.WebGLCubeRenderTarget(size, { type: hdr ? THREE.HalfFloatType : THREE.UnsignedByteType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
    const cam = new THREE.CubeCamera(0.5, 2000, mirror);
    cam.position.copy(from);
    const tone = renderer.toneMapping;
    renderer.toneMapping = THREE.NoToneMapping;
    mesh.visible = false;
    try {
      cam.update(renderer, scene);
      uniforms.uMirror.value = mirror.texture;
      uniforms.uMirrorOn.value = 1;
    } finally {
      mesh.visible = true;
      renderer.toneMapping = tone;
    }
  }

  return {
    mesh, capture,
    update(dt) { uniforms.uTime.value = (uniforms.uTime.value + dt) % 4096; },
    dispose() {
      mesh.geometry.dispose(); material.dispose();
      normals.dispose(); depth.texture.dispose(); black.dispose();
      if (mirror) mirror.dispose();
    },
  };
}
