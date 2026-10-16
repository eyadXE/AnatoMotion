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
    window.dispatchEvent(new MouseEvent('mousedown', { button: 2 })); // right click ignored

    expect(events).toEqual([
      { kind: 'pointer', x: 0.5, y: 1, src: 'pen', conf: 1 },
      { kind: 'gesture', name: 'pinch_tap', phase: 'start' },
      { kind: 'gesture', name: 'pinch_tap', phase: 'end' },
    ]);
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
