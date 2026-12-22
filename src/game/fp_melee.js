// First-person hold and swing for the knife, tomahawk and longsword. Works on both soldier rigs: the weapon stays in the
// right hand, and the arm is solved so that hand sits where the pose below puts it in front of the camera.
import * as THREE from 'three';
import { clamp, lerp, smooth } from '../core/util.js';

// Camera-space grip position (x right, y up, -z forward) and rotation (x, y, z in YXZ order; x tips the blade up).
const POSE = {
  knife: { rest: [0.15, -0.15, -0.40, 0.80, 0.30, 0.25], windUp: [0.22, -0.06, -0.33, 1.25, -0.20, -0.45], strike: [-0.10, -0.13, -0.48, 0.50, 0.75, 0.80] },
  axe: { rest: [0.17, -0.19, -0.42, 1.05, 0.25, 0.22], windUp: [0.22, -0.03, -0.34, 1.75, -0.05, -0.30], strike: [-0.05, -0.20, -0.48, 0.40, 0.35, 0.55] },
  sword: { rest: [0.18, -0.21, -0.44, 1.05, 0.30, 0.35], windUp: [0.25, -0.05, -0.36, 1.60, -0.25, -0.50], strike: [-0.12, -0.18, -0.48, 0.40, 0.70, 0.95] },
};
const SPRINT = [0.20, -0.25, -0.36, 0.55, 0.45, 0.10];
const LEFT_HAND = [-0.24, -0.46, -0.22];     // the free hand waits below the picture
const WIND_UP_END = 0.5, STRIKE_END = 1.2;   // as fractions of the weapon's hitAt
const ELBOW_OUT = 0.75;

const _euler = new THREE.Euler(), _q = new THREE.Quaternion(), _arm = new THREE.Quaternion();
const _pos = new THREE.Vector3(), _offset = new THREE.Vector3(), _scale = new THREE.Vector3(), _one = new THREE.Vector3(1, 1, 1);
const _m = new THREE.Matrix4(), _toChest = new THREE.Matrix4();

const mix = (a, b, k) => a.map((v, i) => lerp(v, b[i], k));

/** The pose t seconds into a swing (t < 0: not swinging). */
function swingPose({ rest, windUp, strike }, def, t) {
  if (t < 0) return rest;
  const a = def.hitAt * WIND_UP_END, b = def.hitAt * STRIKE_END;
  if (t < a) return mix(rest, windUp, smooth(t / a));
  if (t < b) return mix(windUp, strike, smooth((t - a) / (b - a)));
  return mix(strike, rest, smooth(clamp((t - b) / (def.swing - b), 0, 1)));
}

/** Third person: the weapon goes back to the plain mount the animation clips expect. */
export function releaseMelee(sd) { sd.handMount.quaternion.identity(); }

/** o: { def, t (seconds into the swing, -1 idle), raise (1 = still being drawn), sprint, bob, breath, sway: [x, y], dip } */
export function holdMelee(sd, cam, o) {
  const base = POSE[o.def.id];
  if (!base) return;
  const calm = o.t < 0 ? 1 : 0.25;
  const [x, y, z, rx, ry, rz] = mix(swingPose(base, o.def, o.t), SPRINT, o.t < 0 ? o.sprint : 0);
  const bob = Math.sin(sd.phase) * o.bob, step = Math.abs(Math.cos(sd.phase)) * o.bob;
  _pos.set(
    x + (bob * 0.012 + Math.sin(o.breath * 1.35) * 0.0025 + o.sway[0] * 0.38) * calm,
    y + (-step * 0.014 + Math.sin(o.breath * 2.7) * 0.002 + o.sway[1] * 0.32 + o.dip * 0.45) * calm - 0.24 * o.raise,
    z,
  );
  _euler.set(rx - 0.6 * o.raise + o.sway[1] * 0.75 * calm, ry + o.sway[0] * 0.9 * calm, rz + bob * 0.03, 'YXZ');

  // camera space -> chest space, where the arms are solved
  sd.root.updateMatrixWorld(true);
  _toChest.copy(sd.b.chest.matrixWorld).invert().multiply(cam.matrixWorld);
  _m.compose(_pos, _q.setFromEuler(_euler), _one).premultiply(_toChest).decompose(_pos, _q, _scale);
  if (sd.meleeHand) {
    _q.multiply(sd.meleeHand);           // from here on the hand's orientation, not the weapon's
    sd.handMount.quaternion.copy(sd.meleeHand).invert();
  }
  _pos.sub(_offset.copy(sd.handMount.position).applyQuaternion(_q));
  sd._ik('R', _pos.x, _pos.y, _pos.z, ELBOW_OUT);
  _arm.copy(sd.b.armR.quaternion).multiply(sd.b.foreR.quaternion).invert();
  sd.b.handR.quaternion.copy(_arm).multiply(_q);

  _pos.set(...LEFT_HAND).applyMatrix4(_toChest);
  sd._ik('L', _pos.x, _pos.y, _pos.z, -ELBOW_OUT);
}
