/**
 * Gesture bindings per screen (SPEC §6.3). The legend bar renders from these
 * and the backend only evaluates the gestures listed here, so what the legend
 * shows can never drift from what actually works.
 */
import { useEffect, useRef, useSyncExternalStore } from 'react';
import type { GestureName } from './types';

/** `point` and `dwell` are pen inputs (P1/P2): shown in the legend, not sent to the backend. */
export type LegendInput = GestureName | 'point' | 'dwell';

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
  for (const b of snapshot) if (b.gesture !== 'point' && b.gesture !== 'dwell') names.add(b.gesture);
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
  back: (handler: () => void, label = 'Back'): GestureBinding => ({ gesture: 'swipe_right', label, handler }),
  menu: (handler: () => void): GestureBinding => ({ gesture: 'palm_hold', label: 'Menu', handler }),
  confirm: (label = 'Confirm', handler?: () => void): GestureBinding => ({ gesture: 'thumbs_up', label, handler }),
  rotate: (): GestureBinding => ({ gesture: 'grab', label: 'Rotate' }),
  zoom: (label = 'Zoom'): GestureBinding => ({ gesture: 'pinch_hold', label }),
};

export const LEGEND_NAME: Record<LegendInput, { icon: string; name: string }> = {
  point: { icon: '🖊️', name: 'Point' },
  dwell: { icon: '⏱️', name: 'Hold still' },
  pinch_tap: { icon: '🤏', name: 'Pinch tap' },
  pinch_hold: { icon: '🤏', name: 'Pinch hold + push/pull' },
  grab: { icon: '✊', name: 'Grab + move' },
  palm_hold: { icon: '✋', name: 'Palm hold 1 s' },
  swipe_right: { icon: '👋', name: 'Swipe right' },
  thumbs_up: { icon: '👍', name: 'Thumbs-up' },
};
