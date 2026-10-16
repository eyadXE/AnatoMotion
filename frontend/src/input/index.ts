import { useEffect, useState } from 'react';
import { DEV_INPUT } from '../app.config';
import { DevMouseAdapter } from './adapters/DevMouseAdapter';
import { WsVisionAdapter, type ServiceState } from './adapters/WsVisionAdapter';
import type { InputAdapter, InputEvent } from './types';

/** The vision service connection (also used for status and frontend → backend messages). */
export const vision = new WsVisionAdapter();

const adapters: InputAdapter[] = DEV_INPUT ? [vision, new DevMouseAdapter()] : [vision];

let started = false;

/** Connects every adapter once. InteractionManager (M3) will sit on top of this. */
export function startInput(): void {
  if (started) return;
  started = true;
  for (const a of adapters) a.connect();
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

/** Latest pointer in viewport pixels, or null when lost. */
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

export function useServiceState(): ServiceState {
  const [state, setState] = useState<ServiceState>({
    connection: 'connecting',
    status: null,
    tracking: null,
    ndh: null,
  });
  useEffect(() => vision.onService(setState), []);
  return state;
}

export type { InputEvent, InputAdapter, GestureName } from './types';
