import type { ClientMsg } from '../protocol';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { InputEvent } from '../types';
import { WsVisionAdapter, type ServiceState } from './WsVisionAdapter';

class FakeSocket {
  static instances: FakeSocket[] = [];
  readyState = 0;
  sent: string[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  constructor(public url: string) {
    FakeSocket.instances.push(this);
  }
  send(data: string) {
    this.sent.push(data);
  }
  close() {
    this.readyState = 3;
    this.onclose?.();
  }
  open() {
    this.readyState = 1;
    this.onopen?.();
  }
  receive(msg: object) {
    this.onmessage?.({ data: JSON.stringify(msg) });
  }
}

const frame = (pointer: object | null, extra: object = {}) => ({
  v: 1,
  type: 'frame',
  ts: 1,
  pointer,
  ndh: { present: false, pose: 'other', conf: 0 },
  tracking: { pen: 'ok', hand: 'lost', fps: 30, latencyMs: 40 },
  zoomDelta: 0,
  rotateDelta: { dx: 0, dy: 0 },
  scrollDelta: 0,
  ...extra,
});

describe('WsVisionAdapter', () => {
  let adapter: WsVisionAdapter;
  let events: InputEvent[];
  let states: ServiceState[];

  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal('WebSocket', { OPEN: 1 });
    FakeSocket.instances = [];
    adapter = new WsVisionAdapter('ws://test/ws', (u) => new FakeSocket(u) as unknown as WebSocket);
    events = [];
    states = [];
    adapter.on((e) => events.push(e));
    adapter.onService((s) => states.push(s));
    adapter.connect();
  });

  afterEach(() => {
    adapter.disconnect();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  const sock = () => FakeSocket.instances.at(-1)!;

  it('emits pointer, then pointerLost once when the pointer disappears', () => {
    sock().open();
    sock().receive(frame({ x: 0.5, y: 0.25, src: 'pen', conf: 0.9 }));
    sock().receive(frame(null));
    sock().receive(frame(null));
    expect(events).toEqual([
      { kind: 'pointer', x: 0.5, y: 0.25, src: 'pen', conf: 0.9 },
      { kind: 'pointerLost' },
    ]);
  });

  it('emits continuous only when a delta is non-zero', () => {
    sock().open();
    sock().receive(frame(null));
    sock().receive(frame(null, { zoomDelta: 0.1 }));
    expect(events).toEqual([{ kind: 'continuous', zoomDelta: 0.1, rotate: { dx: 0, dy: 0 }, scroll: 0 }]);
  });

  it('forwards gesture messages with their phase and progress', () => {
    sock().open();
    sock().receive({ v: 1, type: 'gesture', ts: 1, name: 'thumbs_up', phase: 'progress', progress: 0.4 });
    sock().receive({ v: 1, type: 'gesture', ts: 2, name: 'pinch_tap', phase: 'end' });
    expect(events).toEqual([
      { kind: 'gesture', name: 'thumbs_up', phase: 'progress', progress: 0.4 },
      { kind: 'gesture', name: 'pinch_tap', phase: 'end', progress: undefined },
    ]);
  });

  it('exposes the NDH pose on the service channel', () => {
    sock().open();
    sock().receive(frame(null, { ndh: { present: true, pose: 'fist', conf: 0.9 } }));
    expect(states.at(-1)?.ndh).toEqual({ present: true, pose: 'fist', conf: 0.9 });
  });

  it('ignores messages that are not protocol v1', () => {
    sock().open();
    sock().receive({ ...frame({ x: 1, y: 1, src: 'pen', conf: 1 }), v: 2 });
    sock().onmessage?.({ data: 'not json' });
    expect(events).toEqual([]);
  });

  it('tracks status and reconnects with backoff after a drop', () => {
    sock().open();
    sock().receive({ v: 1, type: 'status', camera: 'missing', models: { hands: 'missing', pen: 'missing' }, lighting: 'ok' });
    expect(states.at(-1)).toMatchObject({ connection: 'open', status: { camera: 'missing' } });

    sock().close();
    expect(states.at(-1)?.connection).toBe('reconnecting');
    expect(FakeSocket.instances).toHaveLength(1);
    vi.advanceTimersByTime(500);
    expect(FakeSocket.instances).toHaveLength(2);
    sock().close();
    vi.advanceTimersByTime(500);
    expect(FakeSocket.instances).toHaveLength(2); // backoff doubled to 1000 ms
    vi.advanceTimersByTime(500);
    expect(FakeSocket.instances).toHaveLength(3);
  });

  it('onOpen fires once per (re)connection, not on every frame', () => {
    const opened = vi.fn();
    adapter.onOpen(opened);
    sock().open();
    sock().receive(frame(null));
    sock().receive(frame({ x: 0.5, y: 0.5, src: 'pen', conf: 1 }));
    expect(opened).toHaveBeenCalledTimes(1);
    sock().close();
    vi.advanceTimersByTime(500);
    sock().open();
    expect(opened).toHaveBeenCalledTimes(2);
  });

  it('does not reconnect after disconnect()', () => {
    sock().open();
    adapter.disconnect();
    vi.advanceTimersByTime(10_000);
    expect(FakeSocket.instances).toHaveLength(1);
  });

  it('sends client messages only while open', () => {
    expect(adapter.send({ v: 1, type: 'context', screen: 'home', activeBindings: [], activeStrokes: [] })).toBe(false);
    sock().open();
    const msg: ClientMsg = {
      v: 1,
      type: 'context',
      screen: 'home',
      activeBindings: ['thumbs_up'],
      activeStrokes: ['circle'],
    };
    expect(adapter.send(msg)).toBe(true);
    expect(JSON.parse(sock().sent[0]!)).toEqual(msg);
  });
});
