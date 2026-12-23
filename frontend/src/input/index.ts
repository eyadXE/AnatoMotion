import { useEffect, useState, useSyncExternalStore } from 'react';
import { DEV_INPUT } from '../app.config';
import { DevMouseAdapter } from './adapters/DevMouseAdapter';
import { WsVisionAdapter, type ServiceState } from './adapters/WsVisionAdapter';
import { activeGestureNames, activeStrokeNames, dispatchAction, dispatchGesture, subscribeBindings } from './bindings';
import { interaction, type CursorState } from './InteractionManager';
import type { InputAdapter, InputEvent } from './types';

/** The vision service connection (also used for status and frontend → backend messages). */
export const vision = new WsVisionAdapter();

const adapters: InputAdapter[] = DEV_INPUT ? [vision, new DevMouseAdapter()] : [vision];

let started = false;
let stopped = false;
let screen = 'boot';

export function setScreen(name: string): void {
  screen = name;
  sendContext();
}

let lastContext = '';
let watchCards = false;

/**
 * Item 2: ask the service to look for an organ card.
 *
 * Only the screens that could act on one switch it on - the same rule the
 * gestures follow. A detector running where nothing would happen is CPU spent
 * on a false positive waiting to happen.
 */
export function setWatchCards(on: boolean): void {
  if (watchCards === on) return;
  watchCards = on;
  sendContext();
}

function sendContext(force = false): void {
  const names = activeGestureNames();
  const strokes = activeStrokeNames();
  const key = `${screen}|${names.join(',')}|${strokes.join(',')}|${watchCards}`;
  if (!force && key === lastContext) return; // bindings recompute on renders; only send real changes
  if (
    vision.send({ v: 1, type: 'context', screen, activeBindings: names, activeStrokes: strokes, watchCards })
  ) {
    lastContext = key;
  }
}

/**
 * Connects every adapter once and routes input: pointer -> InteractionManager,
 * completed gestures -> the active bindings (pinch-tap and thumbs-up fall back
 * to selecting the hovered target).
 */
export function startInput(): void {
  if (started) return;
  started = true;
  stopped = false;
  onInput((e) => {
    if (e.kind === 'pointer') interaction.pointer(e.x * window.innerWidth, e.y * window.innerHeight);
    else if (e.kind === 'pointerLost') interaction.pointerLost();
    else if (e.kind === 'action' && e.accepted !== false) dispatchAction(e.name); // a near miss only coaches
    else if (e.kind === 'gesture' && e.phase === 'end') {
      if (dispatchGesture(e.name)) {
        if (e.name === 'pinch_tap') interaction.pinchTap();
        if (e.name === 'thumbs_up') interaction.thumbsUp();
      }
    }
  });
  subscribeBindings(() => sendContext());
  vision.onOpen(() => sendContext(true)); // new connection: the backend has no context yet
  for (const a of adapters) a.connect();
  const loop = () => {
    if (stopped) return;
    interaction.tick();
    requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
}

/**
 * Disconnect every input adapter: used when the app leaves the study stage for
 * the desk stage (sign in, sign up, teacher console).
 *
 * This is what actually "switches the keyboard back on": the dev mouse
 * simulator listens for key presses and wheel events globally, so leaving it
 * connected would make typing a username fire gestures.
 */
export function stopInput(): void {
  if (!started) return;
  started = false;
  stopped = true;
  for (const a of adapters) a.disconnect();
  interaction.pointerLost();
}

export function onInput(cb: (e: InputEvent) => void): () => void {
  const offs = adapters.map((a) => a.on(cb));
  return () => offs.forEach((off) => off());
}

export interface PointerPx {
  x: number;
  y: number;
  src: 'pen' | 'finger';
}

/** Latest raw pointer in viewport pixels, or null when lost. */
export function usePointer(): PointerPx | null {
  const [pointer, setPointer] = useState<PointerPx | null>(null);
  useEffect(
    () =>
      onInput((e) => {
        if (e.kind === 'pointer') {
          setPointer({ x: e.x * window.innerWidth, y: e.y * window.innerHeight, src: e.src });
        } else if (e.kind === 'pointerLost') {
          setPointer(null);
        }
      }),
    [],
  );
  return pointer;
}

/** Pointer source only (re-renders on pen <-> finger switches, not on every move). */
export function usePointerSource(): 'pen' | 'finger' | null {
  const [src, setSrc] = useState<'pen' | 'finger' | null>(null);
  useEffect(
    () =>
      onInput((e) => {
        if (e.kind === 'pointer') setSrc(e.src);
        else if (e.kind === 'pointerLost') setSrc(null);
      }),
    [],
  );
  return src;
}

export function useCursor(): CursorState {
  return useSyncExternalStore(
    (cb) => interaction.subscribe(cb),
    () => interaction.cursorState,
  );
}

export function useServiceState(): ServiceState {
  const [state, setState] = useState<ServiceState>({
    connection: 'connecting',
    status: null,
    tracking: null,
    ndh: null,
    awareness: null,
  });
  useEffect(() => vision.onService(setState), []);
  return state;
}

export { interaction } from './InteractionManager';
export type { InputEvent, InputAdapter, GestureName } from './types';
