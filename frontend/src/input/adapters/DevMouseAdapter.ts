import type { InputAdapter, InputEvent } from '../types';

/**
 * DEV ONLY (VITE_DEV_INPUT=1). Simulates the vision service with a mouse:
 * - mouse position  -> pen pointer (P1)
 * - left click      -> NDH pinch-tap (G1)
 * Never referenced by the UI, legend or tutorial.
 */
export class DevMouseAdapter implements InputAdapter {
  private listeners = new Set<(e: InputEvent) => void>();
  private abort: AbortController | null = null;

  connect(): void {
    if (this.abort) return;
    this.abort = new AbortController();
    const { signal } = this.abort;
    window.addEventListener(
      'mousemove',
      (ev) =>
        this.emit({
          kind: 'pointer',
          x: clamp01(ev.clientX / window.innerWidth),
          y: clamp01(ev.clientY / window.innerHeight),
          src: 'pen',
          conf: 1,
        }),
      { signal },
    );
    document.documentElement.addEventListener('mouseleave', () => this.emit({ kind: 'pointerLost' }), {
      signal,
    });
    window.addEventListener(
      'mousedown',
      (ev) => {
        if (ev.button !== 0) return;
        this.emit({ kind: 'gesture', name: 'pinch_tap', phase: 'start' });
        this.emit({ kind: 'gesture', name: 'pinch_tap', phase: 'end' });
      },
      { signal },
    );
  }

  disconnect(): void {
    this.abort?.abort();
    this.abort = null;
  }

  on(cb: (e: InputEvent) => void): () => void {
    this.listeners.add(cb);
    return () => this.listeners.delete(cb);
  }

  private emit(e: InputEvent): void {
    for (const cb of this.listeners) cb(e);
  }
}

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
