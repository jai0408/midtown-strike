// Backdrop mountains (eroded relief map, scanned rock, forest, snow) and the hills between them and the map.
// Mali/Adreno safe: no derivatives in non-uniform branches, guarded normalizes, pow-free weights.
import * as THREE from 'three';
import { getMaxAnisotropy } from './textures.js';

const MOUNTAIN_NOISE_GLSL = `
        float mHash(vec2 p) {
          vec3 p3 = fract(vec3(p.xyx) * 0.1031);
          p3 += dot(p3, p3.yzx + 33.33);
          return fract((p3.x + p3.y) * p3.z);
        }
        float mNoise(vec2 p) {
          vec2 i = floor(p), f = fract(p);
          f = f * f * (3.0 - 2.0 * f);
          return mix(
            mix(mHash(i), mHash(i + vec2(1.0, 0.0)), f.x),
            mix(mHash(i + vec2(0.0, 1.0)), mHash(i + vec2(1.0, 1.0)), f.x),
            f.y
          );
        }
        float mFbm(vec2 p) {
          float s = mNoise(p) * 0.54;
          p = mat2(0.8, -0.6, 0.6, 0.8) * p * 2.07;
          s += mNoise(p) * 0.30;
          p = mat2(0.8, -0.6, 0.6, 0.8) * p * 2.03;
          s += mNoise(p) * 0.16;
          return s;
        }`;

/** Loads an image as a texture; top row at v = 0. */
export async function loadMap(src, srgb, wrap) {
  const img = new Image();
  img.src = src;
  await img.decode();
  const t = new THREE.Texture(img);
  t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  t.wrapS = t.wrapT = wrap;
  t.anisotropy = getMaxAnisotropy();
  t.flipY = false;
  t.needsUpdate = true;
  return t;
}

/**
 * Shades the peaks from their eroded relief map (tools/blender/lodge_mountains.py): scanned rock on the ribs,
 * forest and meadow below the tree line, snow in the gullies. Returns the textures, for disposal.
 * @param {{half:number, image:string, rock:string}} relief covers +-half metres; R, G = normal x, z; B = 0.5 + rib / gully
 */
export async function applyMountainShader(mat, relief) {
  const [map, rock] = await Promise.all([loadMap(relief.image, false, THREE.ClampToEdgeWrapping), loadMap(relief.rock, true, THREE.RepeatWrapping)]);
  const uniforms = { uRelief: { value: map }, uRock: { value: rock }, uSpan: { value: 1 / (2 * relief.half) } };
  mat.roughness = 0.94;
  mat.metalness = 0;
  mat.vertexColors = false;
  mat.color.set(0xffffff);
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vWPos;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
        varying highp vec3 vWPos;
        uniform sampler2D uRelief, uRock;
        uniform highp float uSpan;
        ${MOUNTAIN_NOISE_GLSL}
        vec3 rockAt(highp vec3 p, vec3 w) {
          return texture2D(uRock, p.zy).rgb * w.x + texture2D(uRock, p.xz).rgb * w.y + texture2D(uRock, p.xy).rgb * w.z;
        }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        float mSnow = 0.0;
        vec3 mN = vec3(0.0, 1.0, 0.0);
        {
          vec3 rel = texture2D(uRelief, vWPos.xz * uSpan + 0.5).rgb;
          mN.xz = rel.rg * 2.0 - 1.0;
          mN.y = sqrt(max(1.0 - dot(mN.xz, mN.xz), 0.02));
          mN = normalize(mN);
          float rib = rel.b;                       // 0 gully .. 1 rib
          vec3 w = mN * mN; w *= w; w /= w.x + w.y + w.z;
          float big = mFbm(vWPos.xz * 0.011), mid = mFbm(vWPos.xz * 0.047 + 7.3);

          vec3 r1 = rockAt(vWPos * 0.021, w), r2 = rockAt(vWPos * 0.083 + 0.37, w);
          vec3 rockC = r1 * (0.55 + 1.5 * dot(r2, vec3(0.3333)));
          float grey = dot(rockC, vec3(0.3333));
          rockC = mix(vec3(grey) * vec3(0.95, 0.99, 1.06), rockC, 0.35) * mix(0.8, 1.25, big);
          float bed = sin(vWPos.y * 0.21 + big * 9.0) * 0.5 + 0.5;    // faint tilted bedding
          rockC *= (0.86 + 0.24 * bed) * mix(0.55, 1.22, smoothstep(0.2, 0.75, rib));

          float line = 88.0 + (big - 0.5) * 70.0 + (mid - 0.5) * 26.0;
          float gentle = smoothstep(0.60, 0.80, mN.y + (mid - 0.5) * 0.12);
          // forest floor and far canopy: crowns as soft cells, dark between them
          float crown = smoothstep(0.25, 0.75, mNoise(vWPos.xz * 0.30) * 0.55 + mNoise(vWPos.xz * 0.71 + 3.7) * 0.45);
          vec3 forestC = mix(vec3(0.012, 0.022, 0.012), vec3(0.052, 0.076, 0.034), crown) * mix(0.8, 1.2, mid);
          vec3 meadowC = mix(vec3(0.085, 0.095, 0.040), vec3(0.150, 0.135, 0.070), mid) * (0.6 + 1.6 * grey);
          vec3 screeC = rockC * vec3(1.12, 1.06, 0.98) + 0.015;

          float forest = (1.0 - smoothstep(line - 14.0, line + 14.0, vWPos.y)) * smoothstep(0.52, 0.72, mN.y + (mid - 0.5) * 0.2);
          float meadow = (1.0 - smoothstep(line + 10.0, line + 62.0, vWPos.y)) * gentle;
          float scree = gentle * (1.0 - smoothstep(0.40, 0.62, rib));
          float settle = mN.y + (0.52 - rib) * 0.75 + (mid - 0.5) * 0.18;     // snow lies on ledges and fills gullies
          float cold = smoothstep(135.0, 265.0, vWPos.y + (big - 0.5) * 60.0);
          mSnow = smoothstep(0.92 - 0.36 * cold, 1.02 - 0.36 * cold, settle) * smoothstep(0.02, 0.2, cold);

          vec3 c = mix(rockC, screeC, scree);
          c = mix(c, meadowC, meadow * 0.85);
          c = mix(c, forestC, forest);
          diffuseColor.rgb = mix(c, vec3(0.80, 0.84, 0.90) * (0.92 + 0.1 * mid), mSnow);
        }`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(0.95, 0.7, mSnow);')
      .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\nnormal = normalize((viewMatrix * vec4(mN, 0.0)).xyz);');
  };
  mat.customProgramCacheKey = () => 'lodge-mountain-v6';
  mat.needsUpdate = true;
  return [map, rock];
}

/** The hills between the map and the mountains (88..160 m): the same scanned rock on steep ground, forest floor elsewhere. */
export function applyOuterGroundShader(mat, rock, floor) {
  mat.roughness = 0.94;
  mat.metalness = 0;
  mat.vertexColors = false;
  mat.color.set(0xffffff);
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, { uRock: { value: rock }, uFloor: { value: floor } });
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vWPos;\nvarying vec3 vWN;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;
        vWN = normalize(mat3(modelMatrix) * normal);`);
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
        varying highp vec3 vWPos;
        varying vec3 vWN;
        uniform sampler2D uRock, uFloor;
        ${MOUNTAIN_NOISE_GLSL}
        vec3 rockAt(highp vec3 p, vec3 w) {
          return texture2D(uRock, p.zy).rgb * w.x + texture2D(uRock, p.xz).rgb * w.y + texture2D(uRock, p.xy).rgb * w.z;
        }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        highp float ogHeight = 0.0;
        {
          vec3 n = normalize(vWN);
          vec3 w = n * n; w *= w; w /= w.x + w.y + w.z;
          vec3 r0 = rockAt(vWPos * 0.031, w), r1 = rockAt(vWPos * 0.13 + 0.37, w);
          float l0 = dot(r0, vec3(0.3333)), l1 = dot(r1, vec3(0.3333));
          float big = mFbm(vWPos.xz * 0.03 + 2.7), mid = mFbm(vWPos.xz * 0.13 - 1.9);
          vec3 rockC = r0 * (0.45 + 1.8 * l1);
          rockC = mix(vec3(dot(rockC, vec3(0.3333))) * vec3(0.96, 0.99, 1.05), rockC, 0.4) * mix(0.75, 1.3, big);
          vec3 floorC = texture2D(uFloor, vWPos.xz * 0.23).rgb * mix(vec3(0.42, 0.52, 0.30), vec3(0.85, 0.82, 0.55), mid);
          float moss = smoothstep(0.45, 0.75, mid) * smoothstep(0.35, 0.7, n.y);
          rockC = mix(rockC, floorC * 0.8, moss * 0.6);
          float ledge = n.y + (l0 - 0.35) * 0.9 + (mid - 0.5) * 0.5;
          float soil = smoothstep(0.68, 0.86, ledge);
          diffuseColor.rgb = mix(rockC, floorC, soil);
          ogHeight = l0 * mix(5.5, 0.8, soil) + l1 * mix(1.3, 0.35, soil);
        }`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        roughnessFactor = 0.94;`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        {
          // bump from the scan's own light and dark, faded out where a pixel spans more than the detail
          highp vec3 px = dFdx(-vViewPosition), py = dFdy(-vViewPosition);
          highp vec3 r1 = cross(py, normal), r2 = cross(normal, px);
          highp float det = dot(px, r1);
          highp vec3 g = sign(det) * (dFdx(ogHeight) * r1 + dFdy(ogHeight) * r2);
          normal = normalize(max(abs(det), 1e-6) * normal - g * 0.8);
        }`);
  };
  mat.customProgramCacheKey = () => 'lodge-outer-ground-v2';
  mat.needsUpdate = true;
}
