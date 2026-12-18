/**
 * Turning an AR anchor pose into a three.js transform (Phase IV item 3).
 *
 * ## The coordinate flip
 *
 * The vision service works in **OpenCV camera coordinates**: origin at the
 * camera, +X right, +Y **down**, +Z into the scene. three.js uses +X right,
 * +Y **up**, +Z **towards the viewer**. Two axes are flipped.
 *
 * Getting this wrong is the classic way an AR overlay ends up mirrored or
 * upside-down, so it is done once, here, as a matrix premultiply rather than by
 * hand-flipping quaternion components:
 *
 * ```
 *   p_three = F · p_cv      where F = diag(1, -1, -1)
 *   object → camera is M,   so object → three is F · M
 * ```
 *
 * ## Life size
 *
 * Every model is normalised to a unit-radius sphere when it loads, so it spans
 * **2 units**. To draw a real heart at its real 12 cm, the scale is
 * `realSizeM / 2`. That is what makes the organ appear the size it actually is
 * when it sits on the marker, which is worth more to an anatomy class than a
 * tidy fit.
 *
 * ## Field of view
 *
 * The virtual camera must see the world the way the real one does, or the organ
 * slides off the marker as it moves towards the edge of the frame. The config
 * gives a **horizontal** field of view; three.js wants a **vertical** one.
 */
import { useEffect, useRef, type MutableRefObject } from 'react';
import * as THREE from 'three';
import { vision } from '../../input';
import type { Anchor } from '../../input/protocol';

/** Flips Y and Z: OpenCV camera space to three.js camera space. */
export const CV_TO_THREE = new THREE.Matrix4().makeScale(1, -1, -1);

/**
 * Fill `out` with the object-to-three transform for `anchor`.
 *
 * `modelSizeM` is the organ's real longest dimension; the model spans 2 units,
 * so the scale is half of it.
 */
export function anchorMatrix(
  anchor: Anchor,
  modelSizeM: number,
  out: THREE.Matrix4,
  flip = false,
): THREE.Matrix4 {
  const position = new THREE.Vector3(...anchor.position);
  const quaternion = new THREE.Quaternion(...anchor.quaternion);
  const scale = Math.max(1e-4, modelSizeM / 2);
  if (flip) {
    // Reflect the placement left-right. The camera image is a selfie view and
    // the 3D scene is not, and which of the two the organ should agree with
    // depends on the webcam and on which way round it is mounted. The maths
    // here cannot know that, and the difference is obvious the moment you see
    // it, so it is a button rather than a guess - see MIRROR in ViewTools.
    position.x = -position.x;
    quaternion.y = -quaternion.y;
    quaternion.z = -quaternion.z;
  }
  out.compose(position, quaternion, new THREE.Vector3(scale, scale, scale));
  return out.premultiply(CV_TO_THREE);
}

/** three.js wants a vertical field of view; the camera config gives horizontal. */
export function verticalFov(horizontalFovDeg: number, aspect: number): number {
  const half = THREE.MathUtils.degToRad(horizontalFovDeg) / 2;
  return THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(half) / Math.max(aspect, 1e-6)));
}

/**
 * Latest anchor pose, in a ref.
 *
 * A pose arrives with every camera frame. Putting it in React state would
 * re-render the viewer 30 times a second; the render loop reads the ref.
 */
export function useAnchorRef(enabled: boolean): MutableRefObject<Anchor | null> {
  const ref = useRef<Anchor | null>(null);
  useEffect(() => {
    if (!enabled) {
      ref.current = null;
      return;
    }
    return vision.onAnchor((anchor) => {
      ref.current = anchor;
    });
  }, [enabled]);
  return ref;
}
