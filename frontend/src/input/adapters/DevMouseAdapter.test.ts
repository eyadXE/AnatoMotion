import { afterEach, describe, expect, it } from 'vitest';
import type { InputEvent } from '../types';
import { DevMouseAdapter } from './DevMouseAdapter';

describe('DevMouseAdapter', () => {
  const adapter = new DevMouseAdapter();
  afterEach(() => adapter.disconnect());

  it('maps mouse position to a normalized, clamped pen pointer and click to pinch-tap', () => {
    const events: InputEvent[] = [];
    adapter.on((e) => events.push(e));
    adapter.connect();

    window.dispatchEvent(new MouseEvent('mousemove', { clientX: window.innerWidth / 2, clientY: window.innerHeight * 2 }));
    window.dispatchEvent(new MouseEvent('mousedown', { button: 0 }));
    window.dispatchEvent(new MouseEvent('mousedown', { button: 1 })); // middle click ignored

    expect(events).toEqual([
      { kind: 'pointer', x: 0.5, y: 1, src: 'pen', conf: 1 },
      { kind: 'gesture', name: 'pinch_tap', phase: 'start' },
      { kind: 'gesture', name: 'pinch_tap', phase: 'end' },
    ]);
  });

  it('simulates grab-rotate with a right-button drag and zoom with the wheel', () => {
    const events: InputEvent[] = [];
    adapter.on((e) => events.push(e));
    adapter.connect();
    window.dispatchEvent(new MouseEvent('mousedown', { button: 2, clientX: 100, clientY: 100 }));
    window.dispatchEvent(new MouseEvent('mousemove', { clientX: 100 + window.innerWidth / 10, clientY: 100 }));
    window.dispatchEvent(new MouseEvent('mouseup', { button: 2 }));
    window.dispatchEvent(new WheelEvent('wheel', { deltaY: -100 }));
    const kinds = events.map((e) => (e.kind === 'gesture' ? `${e.name}:${e.phase}` : e.kind));
    expect(kinds).toEqual(['grab:start', 'pointer', 'continuous', 'grab:end', 'continuous']);
    const rot = events[2] as Extract<InputEvent, { kind: 'continuous' }>;
    expect(rot.rotate.dx).toBeCloseTo(0.1);
    const zoom = events[4] as Extract<InputEvent, { kind: 'continuous' }>;
    expect(zoom.zoomDelta).toBeGreaterThan(0);
  });

  it('stops emitting after disconnect', () => {
    const events: InputEvent[] = [];
    adapter.on((e) => events.push(e));
    adapter.connect();
    adapter.disconnect();
    window.dispatchEvent(new MouseEvent('mousemove', { clientX: 10, clientY: 10 }));
    expect(events).toEqual([]);
  });
});
