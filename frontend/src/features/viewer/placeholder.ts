/**
 * Placeholder mode (SPEC §8.2): procedural primitives whose mesh names match
 * the part manifests, so UI and interaction work without the final GLB.
 */
import * as THREE from 'three';
import type { Part } from '../../core/content';

function capsule(name: string, r: number, len: number, pos: [number, number, number], rot: [number, number, number] = [0, 0, 0]) {
  const m = new THREE.Mesh(new THREE.CapsuleGeometry(r, len, 8, 24));
  m.name = name;
  m.position.set(...pos);
  m.rotation.set(...rot);
  return m;
}

/** Upper arm, anterior view: humerus with deltoid, biceps, brachialis and triceps. */
function arm(): THREE.Group {
  const g = new THREE.Group();
  g.add(capsule('arm_humerus', 0.07, 1.7, [0, 0, 0]));
  const deltoid = new THREE.Mesh(new THREE.SphereGeometry(0.34, 32, 24, 0, Math.PI * 2, 0, Math.PI * 0.62));
  deltoid.name = 'arm_deltoid';
  deltoid.position.set(0, 0.55, 0); // dome capping the top of the humerus (shoulder)
  deltoid.scale.set(0.9, 0.85, 0.9);
  g.add(deltoid);
  g.add(capsule('arm_biceps_brachii', 0.15, 0.85, [0, -0.05, 0.17]));
  g.add(capsule('arm_brachialis', 0.13, 0.55, [0.06, -0.38, 0.09]));
  g.add(capsule('arm_triceps_brachii', 0.17, 0.95, [0, 0, -0.17]));
  return g;
}

/** Generic fallback: one labelled sphere per part, in a ring. */
function ring(parts: Part[]): THREE.Group {
  const g = new THREE.Group();
  parts.forEach((p, i) => {
    const a = (i / parts.length) * Math.PI * 2;
    const m = new THREE.Mesh(new THREE.SphereGeometry(0.22, 24, 16));
    m.name = p.meshNames[0] ?? p.id;
    m.position.set(Math.cos(a) * 0.8, Math.sin(a) * 0.8, 0);
    g.add(m);
  });
  return g;
}

export function buildPlaceholder(kind: string | undefined, parts: Part[]): THREE.Group {
  return kind === 'arm' ? arm() : ring(parts);
}
