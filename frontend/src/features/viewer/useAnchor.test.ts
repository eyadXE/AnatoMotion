import { describe, expect, it } from 'vitest';
import * as THREE from 'three';
import type { Anchor } from '../../input/protocol';
import { anchorMatrix, CV_TO_THREE, verticalFov } from './useAnchor';

function anchor(patch: Partial<Anchor> = {}): Anchor {
  return {
    source: 'card',
    id: null,
    position: [0, 0, 0.6],
    quaternion: [0, 0, 0, 1],
    sizeM: 0.12,
    conf: 1,
    organ: 'heart',
    ...patch,
  };
}

function place(a: Anchor, sizeM = 0.12): THREE.Vector3 {
  const m = anchorMatrix(a, sizeM, new THREE.Matrix4());
  return new THREE.Vector3().setFromMatrixPosition(m);
}

describe('OpenCV to three.js', () => {
  it('puts a marker in front of the camera in front of the camera', () => {
    // OpenCV: +Z goes into the scene. three.js: the camera looks down -Z.
    // So 0.6 m away must become z = -0.6, not +0.6.
    expect(place(anchor({ position: [0, 0, 0.6] })).z).toBeCloseTo(-0.6, 5);
  });

  it('keeps left on the left', () => {
    expect(place(anchor({ position: [-0.1, 0, 0.6] })).x).toBeCloseTo(-0.1, 5);
    expect(place(anchor({ position: [0.1, 0, 0.6] })).x).toBeCloseTo(0.1, 5);
  });

  it('turns "below the camera" into "below the camera"', () => {
    // OpenCV's +Y points down; three.js's points up.
    expect(place(anchor({ position: [0, 0.1, 0.6] })).y).toBeCloseTo(-0.1, 5);
    expect(place(anchor({ position: [0, -0.1, 0.6] })).y).toBeCloseTo(0.1, 5);
  });

  it('does not mirror the object', () => {
    // A negative determinant would mean a reflection: text backwards, a left
    // ventricle on the right. The flip of two axes must keep it positive.
    const m = anchorMatrix(anchor(), 0.12, new THREE.Matrix4());
    expect(m.determinant()).toBeGreaterThan(0);
    expect(CV_TO_THREE.determinant()).toBeGreaterThan(0);
  });

  it('preserves how far the card is turned', () => {
    // decompose, not setFromRotationMatrix: the matrix carries the life-size
    // scale, and reading a rotation straight out of a scaled matrix is wrong.
    const rotationOf = (a: Anchor) => {
      const q = new THREE.Quaternion();
      anchorMatrix(a, 0.12, new THREE.Matrix4()).decompose(new THREE.Vector3(), q, new THREE.Vector3());
      return q;
    };
    const turn = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI / 6);
    const turned = rotationOf(anchor({ quaternion: [turn.x, turn.y, turn.z, turn.w] }));
    expect(turned.angleTo(rotationOf(anchor()))).toBeCloseTo(Math.PI / 6, 3);
  });
});

describe('life size', () => {
  it('scales the model so it spans its real size', () => {
    // Models are normalised to a unit-radius sphere, so they span 2 units.
    const m = anchorMatrix(anchor(), 0.12, new THREE.Matrix4());
    const scale = new THREE.Vector3().setFromMatrixScale(m);
    expect(scale.x).toBeCloseTo(0.06, 6); // 0.12 m across 2 units
    expect(scale.x).toBeCloseTo(scale.y, 6);
    expect(scale.y).toBeCloseTo(scale.z, 6);
  });

  it('makes a bigger organ bigger', () => {
    const heart = new THREE.Vector3().setFromMatrixScale(anchorMatrix(anchor(), 0.12, new THREE.Matrix4()));
    const lungs = new THREE.Vector3().setFromMatrixScale(anchorMatrix(anchor(), 0.26, new THREE.Matrix4()));
    expect(lungs.x).toBeGreaterThan(heart.x);
  });

  it('never collapses to zero', () => {
    const scale = new THREE.Vector3().setFromMatrixScale(anchorMatrix(anchor(), 0, new THREE.Matrix4()));
    expect(scale.x).toBeGreaterThan(0);
  });
});

describe('field of view', () => {
  it('converts horizontal to vertical for a wide frame', () => {
    // 16:9 is wider than tall, so the vertical angle is the smaller one.
    expect(verticalFov(60, 16 / 9)).toBeLessThan(60);
  });

  it('leaves a square frame alone', () => {
    expect(verticalFov(60, 1)).toBeCloseTo(60, 6);
  });

  it('gives a wider vertical angle on a tall frame', () => {
    expect(verticalFov(60, 0.5)).toBeGreaterThan(60);
  });

  it('survives a zero-height frame instead of returning NaN', () => {
    expect(Number.isFinite(verticalFov(60, 0))).toBe(true);
  });
});
