/**
 * Interaction log for the Phase III/IV technique comparison (SPEC §10).
 * Events are batched and sent to the vision service, which appends them to
 * backend/logs/session-<ISO>.jsonl.
 */
import { VISION_HOST } from '../app.config';
import { vision } from '../input';
import { currentRoute, useApp } from './store';

export const sessionId = `${new Date().toISOString().replace(/[:.]/g, '-')}-${Math.random().toString(36).slice(2, 6)}`;

export type LogEvent =
  | { event: 'screen_enter' }
  | { event: 'target_hover'; targetId: string }
  | { event: 'select'; targetId: string; method: 'dwell' | 'pinch_tap' | 'thumbs_up'; dwellMs: number }
  | { event: 'gesture'; name: string; phase: string }
  | { event: 'cancel'; what: string }
  | { event: 'tracking_lost'; which: 'pen' | 'hand'; durationMs: number }
  | { event: 'zoom'; zoom: number }
  | { event: 'rotate'; yaw: number; pitch: number }
  | { event: 'part_select'; organ: string; part: string | null }
  | { event: 'error'; kind: string }
  // Phase IV item 2: evidence that the context service ran, and what it did
  | { event: 'context_change'; signal: string; from: string; to: string }
  | { event: 'adaptation'; rule: string; because: string }
  // Phase IV item 2: the gesture route versus the object route, timed
  | { event: 'route_start'; method: 'gesture' | 'object' | 'pointer' }
  | { event: 'stroke'; name: string; source: 'pen' | 'hand'; score: number; accepted: boolean }
  | { event: 'route_open'; method: 'gesture' | 'object' | 'pointer'; module: string; ms: number };

let buffer: Record<string, unknown>[] = [];

export function log(e: LogEvent): void {
  const s = useApp.getState();
  buffer.push({
    ts: Date.now() / 1000,
    sessionId,
    participantId: s.participantId,
    mode: s.settings.mode,
    screen: currentRoute(s).name,
    ...e,
  });
  if (buffer.length > 500) buffer = buffer.slice(-500); // backend down for long: keep the newest
}

function flush(): void {
  if (buffer.length === 0) return;
  if (vision.sendRaw({ v: 1, type: 'log', sessionId, events: buffer })) buffer = [];
}

setInterval(flush, 1000);

/**
 * Send whatever is left when the page goes away.
 *
 * Batching once a second means the final batch dies with the tab - and in an
 * experiment that times how long a route took, the likeliest casualty is the
 * event saying the route finished. `sendBeacon` is the one request a browser
 * promises to deliver during unload; `text/plain` keeps it free of a CORS
 * preflight the page would not live long enough to complete.
 */
function flushBeacon(): void {
  if (buffer.length === 0) return;
  const body = JSON.stringify({ v: 1, type: 'log', sessionId, events: buffer });
  const sent =
    typeof navigator !== 'undefined' &&
    typeof navigator.sendBeacon === 'function' &&
    navigator.sendBeacon(`http://${VISION_HOST}/api/logs`, new Blob([body], { type: 'text/plain' }));
  if (sent) buffer = [];
}

if (typeof window !== 'undefined') {
  window.addEventListener('pagehide', flushBeacon);
  // Switching tabs or minimising also ends a session's useful life.
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flushBeacon();
  });
}
