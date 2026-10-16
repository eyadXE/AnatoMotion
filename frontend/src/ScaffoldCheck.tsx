import { useEffect, useRef, useState } from 'react';
import { APP_NAME, DEV_INPUT, HEALTH_URL, PREVIEW_URL } from './app.config';
import { onInput, usePointer, useServiceState, type GestureName, type PointerPx } from './input';
import styles from './ScaffoldCheck.module.css';
import { Toast, useToast } from './ui/Toast';
import { TrackingChip } from './ui/TrackingChip';

type Health = { state: 'pending' } | { state: 'ok'; uptimeS: number } | { state: 'error' };
type Tone = 'ok' | 'warn' | 'bad';

interface LogEntry {
  id: number;
  name: GestureName;
  phase: 'start' | 'end' | 'cancel';
  at: string;
}

/**
 * M0/M1 check screen: WS link, /health, camera + hand tracking, live gesture
 * events and the camera preview. Replaced by the S2 Start Menu in M3.
 */
export function ScaffoldCheck() {
  const service = useServiceState();
  const pointer = usePointer();
  const health = useHealth(service.connection === 'open');
  const { log, progress } = useGestureLog();
  const toast = usePointerSourceToast(pointer);

  const ws = service.connection;
  const camOk = service.status?.camera === 'ok';
  const ndh = service.ndh;
  const tracking = service.tracking;
  const handTone: Tone = tracking?.hand === 'ok' ? 'ok' : tracking?.hand === 'low' ? 'warn' : 'bad';

  return (
    <main className={styles.page}>
      <div className={styles.banners} role="status">
        {ws === 'reconnecting' && <div className={styles.banner}>Reconnecting to camera service…</div>}
        {ws === 'open' && service.status?.lighting === 'dark' && (
          <div className={styles.banner}>It's a bit dark: turn on a light facing you</div>
        )}
      </div>
      <div className={styles.chips}>
        <TrackingChip
          label="PEN"
          state={pointer?.src === 'finger' ? 'low' : (tracking?.pen ?? 'lost')}
          detail={pointer?.src === 'finger' ? 'Fingertip' : undefined}
        />
        <TrackingChip label="HAND" state={tracking?.hand ?? 'lost'} />
      </div>
      <header className={styles.head}>
        <h1 className={styles.wordmark}>{APP_NAME}</h1>
        <p className={styles.tagline}>
          Learn anatomy with your hands: point with the pen, gesture with the other hand.
        </p>
      </header>

      <div className={styles.columns}>
        <ul className={styles.checks}>
          <Check
            label="Vision service"
            value={ws === 'open' ? '✓ Connected' : ws === 'connecting' ? '… Connecting' : '✕ Reconnecting'}
            tone={ws === 'open' ? 'ok' : ws === 'connecting' ? 'warn' : 'bad'}
          />
          <Check
            label="/health"
            value={health.state === 'ok' ? `✓ OK (up ${health.uptimeS}s)` : health.state === 'pending' ? '… Waiting' : '✕ Unreachable'}
            tone={health.state === 'ok' ? 'ok' : health.state === 'pending' ? 'warn' : 'bad'}
          />
          <Check label="Camera" value={camOk ? '✓ OK' : '✕ Not found'} tone={camOk ? 'ok' : 'bad'} />
          <Check
            label="Hand model"
            value={service.status?.models.hands === 'ok' ? '✓ Loaded' : '✕ Missing'}
            tone={service.status?.models.hands === 'ok' ? 'ok' : 'bad'}
          />
          <Check
            label="Pipeline"
            value={tracking && tracking.fps > 0 ? `${tracking.fps.toFixed(0)} fps · ${tracking.latencyMs} ms` : '–'}
            tone={tracking && tracking.fps >= 25 ? 'ok' : 'warn'}
          />
          <Check
            label="Gesture hand"
            value={ndh?.present ? `● ${tracking?.hand === 'low' ? 'Low confidence' : 'Tracked'} · ${poseLabel(ndh.pose)}` : '○ Not visible'}
            tone={handTone}
          />
          <Check
            label="Pointer"
            value={pointer ? `✓ ${pointer.src} ${Math.round(pointer.x)}, ${Math.round(pointer.y)}` : '– Not visible'}
            tone={pointer ? 'ok' : 'warn'}
          />
        </ul>

        <section className={styles.side}>
          {camOk ? (
            <img className={styles.preview} src={PREVIEW_URL} alt="Camera preview with hand skeleton" />
          ) : (
            <div className={styles.preview} aria-hidden />
          )}
          <h2 className={styles.logTitle}>Gestures</h2>
          {progress && (
            <div className={styles.progress} aria-label={`${progress.name} ${Math.round(progress.value * 100)}%`}>
              <span>{gestureLabel(progress.name)}</span>
              <div className={styles.bar}>
                <div style={{ width: `${progress.value * 100}%` }} />
              </div>
            </div>
          )}
          <ol className={styles.log}>
            {log.length === 0 && <li className={styles.label}>Make a gesture with your non-dominant hand</li>}
            {log.map((e) => (
              <li key={e.id} className={e.phase === 'end' ? styles.ok : e.phase === 'cancel' ? styles.label : undefined}>
                <span>{gestureLabel(e.name)}</span>
                <span>{e.phase === 'end' ? '✓ fired' : e.phase === 'cancel' ? 'cancelled' : 'started'}</span>
                <span className={styles.label}>{e.at}</span>
              </li>
            ))}
          </ol>
        </section>
      </div>

      {DEV_INPUT && <p className={styles.note}>Dev input enabled: the mouse simulates the pen pointer.</p>}
      <Toast message={toast} />
    </main>
  );
}

function Check({ label, value, tone }: { label: string; value: string; tone: Tone }) {
  return (
    <li className={styles.check}>
      <span className={styles.label}>{label}</span>
      <span className={styles[tone]}>{value}</span>
    </li>
  );
}

const GESTURE_LABELS: Record<GestureName, string> = {
  pinch_tap: '🤏 Pinch-tap',
  pinch_hold: '🤏 Pinch-hold',
  grab: '✊ Grab',
  palm_hold: '✋ Palm hold',
  swipe_right: '👋 Swipe right',
  thumbs_up: '👍 Thumbs-up',
};
const gestureLabel = (g: GestureName) => GESTURE_LABELS[g];

const POSE_LABELS: Record<string, string> = {
  open: 'open palm',
  fist: 'fist',
  pinch: 'pinch',
  thumbs_up: 'thumbs-up',
  other: 'relaxed',
};
const poseLabel = (p: string) => POSE_LABELS[p] ?? p;

function useGestureLog() {
  const [log, setLog] = useState<LogEntry[]>([]);
  const [progress, setProgress] = useState<{ name: GestureName; value: number } | null>(null);
  const nextId = useRef(0);
  useEffect(
    () =>
      onInput((e) => {
        if (e.kind !== 'gesture') return;
        if (e.phase === 'progress') {
          setProgress({ name: e.name, value: e.progress ?? 0 });
          return;
        }
        if (e.phase !== 'start' && e.progress !== undefined) setProgress(null);
        if (e.phase === 'start' && e.progress !== undefined) setProgress({ name: e.name, value: 0 });
        // pinch_tap "start" fires on every pinch; only log what the user cares about
        if (e.phase === 'start' && e.name === 'pinch_tap') return;
        if (e.phase === 'cancel' && e.name === 'pinch_tap') return;
        const at = new Date().toLocaleTimeString([], { hour12: false });
        setLog((l) => [{ id: nextId.current++, name: e.name, phase: e.phase as LogEntry['phase'], at }, ...l].slice(0, 8));
      }),
    [],
  );
  return { log, progress };
}

/** F1: tell the user when the fingertip stands in for the pen, and when the pen is back. */
function usePointerSourceToast(pointer: PointerPx | null): string | null {
  const [message, show] = useToast();
  const last = useRef<PointerPx['src'] | null>(null);
  const src = pointer?.src ?? null;
  useEffect(() => {
    if (src === null) return;
    if (last.current !== 'finger' && src === 'finger') show('No pen seen: your fingertip is the pointer for now');
    if (last.current === 'finger' && src === 'pen') show('Pen found: pointing with the pen again');
    last.current = src;
  }, [src, show]);
  return message;
}

function useHealth(connected: boolean): Health {
  const [health, setHealth] = useState<Health>({ state: 'pending' });
  useEffect(() => {
    let cancelled = false;
    const poll = async () => {
      try {
        const res = await fetch(HEALTH_URL);
        const body = (await res.json()) as { ok: boolean; uptimeS: number };
        if (!cancelled) setHealth(body.ok ? { state: 'ok', uptimeS: body.uptimeS } : { state: 'error' });
      } catch {
        if (!cancelled) setHealth({ state: 'error' });
      }
    };
    void poll();
    const id = setInterval(poll, 2000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [connected]);
  return health;
}
