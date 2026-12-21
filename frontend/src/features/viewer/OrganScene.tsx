import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { useEffect, useMemo, useRef, type MutableRefObject } from 'react';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { contentUrl, SYSTEM_COLOR_VAR, type OrganContent, type Part } from '../../core/content';
import { useApp } from '../../core/store';
import { anchorMatrix, useAnchorRef, verticalFov } from './useAnchor';
import { buildPlaceholder } from './placeholder';
import { PITCH_LIMIT, RESET_MS, useViewer } from './viewerStore';

/** What the screen needs from the 3D scene, outside the R3F render loop. */
export interface SceneApi {
  pick: (clientX: number, clientY: number) => string | null;
  /** Screen position (client px) of a part's centre, for the floating label. */
  partScreen: (partId: string) => { x: number; y: number } | null;
}

const ACCENT = new THREE.Color('#2DD4BF');
const NEUTRAL = new THREE.Color('#8C96AA');
const FADE = 0.35; // other parts fade to 35 % when one is selected
const GHOST = 0.12; // shells in "Show inside" view
const BASE_FOV = 40;
/**
 * Standing still in the AR view, the organ is drawn this far left of centre (a
 * share of the width) and this much further away: the person looking at the
 * screen is in the middle of the camera picture, and wants to see both.
 */
const ASIDE_SHIFT = 0.25;
const ASIDE_DISTANCE = 1.35;
//: Must match `ar.fov_deg` in backend/config/default.yaml, or the organ drifts
//: off the marker towards the edges of the frame.
const CAMERA_FOV_DEG = 60;

function cssColor(varName: string): THREE.Color {
  const v = getComputedStyle(document.documentElement).getPropertyValue(varName).trim();
  return new THREE.Color(v || '#cccccc');
}

interface PartMeshes {
  part: Part;
  meshes: THREE.Mesh[];
  materials: THREE.MeshStandardMaterial[];
  center: THREE.Vector3;
}

function prepare(root: THREE.Object3D, content: OrganContent): { parts: Map<string, PartMeshes>; pickables: THREE.Mesh[] } {
  // centre and scale to a unit-radius sphere
  const box = new THREE.Box3().setFromObject(root);
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  const scale = 2 / Math.max(size.x, size.y, size.z, 1e-6);
  root.position.sub(center.multiplyScalar(scale));
  root.scale.setScalar(scale);
  root.updateMatrixWorld(true);

  const base = cssColor(SYSTEM_COLOR_VAR[content.organ.system]);
  const parts = new Map<string, PartMeshes>();
  const pickables: THREE.Mesh[] = [];
  for (const p of content.parts) parts.set(p.id, { part: p, meshes: [], materials: [], center: new THREE.Vector3() });
  root.traverse((obj) => {
    if (!(obj instanceof THREE.Mesh)) return;
    const part = content.byMesh.get(obj.name);
    if (!part) {
      // a mesh with no part entry is non-interactive (no misleading hover)
      obj.material = new THREE.MeshStandardMaterial({ color: NEUTRAL, roughness: 0.8, transparent: true, opacity: 0.5 });
      return;
    }
    const entry = parts.get(part.id)!;
    // vary hue and lightness per part so neighbours are distinguishable
    const i = content.parts.indexOf(part);
    const color = base.clone().offsetHSL(((i * 0.618) % 1) * 0.16 - 0.08, -0.05, ((i % 3) - 1) * 0.08);
    const mat = new THREE.MeshStandardMaterial({ color, roughness: 0.55, metalness: 0.05, transparent: true, side: THREE.DoubleSide });
    obj.material = mat;
    obj.userData.partId = part.id;
    entry.meshes.push(obj);
    entry.materials.push(mat);
    pickables.push(obj);
  });
  for (const entry of parts.values()) {
    const b = new THREE.Box3();
    for (const m of entry.meshes) b.expandByObject(m);
    if (!b.isEmpty()) b.getCenter(entry.center);
  }
  return { parts, pickables };
}

function Model({
  content,
  apiRef,
  ar,
  aside,
}: {
  content: OrganContent;
  apiRef: MutableRefObject<SceneApi | null>;
  ar: boolean;
  aside: boolean;
}) {
  const { camera, gl, size } = useThree();
  const anchorRef = useAnchorRef(ar);
  const arMatrix = useMemo(() => new THREE.Matrix4(), []);
  const group = useRef<THREE.Group>(null);
  const state = useRef<{ parts: Map<string, PartMeshes>; pickables: THREE.Mesh[] } | null>(null);
  const raycaster = useMemo(() => new THREE.Raycaster(), []);

  useEffect(() => {
    let cancelled = false;
    const holder = group.current!;
    const mount = (root: THREE.Object3D) => {
      if (cancelled) return;
      // Measured *before* it joins the scene. In AR the holder is already
      // shrunk to life size and sitting on the card, so measuring inside it
      // gave a freshly swapped organ a wildly wrong size and place.
      const prepared = prepare(root, content);
      holder.clear();
      holder.add(root);
      state.current = prepared;
    };
    if (content.organ.model) {
      new GLTFLoader().load(
        contentUrl(content.organ.model),
        (gltf) => mount(gltf.scene),
        undefined,
        () => mount(buildPlaceholder(content.organ.placeholder, content.parts)),
      );
    } else {
      mount(buildPlaceholder(content.organ.placeholder, content.parts));
    }
    return () => {
      cancelled = true;
      holder.clear();
      state.current = null;
    };
  }, [content]);

  // picking + label positions, available to the DOM layer
  useEffect(() => {
    const ndc = new THREE.Vector2();
    const inside = () => useViewer.getState().inside;
    apiRef.current = {
      pick: (cx, cy) => {
        const s = state.current;
        if (!s) return null;
        const r = gl.domElement.getBoundingClientRect();
        ndc.set(((cx - r.left) / r.width) * 2 - 1, -((cy - r.top) / r.height) * 2 + 1);
        raycaster.setFromCamera(ndc, camera);
        const targets = inside() ? s.pickables.filter((m) => !s.parts.get(m.userData.partId)?.part.shell) : s.pickables;
        const hit = raycaster.intersectObjects(targets, false)[0];
        return (hit?.object.userData.partId as string | undefined) ?? null;
      },
      partScreen: (id) => {
        const p = state.current?.parts.get(id);
        if (!p) return null;
        const v = p.center.clone();
        group.current?.localToWorld(v);
        v.project(camera);
        const r = gl.domElement.getBoundingClientRect();
        return { x: r.left + ((v.x + 1) / 2) * r.width, y: r.top + ((1 - v.y) / 2) * r.height };
      },
    };
    return () => {
      apiRef.current = null;
    };
  }, [apiRef, camera, gl, raycaster]);

  // camera rig with damping + material states, every frame
  const cur = useRef({ yaw: 0, pitch: 0, zoom: 1, init: false });
  useFrame((_, dt) => {
    const v = useViewer.getState();
    const app = useApp.getState();

    if (ar) {
      /**
       * Following the card: the virtual camera *is* the real camera. It sits at the origin
       * looking down -Z with the webcam's own field of view, and the organ is
       * placed by the anchor pose rather than orbited.
       */
      const perspective = camera as THREE.PerspectiveCamera;
      if (perspective.view?.enabled) perspective.clearViewOffset();
      const fov = verticalFov(CAMERA_FOV_DEG, size.width / Math.max(size.height, 1));
      if (Math.abs(perspective.fov - fov) > 0.01) {
        perspective.fov = fov;
        perspective.updateProjectionMatrix();
      }
      camera.position.set(0, 0, 0);
      camera.rotation.set(0, 0, 0);

      const anchor = anchorRef.current;
      const g = group.current;
      if (g) {
        const vw = useViewer.getState();
        if (anchor && (!anchor.organ || anchor.organ === content.organ.id)) {
          anchorMatrix(anchor, (content.organ.realSizeM ?? 0.15) * vw.arScale, arMatrix, vw.arFlip);
          g.visible = true;
          g.matrixAutoUpdate = false;
          // Ease towards the new pose: a raw per-frame pose is jittery, and an
          // organ that twitches reads as broken rather than as tracked.
          const k = Math.min(1, dt * 14);
          const current = g.matrix.elements;
          const target = arMatrix.elements;
          for (let i = 0; i < 16; i++) current[i] = (current[i] ?? 0) + ((target[i] ?? 0) - (current[i] ?? 0)) * k;
          g.matrixWorldNeedsUpdate = true;
        } else {
          // Nothing to anchor to, or the card is for an organ still loading:
          // show the room, not a floating organ and never the wrong one.
          g.visible = false;
        }
      }
      applyMaterials(state.current, v, app, dt);
      return;
    }

    const g = group.current;
    if (g && !g.matrixAutoUpdate) {
      // Returning from AR: hand the transform back to the orbit rig.
      g.matrixAutoUpdate = true;
      g.visible = true;
      g.position.set(0, 0, 0);
      g.quaternion.identity();
      g.scale.setScalar(1);
      const perspective = camera as THREE.PerspectiveCamera;
      perspective.fov = BASE_FOV;
      perspective.updateProjectionMatrix();
    }

    // Moving the *view* rather than the organ: it still turns about its own
    // middle, and picking a structure still works, because both go through the
    // camera's projection.
    const lens = camera as THREE.PerspectiveCamera;
    if (aside) {
      const shift = Math.round(size.width * ASIDE_SHIFT);
      if (!lens.view?.enabled || lens.view.offsetX !== shift || lens.view.fullHeight !== size.height) {
        lens.setViewOffset(size.width, size.height, shift, 0, size.width, size.height);
      }
    } else if (lens.view?.enabled) {
      lens.clearViewOffset();
    }

    if (v.autoRotate) useViewer.setState({ yaw: v.yaw + dt * 20 });

    let yaw = v.yaw;
    let pitch = v.pitch;
    if (v.reset) {
      // animate back to the default view over 400 ms (ease in-out)
      const t = Math.min(1, (performance.now() - v.reset.at) / RESET_MS);
      const e = t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
      yaw = v.reset.yaw + (v.defaults.yaw - v.reset.yaw) * e;
      pitch = v.reset.pitch + (v.defaults.pitch - v.reset.pitch) * e;
      if (t >= 1) useViewer.setState({ yaw: v.defaults.yaw, pitch: v.defaults.pitch, reset: null });
    }
    const c = cur.current;
    const k = c.init ? 1 - Math.exp(-dt * 10) : 1;
    c.init = true;
    c.yaw += (yaw - c.yaw) * k;
    c.pitch += (Math.max(-PITCH_LIMIT, Math.min(PITCH_LIMIT, pitch)) - c.pitch) * k;
    c.zoom += (v.zoom - c.zoom) * k;
    const dist = (content.organ.defaultCamera.distance * (aside ? ASIDE_DISTANCE : 1)) / c.zoom;
    const yr = THREE.MathUtils.degToRad(c.yaw);
    const pr = THREE.MathUtils.degToRad(c.pitch);
    camera.position.set(dist * Math.cos(pr) * Math.sin(yr), dist * Math.sin(pr), dist * Math.cos(pr) * Math.cos(yr));
    camera.lookAt(0, 0, 0);

    applyMaterials(state.current, v, app, dt);
  });

  return <group ref={group} />;
}

/** Selection fade, "show inside" ghosting and hover glow. Shared by both views. */
function applyMaterials(
  s: { parts: Map<string, PartMeshes> } | null,
  v: { inside: boolean },
  app: { selectedPart: string | null; hoveredPart: string | null },
  dt: number,
): void {
  if (!s) return;
  const sel = app.selectedPart;
  const hov = app.hoveredPart;
  for (const [id, p] of s.parts) {
    const ghost = v.inside && p.part.shell;
    const target = ghost ? GHOST : sel && sel !== id ? FADE : 1;
    const glow = id === sel ? 0.3 : id === hov ? 0.2 : 0;
    for (const m of p.materials) {
      m.opacity += (target - m.opacity) * Math.min(1, dt * 12);
      m.depthWrite = m.opacity > 0.95;
      m.emissive.copy(ACCENT).multiplyScalar(glow);
    }
  }
}

export function OrganScene({
  content,
  apiRef,
  ar = false,
  aside = false,
}: {
  content: OrganContent;
  apiRef: MutableRefObject<SceneApi | null>;
  /** Phase IV item 3: place the organ on the organ card instead of orbiting it. */
  ar?: boolean;
  /** Draw it left of centre, leaving the middle of the picture to the person. */
  aside?: boolean;
}) {
  return (
    <Canvas camera={{ fov: BASE_FOV, near: 0.02, far: 50, position: [0, 0, 3] }} dpr={[1, 1.5]} gl={{ antialias: true, alpha: true }}>
      <hemisphereLight args={['#dfe8ff', '#1b2236', 0.9]} />
      <directionalLight position={[2.5, 3, 4]} intensity={1.6} />
      <directionalLight position={[-3, 1, -4]} intensity={1.1} color="#9fdcff" />
      <directionalLight position={[0, -3, 2]} intensity={0.35} />
      <Model content={content} apiRef={apiRef} ar={ar} aside={aside} />
    </Canvas>
  );
}
