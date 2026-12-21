import type { Page, WebSocketRoute } from '@playwright/test';

/**
 * Stands in for the camera half of the vision service.
 *
 * The end-to-end service runs with `--no-camera`, so nothing about a face or an
 * organ card can come from it. This sits on the real WebSocket between the app
 * and the service: accounts, context and everything else still go through, and a
 * test can add the messages a camera would have produced. What is tested is the
 * app's half of the conversation; the service's half has its own tests in
 * `backend/tests/`.
 */
export class Signals {
  /** Every message the app sent, in order. */
  readonly sent: Record<string, unknown>[] = [];
  /** Answers a message from the app. Return true to keep it from the service. */
  onSent: (msg: Record<string, unknown>) => boolean = () => false;
  /** Set while a test supplies its own `frame` messages. */
  ownFrames = false;
  private page: WebSocketRoute | null = null;
  private timer: NodeJS.Timeout | null = null;

  static async on(page: Page): Promise<Signals> {
    const signals = new Signals();
    await page.routeWebSocket(/\/ws$/, (ws) => {
      const server = ws.connectToServer();
      signals.page = ws;
      ws.onMessage((raw) => {
        const msg = JSON.parse(String(raw)) as Record<string, unknown>;
        signals.sent.push(msg);
        if (!signals.onSent(msg)) server.send(raw);
      });
      server.onMessage((raw) => {
        if (signals.ownFrames && String(raw).includes('"type": "frame"')) return;
        ws.send(raw);
      });
    });
    return signals;
  }

  send(msg: Record<string, unknown>): void {
    this.page?.send(JSON.stringify({ v: 1, ts: 0, ...msg }));
  }

  /** Repeat a message at the rate the camera would, until told otherwise. */
  stream(msg: Record<string, unknown> | null, hz = 10): void {
    if (this.timer) clearInterval(this.timer);
    this.timer = msg ? setInterval(() => this.send(msg), 1000 / hz) : null;
  }
}

export function face(opts: { present?: boolean; x?: number; y?: number; expression?: string; gaze?: boolean } = {}) {
  const { present = true, x = 0.4, y = 0.5, expression = 'engaged', gaze = true } = opts;
  const onScreen = x >= 0 && x <= 1 && y >= 0 && y <= 1;
  return {
    type: 'face', present, expression, confidence: 0.8, perclos: 0,
    gaze: present && gaze ? { x, y, region: onScreen ? 'model' : null, onScreen } : null,
    gazeCalibrated: gaze,
  };
}

/** A camera frame with an organ card at arm's length in the middle of it, or no card. */
export function cardFrame(organ: string | null) {
  return {
    type: 'frame', pointer: null, ndh: { present: false, pose: 'other', conf: 0 },
    tracking: { pen: 'lost', hand: 'lost', fps: 30, latencyMs: 20 },
    zoomDelta: 0, rotateDelta: { dx: 0, dy: 0 }, scrollDelta: 0,
    anchor: organ && {
      source: 'card', id: null, position: [0, 0, 0.45], quaternion: [0, 0, 0, 1], sizeM: 0.12, conf: 0.95, organ,
    },
  };
}
