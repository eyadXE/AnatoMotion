import type { GestureName, InputAdapter, InputEvent, StrokeName } from '../types';

/** Dev-only shortcuts for the strokes the $1 recognizer would report. */
const STROKE_KEYS: Record<string, StrokeName> = {
  '1': 'circle',
  '2': 'check',
  '3': 'cross',
  '4': 'question',
  '5': 'sweep_right',
  '6': 'sweep_left',
};

/**
 * DEV ONLY (VITE_DEV_INPUT=1). Simulates the vision service with a mouse:
 * - mouse position      -> pen pointer (P1)
 * - left click          -> NDH pinch-tap (G1)
 * - wheel               -> pinch-hold zoom (G2); Shift+wheel -> scroll
 * - right-button drag   -> grab-rotate (G3)
 * - keys: M palm hold (menu), Backspace swipe right (back), T thumbs-up,
 *   P hand pump (open-close-open)
 * - keys 1-6: the six $1 strokes (item 5), since drawing them needs a camera
 * Never referenced by the UI, legend or tutorial.
 */
export class DevMouseAdapter implements InputAdapter {
  private listeners = new Set<(e: InputEvent) => void>();
  private abort: AbortController | null = null;
  private drag: { x: number; y: number } | null = null;

  connect(): void {
    if (this.abort) return;
    this.abort = new AbortController();
    const { signal } = this.abort;
    window.addEventListener(
      'mousemove',
      (ev) => {
        this.emit({
          kind: 'pointer',
          x: clamp01(ev.clientX / window.innerWidth),
          y: clamp01(ev.clientY / window.innerHeight),
          src: 'pen',
          conf: 1,
        });
        if (this.drag) {
          const dx = (ev.clientX - this.drag.x) / window.innerWidth;
          const dy = (ev.clientY - this.drag.y) / window.innerHeight;
          this.drag = { x: ev.clientX, y: ev.clientY };
          this.emit({ kind: 'continuous', zoomDelta: 0, rotate: { dx, dy }, scroll: 0 });
        }
      },
      { signal },
    );
    document.documentElement.addEventListener('mouseleave', () => this.emit({ kind: 'pointerLost' }), {
      signal,
    });
    window.addEventListener(
      'mousedown',
      (ev) => {
        if (ev.button === 0) this.tap('pinch_tap');
        if (ev.button === 2) {
          this.drag = { x: ev.clientX, y: ev.clientY };
          this.emit({ kind: 'gesture', name: 'grab', phase: 'start' });
        }
      },
      { signal },
    );
    window.addEventListener(
      'mouseup',
      (ev) => {
        if (ev.button === 2 && this.drag) {
          this.drag = null;
          this.emit({ kind: 'gesture', name: 'grab', phase: 'end' });
        }
      },
      { signal },
    );
    window.addEventListener('contextmenu', (ev) => ev.preventDefault(), { signal });
    window.addEventListener(
      'wheel',
      (ev) => {
        ev.preventDefault();
        const d = -ev.deltaY / 500;
        this.emit({ kind: 'continuous', zoomDelta: ev.shiftKey ? 0 : d, rotate: { dx: 0, dy: 0 }, scroll: ev.shiftKey ? -d : 0 });
      },
      { signal, passive: false },
    );
    window.addEventListener(
      'keydown',
      (ev) => {
        if (ev.repeat) return;
        // 'm' is kept as a second key for the menu: it is in muscle memory and
        // the menu is now a thumbs-up, which is also what 't' sends.
        if (['m', 'M', 't', 'T'].includes(ev.key)) this.tap('thumbs_up');
        if (ev.key === 'p' || ev.key === 'P') this.tap('hand_pump');
        // 7-0 stand in for holding up 1-4 fingers (G8).
        const counted = { '7': 1, '8': 2, '9': 3, '0': 4 }[ev.key];
        if (counted) this.tap(`fingers_${counted}` as GestureName);
        const stroke = STROKE_KEYS[ev.key];
        if (stroke) {
          this.emit({ kind: 'action', name: stroke, source: stroke.startsWith('sweep') ? 'hand' : 'pen', score: 1 });
        }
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

  private tap(name: GestureName): void {
    this.emit({ kind: 'gesture', name, phase: 'start' });
    this.emit({ kind: 'gesture', name, phase: 'end' });
  }

  private emit(e: InputEvent): void {
    for (const cb of this.listeners) cb(e);
  }
}

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
