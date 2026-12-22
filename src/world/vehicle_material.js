// Vehicles (tools/blender/build_vehicles.py): decoder for the compact meshes and the
// shared material that samples the ONE 1024 atlas (albedo / normal / orm).
//
// Vertex layout (nv vertices, ni indices, little endian):
//   int16 x,y,z * nv   position * meta.scale
//   int8  x,y,z * nv   normal * 127
//   uint8 ao    * nv   baked occlusion x grime (multiplies the albedo)
//   uint8 mask  * nv   paint mask: 0 fixed colour, 1 body paint, 2 second paint
//   uint16 u,v  * nv   atlas uv * 65535 (v = 0 at the top row of the atlas)
//   uint16 index * ni
//
// The baked occlusion and the paint mask go into the `surf` attribute; the two paint colours and the burnt flag are
// per instance (iTint, iTint2, see vehicle_fleet.js). The shader multiplies the tint in only where the atlas ORM
// red channel says "body paint", so plates, lamps, grilles and glass keep their own colours.
import * as THREE from 'three';
import { VEHICLE_ATLAS } from './vehicles_asset.js';

/** Geometry of one level of detail ({ meta, mesh } in vehicles_asset.js); surf = (occlusion 0..1, paint mask 0/1/2). */
export function vehicleGeometry({ meta, mesh }) {
  const bytes = Uint8Array.from(atob(mesh), (c) => c.charCodeAt(0));
  const nv = meta.verts, ni = meta.tris * 3, buf = bytes.buffer;
  const normalAt = nv * 6, aoAt = normalAt + nv * 3, maskAt = aoAt + nv, uvAt = maskAt + nv, indexAt = uvAt + nv * 4;
  const position = Float32Array.from(new Int16Array(buf, 0, nv * 3), (v) => v / meta.scale);
  const surf = new Float32Array(nv * 2);
  for (let i = 0; i < nv; i++) { surf[i * 2] = bytes[aoAt + i] / 255; surf[i * 2 + 1] = bytes[maskAt + i]; }
  const dv = new DataView(buf), uv = new Uint16Array(nv * 2), index = new Uint16Array(ni);   // these two can sit at odd offsets
  for (let i = 0; i < nv * 2; i++) uv[i] = dv.getUint16(uvAt + i * 2, true);
  for (let i = 0; i < ni; i++) index[i] = dv.getUint16(indexAt + i * 2, true);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(position, 3));
  g.setAttribute('normal', new THREE.BufferAttribute(Float32Array.from(new Int8Array(buf, normalAt, nv * 3), (v) => v / 127), 3));
  g.setAttribute('uv', new THREE.BufferAttribute(uv, 2, true));
  g.setAttribute('surf', new THREE.BufferAttribute(surf, 2));
  g.setIndex(new THREE.BufferAttribute(index, 1));
  g.computeBoundingSphere();
  return g;
}

/** The vehicle material (instanced, vehicle_fleet.js only): MeshStandardMaterial + atlas, tint + clearcoat Fresnel sheen. */
export function vehicleMaterial() {
  const loader = new THREE.TextureLoader();
  const tex = (url, srgb) => {
    const t = loader.load(url);
    t.flipY = false;
    t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.anisotropy = 4;
    return t;
  };
  const orm = tex(VEHICLE_ATLAS.orm, false);
  const m = new THREE.MeshStandardMaterial({
    map: tex(VEHICLE_ATLAS.albedo, true), normalMap: tex(VEHICLE_ATLAS.normal, false),
    roughnessMap: orm, metalnessMap: orm, roughness: 1, metalness: 1,
    envMapIntensity: 1.48,
  });
  m.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader
      .replace('#include <common>', `#include <common>
        attribute vec2 surf;
        attribute vec4 iTint;
        attribute vec4 iTint2;
        varying vec2 vRm;
        varying vec3 vTint;
        varying float vWpY;`)
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vRm = vec2(surf.x, iTint.w);
        vTint = surf.y < 0.5 ? vec3(1.0) : surf.y < 1.5 ? iTint.rgb : iTint2.rgb;
        vWpY = transformed.y;   // height above the road, for the dirt`);
    s.fragmentShader = s.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying vec2 vRm;\nvarying vec3 vTint;\nvarying float vWpY;')
      .replace('#include <color_fragment>', `
        float vpMask = texture2D(roughnessMap, vRoughnessMapUv).r;
        diffuseColor.rgb *= mix(vec3(1.0), mix(vTint, vec3(0.15), vRm.y), vpMask) * vRm.x;
        diffuseColor.rgb *= mix(0.56, 1.0, smoothstep(0.05, 0.55, vWpY));
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.03), vRm.y);`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        // Slightly glossier clearcoat paint on unburnt panels; keep >= 0.16 for phone half-float safety
        roughnessFactor = mix(roughnessFactor, clamp(roughnessFactor * 0.78, 0.16, 0.42), vpMask * (1.0 - vRm.y));
        roughnessFactor = mix(roughnessFactor, 0.95, vRm.y);`)
      .replace('#include <metalnessmap_fragment>', `#include <metalnessmap_fragment>
        metalnessFactor = mix(metalnessFactor, max(metalnessFactor, 0.34), vpMask * (1.0 - vRm.y));
        metalnessFactor *= 1.0 - vRm.y;`)
      .replace('#include <opaque_fragment>', `
        {
          // Subtle pow-free automotive clearcoat & glass grazing sheen (Mali/Adreno safe)
          float f1 = 1.0 - clamp(dot(normal, normalize(vViewPosition)), 0.0, 1.0);
          float f2 = f1 * f1;
          float fres = f2 * f2;
          float isGlass = (1.0 - smoothstep(0.12, 0.24, roughnessFactor)) * (1.0 - vpMask);
          float coat = (vpMask * 0.42 + isGlass * 0.78) * (1.0 - vRm.y);
          outgoingLight += reflectedLight.indirectSpecular * (fres * coat * 1.35)
                         + vec3(0.22, 0.28, 0.40) * (fres * isGlass * 0.25);
        }
        #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => 'vehicle-atlas-v3';
  return m;
}
