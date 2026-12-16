/** Wire format of protocol v1 (SPEC §6.2). Only the adapter imports this. */

import type { GestureName, GesturePhase } from './types';

export const PROTOCOL_VERSION = 1;

export type TrackState = 'ok' | 'low' | 'lost';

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
  step: 'pen' | 'hand' | 'corners';
  status: 'waiting' | 'ok' | 'fail';
  detail?: string;
  corner?: 'tl' | 'br';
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

export type ServerMsg = FrameMsg | GestureMsg | CalibrationMsg | StatusMsg | AwarenessMsg;

export type ClientMsg =
  | { v: 1; type: 'settings'; dominantHand?: 'left' | 'right'; mode?: 'pen_hand' | 'hand_only'; smoothing?: 'low' | 'medium' | 'high'; penDetector?: 'auto' | 'color' | 'yolo' }
  | { v: 1; type: 'calibrate'; action: 'start' | 'corner' | 'reset'; corner?: 'tl' | 'br'; screen?: { x: number; y: number } }
  | { v: 1; type: 'context'; screen: string; activeBindings: GestureName[] };

const SERVER_TYPES = new Set(['frame', 'gesture', 'calibration', 'status', 'awareness']);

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
