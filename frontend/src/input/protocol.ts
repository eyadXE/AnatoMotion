/** Wire format of protocol v1 (SPEC §6.2). Only the adapter imports this. */

import type { GestureName, GesturePhase } from './types';

export const PROTOCOL_VERSION = 1;

export type TrackState = 'ok' | 'low' | 'lost';

/**
 * Where the AR object should sit (Phase IV item 3), in **OpenCV camera
 * coordinates**: origin at the camera, +X right, +Y **down**, +Z into the
 * scene, in metres. three.js uses +Y up and +Z towards the viewer, so the
 * browser flips two axes - see `useAnchor.ts`.
 */
export interface Anchor {
  /** Always 'card': the organ card is the only anchor. */
  source: 'card';
  id: number | null;
  position: [number, number, number];
  quaternion: [number, number, number, number];
  /** The card's real height, in metres: what makes the organ life-size. */
  sizeM: number;
  conf: number;
  /** Which organ card the pose sits on, so the viewer can show that organ. */
  organ: string | null;
}

export interface FrameMsg {
  v: 1;
  type: 'frame';
  ts: number;
  pointer: { x: number; y: number; src: 'pen' | 'finger'; conf: number } | null;
  ndh: { present: boolean; pose: 'open' | 'fist' | 'pinch' | 'thumbs_up' | 'other'; conf: number };
  tracking: { pen: TrackState; hand: TrackState; fps: number; latencyMs: number };
  zoomDelta: number;
  rotateDelta: { dx: number; dy: number };
  scrollDelta: number;
  /** Present only while the AR view is on; null when nothing is in view. */
  anchor?: Anchor | null;
}

export interface GestureMsg {
  v: 1;
  type: 'gesture';
  ts: number;
  name: GestureName;
  phase: GesturePhase;
  progress?: number;
}

export interface CalibrationMsg {
  v: 1;
  type: 'calibration';
  step: 'pen' | 'hand' | 'corners' | 'gaze';
  status: 'waiting' | 'ok' | 'fail';
  detail?: string;
  corner?: 'tl' | 'br';
  /** Phase IV item 8: the fitted gaze mapping, returned by `gaze_fit`. */
  weights?: number[][];
  /** How far the fit lands from the dots, as a fraction of the screen. */
  error?: number;
}

/** Expression states (Phase IV item 7). Measurements of facial movement, not emotions. */
export type Expression = 'engaged' | 'happy' | 'sad' | 'confused' | 'frustrated' | 'tired';

/**
 * Expression and gaze (Phase IV items 7 and 8), from the shared face pipeline.
 *
 * Separate from `awareness` because the gaze point moves continuously, while
 * `awareness` is only sent when a signal changes.
 */
export interface FaceMsg {
  v: 1;
  type: 'face';
  ts: number;
  present: boolean;
  expression: Expression;
  confidence: number;
  /** Fraction of the recent window with the eyes closed (drowsiness). */
  perclos: number;
  /**
   * The gaze estimate. `x`/`y` may sit outside 0..1: that is how looking away
   * from the screen is reported, and `onScreen` says it plainly.
   */
  gaze: { x: number; y: number; region: string | null; onScreen: boolean } | null;
  gazeCalibrated: boolean;
}

/**
 * An organ card recognised by our own CNN (Phase IV item 2: the object route).
 *
 * The counterpart of a `gesture` message for the other half of the comparison:
 * the gesture route reports a `hand_pump` and lands on the module list, this
 * one names a module and goes straight there.
 */
export interface CardMsg {
  v: 1;
  type: 'card';
  ts: number;
  organ: string;
  conf: number;
  /** (cx, cy, w, h) in fractions of the camera frame. */
  box: [number, number, number, number];
}

/** Strokes the $1 recognizer knows (Phase IV item 5). */
export type StrokeName = 'circle' | 'check' | 'cross' | 'question' | 'sweep_right' | 'sweep_left';

/**
 * A stroke recognised by the $1 recognizer (Phase IV item 5).
 *
 * `source` says which trajectory drew it: `pen` is the tracked **object**,
 * `hand` is the **skeleton**.
 */
export interface ActionMsg {
  v: 1;
  type: 'action';
  ts: number;
  name: StrokeName;
  source: 'pen' | 'hand';
  score: number;
  /** False for a near miss: it looked like this, but not enough to act on. */
  accepted?: boolean;
}

/**
 * Context snapshot from the vision service (Phase IV item 2).
 *
 * Called `awareness`, not `context`: `context` is already the client-to-server
 * message carrying the active screen and its gesture bindings.
 */
export interface AwarenessMsg {
  v: 1;
  type: 'awareness';
  ts: number;
  timeOfDay: 'morning' | 'afternoon' | 'evening' | 'night';
  hour: number;
  lighting: 'ok' | 'dim' | 'dark';
  tracking: 'steady' | 'unsteady' | 'lost';
  presence: 'present' | 'away';
  /** Whole minutes since this study session began. */
  sessionMinutes: number;
}

export interface StatusMsg {
  v: 1;
  type: 'status';
  camera: 'ok' | 'missing';
  models: { hands: 'ok' | 'missing'; pen: 'yolo' | 'color' | 'missing' };
  lighting: 'ok' | 'dark';
}

export type ServerMsg =
  | FrameMsg
  | GestureMsg
  | CalibrationMsg
  | StatusMsg
  | AwarenessMsg
  | ActionMsg
  | FaceMsg
  | CardMsg;

export type ClientMsg =
  | {
      v: 1;
      type: 'settings';
      dominantHand?: 'left' | 'right';
      mode?: 'pen_hand' | 'hand_only';
      smoothing?: 'low' | 'medium' | 'high';
      penDetector?: 'auto' | 'color' | 'yolo';
      /** Phase IV item 3: turns the AR anchor search and the clean camera stream on. */
      ar?: boolean;
      /** Follow the organ card, instead of the organ standing still in the picture. */
      arCard?: boolean;
    }
  | {
      v: 1;
      type: 'calibrate';
      /** `gaze*` actions are the five-dot gaze calibration (Phase IV item 8). */
      action: 'start' | 'corner' | 'reset' | 'gaze' | 'gaze_fit' | 'gaze_set' | 'gaze_reset';
      corner?: 'tl' | 'br';
      screen?: { x: number; y: number };
      /** null forgets the mapping: nobody is signed in, or they never calibrated. */
      weights?: number[][] | null;
    }
  | {
      v: 1;
      type: 'context';
      /** Item 2: ask the service to watch for an organ card on this screen. */
      watchCards?: boolean;
      screen: string;
      activeBindings: GestureName[];
      /** Strokes this screen listens for; empty means the recognizer stays idle. */
      activeStrokes: StrokeName[];
    };

const SERVER_TYPES = new Set(['frame', 'gesture', 'calibration', 'status', 'awareness', 'action', 'face', 'card']);

/** Returns the message if it is a v1 server message, otherwise null. */
export function parseServerMsg(raw: string): ServerMsg | null {
  let msg: unknown;
  try {
    msg = JSON.parse(raw);
  } catch {
    return null;
  }
  if (typeof msg !== 'object' || msg === null) return null;
  const { v, type } = msg as { v?: unknown; type?: unknown };
  if (v !== PROTOCOL_VERSION || typeof type !== 'string' || !SERVER_TYPES.has(type)) return null;
  return msg as ServerMsg;
}
