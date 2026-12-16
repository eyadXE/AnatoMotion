/**
 * Interaction log for the Phase III/IV technique comparison (SPEC §10).
 * Events are batched and sent to the vision service, which appends them to
 * backend/logs/session-<ISO>.jsonl.
 */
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
  | { event: 'adaptation'; rule: string; because: string };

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
