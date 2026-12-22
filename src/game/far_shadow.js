// A second, map-wide sun shadow. The sun's own shadow map stays a tight box round
// the player; everything past it used to be fully lit. This one is static (scenery
// only, re-rendered when the player has moved far enough), so it costs one extra
// texture lookup and no per-frame draw calls.
//
// It is a DirectionalLight of intensity 0, which makes three.js allocate the map
// and its varyings; the patched light loop folds it into light 0's shadow.
import * as THREE from 'three';

const DIR_SHADOW_LINE = 'directLight.color *= ( directLight.visible && receiveShadow ) ? getShadow( directionalShadowMap[ i ], directionalLightShadow.shadowMapSize, directionalLightShadow.shadowIntensity, directionalLightShadow.shadowBias, directionalLightShadow.shadowRadius, vDirectionalShadowCoord[ i ] ) : 1.0;';

const RE_DIRECT_LINE = 'RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );';

/** Width of the blend at the rim of a shadow box, in shadow-map UV. Shared with the fade in scene.js. */
export const SHADOW_EDGE = '0.14';

const MIN_SUN_HEIGHT = 0.2;     // sunDir.y below which the shadow box is not stretched any further

export function patchShadowCascade() {
  const src = THREE.ShaderChunk.lights_fragment_begin;
  if (src.includes('_nearW')) return true;
  if (!src.includes(DIR_SHADOW_LINE)) { console.warn('far shadow: three.js light chunk changed, cascade disabled'); return false; }
  THREE.ShaderChunk.lights_fragment_begin = src.replace(DIR_SHADOW_LINE, `
		#if ( UNROLLED_LOOP_INDEX == 0 ) && ( NUM_DIR_LIGHT_SHADOWS == 2 )
		if ( directLight.visible && receiveShadow ) {
			// near = 1 - w * dark(near map); add the missing (1 - w) share from the far map
			float _near = getShadow( directionalShadowMap[ 0 ], directionalLightShadow.shadowMapSize, directionalLightShadow.shadowIntensity, directionalLightShadow.shadowBias, directionalLightShadow.shadowRadius, vDirectionalShadowCoord[ 0 ] );
			vec2 _nuv = vDirectionalShadowCoord[ 0 ].xy / vDirectionalShadowCoord[ 0 ].w;
			vec2 _ne = min( _nuv, 1.0 - _nuv );
			float _nearW = smoothstep( 0.0, ${SHADOW_EDGE}, min( _ne.x, _ne.y ) );
			if ( _nearW < 0.999 ) {
				float _far = getShadow( directionalShadowMap[ 1 ], directionalLightShadows[ 1 ].shadowMapSize, directionalLightShadows[ 1 ].shadowIntensity, directionalLightShadows[ 1 ].shadowBias, directionalLightShadows[ 1 ].shadowRadius, vDirectionalShadowCoord[ 1 ] );
				_near -= ( 1.0 - _nearW ) * ( 1.0 - _far );
			}
			directLight.color *= clamp( _near, 0.0, 1.0 );
		}
		#elif !( ( UNROLLED_LOOP_INDEX == 1 ) && ( NUM_DIR_LIGHT_SHADOWS == 2 ) )
		${DIR_SHADOW_LINE}
		#endif`);
  // light 1 only carries the far map: shading it would cost a second BRDF multiplied by zero
  const chunk = THREE.ShaderChunk.lights_fragment_begin, at = chunk.indexOf(RE_DIRECT_LINE, chunk.indexOf('_nearW'));
  if (at >= 0) {
    THREE.ShaderChunk.lights_fragment_begin = `${chunk.slice(0, at)}
		#if !( ( UNROLLED_LOOP_INDEX == 1 ) && ( NUM_DIR_LIGHT_SHADOWS == 2 ) )
		${RE_DIRECT_LINE}
		#endif${chunk.slice(at + RE_DIRECT_LINE.length)}`;
  }
  return true;
}

const DEPTH_BIAS = 0.75;   // metres

export function createFarShadow(renderer, scene) {
  const light = new THREE.DirectionalLight(0xffffff, 0);
  light.castShadow = true;
  light.visible = false;
  light.shadow.autoUpdate = false;
  light.shadow.normalBias = 0.12;
  light.shadow.radius = 1.4;
  scene.add(light, light.target);

  const probe = new THREE.PerspectiveCamera(10, 1, 0.1, 1);   // the refresh needs a camera, not a picture
  const probeRT = new THREE.WebGLRenderTarget(4, 4);
  const centre = new THREE.Vector2(1e9, 1e9);
  let opts = null, size = 0, distance = 420;

  /** o: { group, radius, follow (metres moved before a refresh, 0 = fixed at the origin), home? (centre stays at the origin within this many metres), prepare?(on, x, z, reach) } or null */
  function setMap(o) { opts = o; centre.set(1e9, 1e9); apply(); }
  /** How far back the sun camera stands: far enough that the tallest roofs stay in front of its near plane. */
  function setDistance(d) { if (d === distance) return; distance = d; centre.set(1e9, 1e9); apply(); }
  function setSize(n) { if (n === size) return; size = n; centre.set(1e9, 1e9); apply(); }
  function apply() {
    light.visible = size > 0 && !!opts;
    if (!light.visible) {
      if (light.shadow.map) { light.shadow.map.dispose(); light.shadow.map = null; }
      return;
    }
    const sh = light.shadow, r = opts.radius;
    if (sh.mapSize.x !== size) { sh.mapSize.set(size, size); if (sh.map) { sh.map.dispose(); sh.map = null; } }
    Object.assign(sh.camera, { left: -r, right: r, top: r, bottom: -r, near: 20, far: distance * 2 });
    sh.bias = -DEPTH_BIAS / (distance * 2 - 20);
    sh.camera.updateProjectionMatrix();
  }

  /** Re-renders the map if it is stale. Actors are hidden: a static map would freeze their shadows in place. */
  function update(camera, sunDir, sun, level) {
    if (!light.visible) return;
    const eye = camera.position, away = opts.follow && !(Math.max(Math.abs(eye.x), Math.abs(eye.z)) < (opts.home || 0));
    const x = away ? eye.x : 0, z = away ? eye.z : 0, y = level(x, z);
    light.shadow.intensity = sun.shadow.intensity;
    if (Math.hypot(x - centre.x, z - centre.y) <= (opts.follow || 1)) return;
    centre.set(x, z);
    light.target.position.set(x, y, z);
    light.position.set(x + sunDir.x * distance, y + sunDir.y * distance, z + sunDir.z * distance);
    light.updateMatrixWorld(); light.target.updateMatrixWorld();

    const hidden = scene.children.filter((c) => c !== opts.group && !c.isLight && c.visible);
    const sunAuto = sun.shadow.autoUpdate, sunNeeds = sun.shadow.needsUpdate, prev = renderer.getRenderTarget();
    for (const c of hidden) c.visible = false;
    // a low sun stretches the square shadow box along the ground: this is the distance to its far corner
    const reach = Math.hypot(opts.radius, opts.radius / Math.max(sunDir.y, MIN_SUN_HEIGHT));
    if (opts.prepare) opts.prepare(true, x, z, reach);
    sun.shadow.autoUpdate = false; sun.shadow.needsUpdate = false;
    light.shadow.needsUpdate = true;
    probe.position.set(x, 900, z); probe.lookAt(x, 2000, z); probe.updateMatrixWorld();
    try {
      renderer.setRenderTarget(probeRT);
      renderer.render(scene, probe);
    } finally {
      renderer.setRenderTarget(prev);
      sun.shadow.autoUpdate = sunAuto; sun.shadow.needsUpdate = sunNeeds;
      if (opts.prepare) opts.prepare(false);
      for (const c of hidden) c.visible = true;
    }
  }

  return { light, setMap, setSize, setDistance, update, invalidate: () => centre.set(1e9, 1e9), get active() { return light.visible && !!light.shadow.map; } };
}
