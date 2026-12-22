// Tactical firearm shading & holographic optic overlay for procedural weapons.
// Brushed directional metal grain, stippled polymer micro-bump, uniform-flow bevel
// edge-wear catchlights (Mali/Adreno safe), grazing metallic sheen, and coated holo lens.
import * as THREE from 'three';

// highp throughout: the relief frequencies (about 1000 per metre) and the hash product do not fit a 16-bit float.
const NOISE_GLSL = /* glsl */`
  highp float wHash(highp vec3 p) {
    p = fract(p * 0.3183099 + 0.1);
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
  }
  highp float wNoise(highp vec3 x) {
    highp vec3 i = floor(x), f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(mix(wHash(i), wHash(i + vec3(1.0, 0.0, 0.0)), f.x),
          mix(wHash(i + vec3(0.0, 1.0, 0.0)), wHash(i + vec3(1.0, 1.0, 0.0)), f.x), f.y),
      mix(mix(wHash(i + vec3(0.0, 0.0, 1.0)), wHash(i + vec3(1.0, 0.0, 1.0)), f.x),
          mix(wHash(i + vec3(0.0, 1.0, 1.0)), wHash(i + vec3(1.0, 1.0, 1.0)), f.x), f.y),
      f.z
    );
  }
  // material of a vertex, told apart by its class (MAT_CLASSES in core/pbr.js)
  float wIs(vec2 rm, float rough) { return step(abs(rm.x - rough), 0.012) * step(rm.y, 0.05); }
  /** Surface relief, 0..1: brushed steel, blasted gunmetal, wood pores, checkering, leather, moulded polymer. */
  highp float wRelief(highp vec3 p, vec2 rm) {
    if (rm.y > 0.95) return wNoise(vec3(p.xy * 1500.0, p.z * 90.0));
    if (rm.y > 0.25) return wNoise(p * 1150.0);
    if (wIs(rm, 0.62) > 0.5) return wNoise(vec3(p.xy * 900.0, p.z * 38.0));
    if (wIs(rm, 0.68) > 0.5) {
      highp vec2 d = abs(fract(vec2(p.y + p.z * 0.6, p.y - p.z * 0.6) * 330.0) - 0.5) * 2.0;
      return 1.0 - max(d.x, d.y);
    }
    if (wIs(rm, 0.76) > 0.5) return wNoise(p * 420.0);
    return wNoise(p * 980.0);
  }
`;

/** Dedicated tactical weapon MeshStandardMaterial using per-vertex color + rm(rough, metal). */
export function createWeaponMaterial() {
  const m = new THREE.MeshStandardMaterial({
    vertexColors: true,
    roughness: 1.0,
    metalness: 1.0,
    envMapIntensity: 1.65,
  });
  m.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader
      .replace('#include <common>', `#include <common>
        attribute vec2 rm;
        varying vec2 vRm;
        varying vec3 vObj;
        varying vec3 vObjN;
        varying vec3 vMvX;
        varying vec3 vMvY;
        varying vec3 vMvZ;`)
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vRm = rm;
        vObj = position;
        vObjN = normalize(objectNormal);
        mat3 mv3 = mat3(modelViewMatrix);
        vMvX = normalize(mv3[0]);
        vMvY = normalize(mv3[1]);
        vMvZ = normalize(mv3[2]);`);

    s.fragmentShader = s.fragmentShader
      .replace('#include <common>', `#include <common>
        varying vec2 vRm;
        varying highp vec3 vObj;
        varying vec3 vObjN;
        varying vec3 vMvX;
        varying vec3 vMvY;
        varying vec3 vMvZ;
        ${NOISE_GLSL}`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        float wIsMetal = smoothstep(0.25, 0.70, vRm.y);
        float wGun = wIsMetal * step(vRm.y, 0.95);
        // fine relief fades out with distance instead of shimmering
        float wNear = 1.0 - smoothstep(0.7, 2.2, length(vViewPosition));
        highp float wH0 = wNear > 0.001 ? wRelief(vObj, vRm) : 0.5;
        float wFine = mix(0.5, wH0, wNear);
        float wCloud = wNoise(vObj * 26.0) * 0.6 + wNoise(vObj * 71.0) * 0.4;       // oil, dust and handling
        float wEdge = clamp(length(fwidth(vObjN)) * 2.2, 0.0, 1.0);
        if (wIs(vRm, 0.62) > 0.5) {
          // wood: growth rings cut lengthways, darker pores, oil soaked in unevenly
          float bend = wNoise(vObj * vec3(24.0, 24.0, 6.0)) * 2.6;
          float ring = 0.5 + 0.5 * sin((vObj.y * 210.0 + vObj.x * 120.0) + bend * 3.2 + vObj.z * 5.0);
          float streak = wNoise(vec3(vObj.xy * 260.0, vObj.z * 9.0));
          diffuseColor.rgb *= mix(vec3(0.56, 0.48, 0.42), vec3(1.34, 1.30, 1.18), ring * 0.45 + streak * 0.55);
          diffuseColor.rgb *= (0.80 + 0.34 * wFine) * (0.82 + 0.36 * wCloud);
        } else if (wIs(vRm, 0.68) > 0.5) {
          diffuseColor.rgb *= 0.62 + 0.75 * wFine;
        } else {
          diffuseColor.rgb *= 1.0 + (wFine - 0.5) * mix(0.16, 0.22, wIsMetal) + (wCloud - 0.5) * mix(0.16, 0.34, wGun);
        }
        // finish rubbed through to bare metal on edges, in patches rather than as an outline
        float wRub = wEdge * smoothstep(0.30, 0.62, wCloud) * wIsMetal;
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.40, 0.40, 0.41), wRub * 0.7);`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        roughnessFactor *= vRm.x;
        // handled areas are polished, the rest stays dull; keep >= 0.14 for phone half-float safety
        roughnessFactor = clamp(roughnessFactor + (wFine - 0.5) * 0.14 + (0.5 - wCloud) * mix(0.18, 0.55, wGun) - wRub * 0.12, 0.14, 0.96);`)
      .replace('#include <metalnessmap_fragment>', `#include <metalnessmap_fragment>
        metalnessFactor = clamp(metalnessFactor * vRm.y + wRub * 0.12, 0.0, 1.0);`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        if (wNear > 0.001) {   // close-up only; skipped on distant soldiers
          highp float eps = 0.0004;
          highp vec3 g = vec3(
            wRelief(vObj + vec3(eps, 0.0, 0.0), vRm) - wH0,
            wRelief(vObj + vec3(0.0, eps, 0.0), vRm) - wH0,
            wRelief(vObj + vec3(0.0, 0.0, eps), vRm) - wH0
          );
          float amount = wIs(vRm, 0.68) > 0.5 ? -1.1 : (wIs(vRm, 0.62) > 0.5 ? -0.22 : mix(-0.20, -0.12, wIsMetal));
          normal = normalize(normal + (vMvX * g.x + vMvY * g.y + vMvZ * g.z) * amount * wNear);
        }`)
      .replace('#include <opaque_fragment>', `
        {
          // Subtle pow-free grazing anodized/oiled metal Fresnel sheen picking up sky & neon bounce
          float f1 = 1.0 - clamp(dot(normal, normalize(vViewPosition)), 0.0, 1.0);
          float f2 = f1 * f1;
          float fres = f2 * f2;
          outgoingLight += reflectedLight.indirectSpecular * (fres * mix(0.22, 0.72, wIsMetal));
        }
        #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => 'weapon-tactical-v4';
  return m;
}

let holoLensMat = null;
let holoReticleMat = null;
let holoLensGeo = null;
let holoReticleGeo = null;

function makeReticleTexture() {
  if (typeof document === 'undefined') return null;
  const S = 128;
  const c = document.createElement('canvas');
  c.width = c.height = S;
  const g = c.getContext('2d');
  const cx = S / 2, cy = S / 2;
  g.clearRect(0, 0, S, S);

  // Soft outer crimson holographic bloom halo
  const grad = g.createRadialGradient(cx, cy, 1, cx, cy, S * 0.32);
  grad.addColorStop(0, 'rgba(255, 70, 50, 0.36)');
  grad.addColorStop(0.55, 'rgba(255, 40, 30, 0.12)');
  grad.addColorStop(1, 'rgba(255, 20, 20, 0)');
  g.fillStyle = grad;
  g.fillRect(0, 0, S, S);

  // Crisp 65-MOA holographic ring + cardinal hash ticks
  g.strokeStyle = 'rgba(255, 55, 45, 0.92)';
  g.lineWidth = 2.6;
  const R = S * 0.22;
  g.beginPath();
  g.arc(cx, cy, R, 0, Math.PI * 2);
  g.stroke();

  g.lineWidth = 2.6;
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2;
    const ca = Math.cos(a), sa = Math.sin(a);
    g.beginPath();
    g.moveTo(cx + ca * (R - 5), cy + sa * (R - 5));
    g.lineTo(cx + ca * (R + 6), cy + sa * (R + 6));
    g.stroke();
  }

  // Hot glowing center 1-MOA dot
  g.fillStyle = 'rgba(255, 195, 180, 1.0)';
  g.beginPath();
  g.arc(cx, cy, 2.6, 0, Math.PI * 2);
  g.fill();

  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.needsUpdate = true;
  return t;
}

/**
 * Attaches a subtle dielectric coated glass pane + glowing crimson holographic reticle
 * inside the open window of a holo-optic weapon mesh (e.g. M4).
 */
export function attachHoloOptic(weaponMesh, points) {
  if (!points || !points.sight) return;
  if (!holoLensGeo) {
    holoLensGeo = new THREE.PlaneGeometry(0.038, 0.035);
    holoReticleGeo = new THREE.PlaneGeometry(0.024, 0.024);
  }
  if (!holoLensMat) {
    holoLensMat = new THREE.MeshStandardMaterial({
      color: 0x3a94a8,
      emissive: 0x091e26,
      emissiveIntensity: 0.40,
      roughness: 0.10,
      metalness: 0.15,
      envMapIntensity: 2.2,
      transparent: true,
      opacity: 0.16,
      depthWrite: false,
      side: THREE.DoubleSide,
    });
  }
  if (!holoReticleMat) {
    holoReticleMat = new THREE.MeshBasicMaterial({
      map: makeReticleTexture(),
      color: 0xff3c2e,
      transparent: true,
      opacity: 0.92,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      side: THREE.DoubleSide,
      toneMapped: false,
    });
  }
  const [sx, sy, sz] = points.sight;
  const lens = new THREE.Mesh(holoLensGeo, holoLensMat);
  lens.position.set(sx, sy - 0.004, sz - 0.032);
  lens.renderOrder = 4;
  lens.castShadow = false;
  lens.frustumCulled = false;
  lens.visible = false;
  lens.userData.fpOnly = true;

  const ret = new THREE.Mesh(holoReticleGeo, holoReticleMat);
  ret.position.set(sx, sy - 0.003, sz - 0.035);
  ret.renderOrder = 5;
  ret.castShadow = false;
  ret.frustumCulled = false;
  ret.visible = false;
  ret.userData.fpOnly = true;

  weaponMesh.add(lens, ret);
}
