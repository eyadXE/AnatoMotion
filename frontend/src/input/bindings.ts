/**
 * Gesture bindings per screen (SPEC §6.3). The legend bar renders from these
 * and the backend only evaluates the gestures listed here, so what the legend
 * shows can never drift from what actually works.
 */
import { useEffect, useRef, useSyncExternalStore } from 'react';
import type { GestureName, StrokeName } from './types';

const STROKE_NAMES: StrokeName[] = ['circle', 'check', 'cross', 'question', 'sweep_right', 'sweep_left'];
const isStroke = (name: LegendInput): name is StrokeName => (STROKE_NAMES as string[]).includes(name);

/**
 * `point` and `dwell` are pen inputs (P1/P2): shown in the legend, not sent to
 * the backend. Stroke names (item 5) *are* sent, in `activeStrokes`, so the $1
 * recognizer only looks for the strokes this screen listens for.
 */
export type LegendInput = GestureName | StrokeName | 'point' | 'dwell';

export interface GestureBinding {
  gesture: LegendInput;
  label: string;
  /** Text before "=" in the legend, e.g. "Hold still 0.8 s". Defaults per gesture. */
  name?: string;
  handler?: () => void;
  when?: () => boolean;
}

interface Scope {
  id: number;
  modal: boolean;
  bindings: GestureBinding[];
}

let scopes: Scope[] = [];
let nextId = 1;
let snapshot: GestureBinding[] = [];
const listeners = new Set<() => void>();

function recompute(): void {
  const modal = [...scopes].reverse().find((s) => s.modal);
  snapshot = modal ? modal.bindings : scopes.filter((s) => !s.modal).flatMap((s) => s.bindings);
  for (const cb of listeners) cb();
}

export function activeBindings(): GestureBinding[] {
  return snapshot;
}

export function subscribeBindings(cb: () => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

export function useActiveBindings(): GestureBinding[] {
  return useSyncExternalStore(subscribeBindings, activeBindings);
}

/** Backend gesture names for the `context` message. */
export function activeGestureNames(): GestureName[] {
  const names = new Set<GestureName>();
  for (const b of snapshot) {
    if (b.gesture !== 'point' && b.gesture !== 'dwell' && !isStroke(b.gesture)) names.add(b.gesture);
  }
  return [...names];
}

/** Stroke names for the `context` message (item 5). Empty leaves $1 idle. */
export function activeStrokeNames(): StrokeName[] {
  const names = new Set<StrokeName>();
  for (const b of snapshot) if (isStroke(b.gesture)) names.add(b.gesture);
  return [...names];
}

/**
 * Declare the gestures a screen (or overlay) responds to. A modal scope
 * replaces everything below it while mounted.
 */
export function useBindings(bindings: GestureBinding[], opts: { modal?: boolean } = {}): void {
  const scope = useRef<Scope | null>(null);
  const sig = bindings.map((b) => `${b.gesture}:${b.label}:${b.name ?? ''}`).join('|');
  const latest = useRef(bindings);
  latest.current = bindings;

  useEffect(() => {
    const s: Scope = { id: nextId++, modal: !!opts.modal, bindings: latest.current };
    scope.current = s;
    scopes = [...scopes, s];
    recompute();
    return () => {
      scopes = scopes.filter((x) => x !== s);
      recompute();
    };
  }, [opts.modal]);

  // keep handlers fresh without re-registering; recompute only when the legend changes
  useEffect(() => {
    if (!scope.current) return;
    scope.current.bindings = latest.current;
    recompute();
  }, [sig]);
  if (scope.current) scope.current.bindings = bindings;
}

/** Runs the handler bound to a recognised stroke. Returns false if it isn't bound here. */
export function dispatchAction(name: StrokeName): boolean {
  const b = snapshot.find((x) => x.gesture === name && (!x.when || x.when()));
  if (!b) return false;
  b.handler?.();
  return true;
}

/** Runs the handler bound to a completed gesture. Returns false if the gesture isn't bound here. */
export function dispatchGesture(name: GestureName): boolean {
  const b = snapshot.find((x) => x.gesture === name && (!x.when || x.when()));
  if (!b) return false;
  b.handler?.();
  return true;
}

// ---- standard bindings ----------------------------------------------------------

export const B = {
  point: (label = 'Move cursor'): GestureBinding => ({ gesture: 'point', label }),
  dwell: (label = 'Select', seconds = 0.8): GestureBinding => ({
    gesture: 'dwell',
    label,
    name: `Hold still ${seconds} s`,
  }),
  tap: (label = 'Select now'): GestureBinding => ({ gesture: 'pinch_tap', label }),
  /**
   * The menu, on a thumbs-up.
   *
   * It used to be a one-second open-palm hold. An open palm is also the
   * resting shape of a hand that is simply in frame, so the menu opened on its
   * own; a thumbs-up is a shape nobody makes by accident.
   *
   * Inside a dialog this is not bound at all - a dialog is a modal scope and
   * replaces everything beneath it - so the same gesture can mean *confirm*
   * there without ever being ambiguous. The legend says which it is.
   */
  menu: (handler: () => void): GestureBinding => ({ gesture: 'thumbs_up', label: 'Menu', handler }),
  confirm: (label = 'Confirm', handler?: () => void): GestureBinding => ({ gesture: 'thumbs_up', label, handler }),
  rotate: (): GestureBinding => ({ gesture: 'grab', label: 'Rotate' }),
  /**
   * G8: hold up `n` fingers to pick option `n`.
   *
   * Pointing at a small target in the air and holding still is the slowest
   * thing in the interface, and in a quiz it is pure overhead - the student
   * has already decided. Counting needs no aim at all, and four answers are
   * four *shapes* rather than four positions, so a shaky pointer cannot pick
   * the wrong one.
   */
  option: (n: 1 | 2 | 3 | 4, label: string, handler: () => void): GestureBinding => ({
    gesture: `fingers_${n}` as GestureName,
    label,
    handler,
  }),
  /** G7: open, fist, open. The gesture route to your modules (item 2). */
  pump: (label: string, handler: () => void): GestureBinding => ({
    gesture: 'hand_pump',
    label,
    handler,
  }),
  zoom: (label = 'Zoom'): GestureBinding => ({ gesture: 'pinch_hold', label }),
  /** An air-drawn stroke (item 5). Shown in the legend like everything else. */
  stroke: (gesture: StrokeName, label: string, handler: () => void): GestureBinding => ({
    gesture,
    label,
    handler,
  }),
};

export const LEGEND_NAME: Record<LegendInput, { icon: string; name: string }> = {
  // $1 strokes (item 5): drawn with the pen, or swept with the gesture hand
  circle: { icon: '◯', name: 'Draw a circle' },
  check: { icon: '✓', name: 'Draw a tick' },
  cross: { icon: '✗', name: 'Draw a cross' },
  question: { icon: '?', name: 'Draw a question mark' },
  sweep_right: { icon: '→', name: 'Sweep your hand right' },
  sweep_left: { icon: '←', name: 'Sweep your hand left' },
  point: { icon: '🖊️', name: 'Point' },
  dwell: { icon: '⏱️', name: 'Hold still' },
  pinch_tap: { icon: '🤏', name: 'Pinch tap' },
  pinch_hold: { icon: '🤏', name: 'Pinch hold + push/pull' },
  grab: { icon: '✊', name: 'Grab + move' },
  hand_pump: { icon: '✊', name: 'Open, close, open' },
  fingers_1: { icon: '☝️', name: 'Hold up 1 finger' },
  fingers_2: { icon: '✌️', name: 'Hold up 2 fingers' },
  fingers_3: { icon: '🤟', name: 'Hold up 3 fingers' },
  fingers_4: { icon: '🖖', name: 'Hold up 4 fingers' },
  thumbs_up: { icon: '👍', name: 'Thumbs-up' },
};
