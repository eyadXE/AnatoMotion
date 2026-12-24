import { WS_BACKOFF, WS_URL } from '../../app.config';
import {
  parseServerMsg,
  type Anchor,
  type AwarenessMsg,
  type CardMsg,
  type FaceMsg,
  type CalibrationMsg,
  type ClientMsg,
  type FrameMsg,
  type StatusMsg,
} from '../protocol';
import type { InputAdapter, InputEvent } from '../types';

export type Connection = 'connecting' | 'open' | 'reconnecting';

/** Service health for the shell (tracking chips, S0, reconnect banner). Not input. */
export interface ServiceState {
  connection: Connection;
  status: StatusMsg | null;
  tracking: FrameMsg['tracking'] | null;
  ndh: FrameMsg['ndh'] | null;
  /** Latest context snapshot (Phase IV item 2), or null before the first one. */
  awareness: AwarenessMsg | null;
}

type Listener<T> = (value: T) => void;

/**
 * Turns protocol v1 messages from the vision service into InputEvents.
 * Reconnects with exponential backoff; the backend may start after the UI.
 */
export class WsVisionAdapter implements InputAdapter {
  private ws: WebSocket | null = null;
  private inputListeners = new Set<Listener<InputEvent>>();
  private serviceListeners = new Set<Listener<ServiceState>>();
  private calibrationListeners = new Set<Listener<CalibrationMsg>>();
  private anchorListeners = new Set<Listener<Anchor | null>>();
  private faceListeners = new Set<Listener<FaceMsg>>();
  private cardListeners = new Set<Listener<CardMsg>>();
  private state: ServiceState = {
    connection: 'connecting',
    status: null,
    tracking: null,
    ndh: null,
    awareness: null,
  };
  private backoffMs: number = WS_BACKOFF.initialMs;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private hadPointer = false;
  private stopped = true;

  constructor(
    private readonly url: string = WS_URL,
    private readonly makeSocket: (url: string) => WebSocket = (u) => new WebSocket(u),
  ) {}

  connect(): void {
    this.stopped = false;
    this.open();
  }

  disconnect(): void {
    this.stopped = true;
    if (this.retryTimer) clearTimeout(this.retryTimer);
    this.retryTimer = null;
    this.ws?.close();
    this.ws = null;
  }

  on(cb: Listener<InputEvent>): () => void {
    this.inputListeners.add(cb);
    return () => this.inputListeners.delete(cb);
  }

  /** Called once each time the WebSocket (re)opens: the place to (re)send settings and context. */
  onOpen(cb: () => void): () => void {
    let wasOpen = this.state.connection === 'open';
    return this.onService((s) => {
      const open = s.connection === 'open';
      if (open && !wasOpen) cb();
      wasOpen = open;
    });
  }

  onService(cb: Listener<ServiceState>): () => void {
    this.serviceListeners.add(cb);
    cb(this.state);
    return () => this.serviceListeners.delete(cb);
  }

  onCalibration(cb: Listener<CalibrationMsg>): () => void {
    this.calibrationListeners.add(cb);
    return () => this.calibrationListeners.delete(cb);
  }

  /**
   * AR anchor poses (item 3), on their own channel.
   *
   * A pose arrives with every frame, so putting it in the React service state
   * would re-render the whole shell 30 times a second. The AR view keeps it in
   * a ref and reads it inside the render loop instead.
   */
  onAnchor(cb: Listener<Anchor | null>): () => void {
    this.anchorListeners.add(cb);
    return () => this.anchorListeners.delete(cb);
  }

  /** Expression and gaze (items 7 and 8), about ten times a second. */
  onFace(cb: Listener<FaceMsg>): () => void {
    this.faceListeners.add(cb);
    return () => this.faceListeners.delete(cb);
  }

  /** An organ card held up to the camera (item 2: the object route). */
  onCard(cb: Listener<CardMsg>): () => void {
    this.cardListeners.add(cb);
    return () => this.cardListeners.delete(cb);
  }

  send(msg: ClientMsg): boolean {
    return this.sendRaw(msg);
  }

  /** For message types outside the typed set (e.g. batched `log` events). */
  sendRaw(msg: { v: 1; type: string } & Record<string, unknown>): boolean {
    if (this.ws?.readyState !== WebSocket.OPEN) return false;
    this.ws.send(JSON.stringify(msg));
    return true;
  }

  private open(): void {
    const ws = this.makeSocket(this.url);
    this.ws = ws;
    ws.onopen = () => {
      this.backoffMs = WS_BACKOFF.initialMs;
      this.setState({ connection: 'open' });
    };
    ws.onmessage = (ev: MessageEvent) => {
      if (typeof ev.data === 'string') this.handle(ev.data);
    };
    ws.onclose = () => {
      if (this.ws !== ws) return;
      this.ws = null;
      if (this.hadPointer) this.emit({ kind: 'pointerLost' });
      this.hadPointer = false;
      if (this.stopped) return;
      this.setState({ connection: 'reconnecting', tracking: null, ndh: null });
      this.retryTimer = setTimeout(() => this.open(), this.backoffMs);
      this.backoffMs = Math.min(this.backoffMs * 2, WS_BACKOFF.maxMs);
    };
  }

  private handle(raw: string): void {
    const msg = parseServerMsg(raw);
    if (!msg) return;
    switch (msg.type) {
      case 'status':
        this.setState({ status: msg });
        break;
      case 'awareness':
        this.setState({ awareness: msg });
        break;
      case 'action':
        this.emit({ kind: 'action', name: msg.name, source: msg.source, score: msg.score, accepted: msg.accepted !== false });
        break;
      case 'face':
        for (const cb of this.faceListeners) cb(msg);
        break;
      case 'card':
        for (const cb of this.cardListeners) cb(msg);
        break;
      case 'frame':
        this.handleFrame(msg);
        break;
      case 'gesture':
        this.emit({ kind: 'gesture', name: msg.name, phase: msg.phase, progress: msg.progress });
        break;
      case 'calibration':
        for (const cb of this.calibrationListeners) cb(msg);
        break;
    }
  }

  private handleFrame(msg: FrameMsg): void {
    if (!sameTracking(this.state, msg)) this.setState({ tracking: msg.tracking, ndh: msg.ndh });
    if (this.anchorListeners.size > 0) {
      for (const cb of this.anchorListeners) cb(msg.anchor ?? null);
    }
    if (msg.pointer) {
      this.hadPointer = true;
      this.emit({ kind: 'pointer', ...msg.pointer });
    } else if (this.hadPointer) {
      this.hadPointer = false;
      this.emit({ kind: 'pointerLost' });
    }
    const { zoomDelta, rotateDelta, scrollDelta } = msg;
    if (zoomDelta || rotateDelta.dx || rotateDelta.dy || scrollDelta) {
      this.emit({ kind: 'continuous', zoomDelta, rotate: rotateDelta, scroll: scrollDelta });
    }
  }

  private emit(e: InputEvent): void {
    for (const cb of this.inputListeners) cb(e);
  }

  private setState(patch: Partial<ServiceState>): void {
    this.state = { ...this.state, ...patch };
    for (const cb of this.serviceListeners) cb(this.state);
  }
}

/** Avoids re-rendering the shell 30x/s when nothing visible changed (fps/latency are rounded). */
function sameTracking(s: ServiceState, m: FrameMsg): boolean {
  const a = s.tracking;
  const b = m.tracking;
  return (
    a !== null &&
    a.pen === b.pen &&
    a.hand === b.hand &&
    Math.round(a.fps) === Math.round(b.fps) &&
    Math.round(a.latencyMs / 5) === Math.round(b.latencyMs / 5) &&
    s.ndh?.present === m.ndh.present &&
    s.ndh?.pose === m.ndh.pose
  );
}
