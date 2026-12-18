import { useEffect, useRef, useState } from 'react';
import { log } from '../core/logger';
import { useApp } from '../core/store';
import { onInput, usePointerSource, useServiceState } from '../input';
import { B, useActiveBindings, useBindings } from '../input/bindings';
import { GestureButton } from './GestureButton';
import s from './shell.module.css';

export const TOAST_MS = 2000;

/** Bottom-centre confirmation for 2 s (SPEC §3.4). */
export function Toast() {
  const toast = useApp((st) => st.toast);
  const [visible, setVisible] = useState<string | null>(null);
  useEffect(() => {
    if (!toast) return;
    setVisible(toast.message);
    const id = setTimeout(() => setVisible(null), TOAST_MS);
    return () => clearTimeout(id);
  }, [toast]);
  if (!visible) return null;
  return (
    <div className={s.toast} role="status" aria-live="polite">
      {visible}
    </div>
  );
}

/** Exit / Reset confirm (SPEC §3.4): Cancel left and default, destructive right with 1.5x dwell. */
export function ConfirmDialog() {
  const req = useApp((st) => st.confirm);
  const close = useApp((st) => st.closeConfirm);
  if (!req) return null;
  return <ConfirmBody key={req.title} title={req.title} body={req.body} label={req.confirmLabel} onConfirm={req.onConfirm} onClose={close} />;
}

function ConfirmBody({ title, body, label, onConfirm, onClose }: {
  title: string; body?: string; label: string; onConfirm: () => void; onClose: () => void;
}) {
  useBindings(
    [
      B.point(),
      B.dwell('Choose'),
      B.tap('Choose now'),
      // A dialog is a modal scope: it replaces every binding beneath it, so a
      // thumbs-up means *confirm* here and nothing else can be meant by it.
      B.confirm('Confirm hovered'),
      // item 5: a drawn tick means the same as a thumbs-up here...
      B.stroke('check', 'Confirm', () => {
        onClose();
        onConfirm();
      }),
      // ...and a drawn cross is the way out, now that there is no swipe.
      B.stroke('cross', 'Cancel', onClose),
    ],
    { modal: true },
  );
  return (
    <div className={s.scrim} role="dialog" aria-modal aria-label={title}>
      <div className={s.dialog}>
        <h2>{title}</h2>
        {body && <p className={s.dialogNote}>{body}</p>}
        <div className={s.dialogRow}>
          <GestureButton id="confirm:cancel" label="Cancel" layer={2} thumbsUp onSelect={onClose} />
          <GestureButton
            id="confirm:ok"
            label={label}
            variant="destructive"
            layer={2}
            thumbsUp
            onSelect={() => {
              onClose();
              onConfirm();
            }}
          />
        </div>
        <p className={s.dialogNote}>Hold still on a button, pinch-tap, or thumbs-up while pointing at it.</p>
      </div>
    </div>
  );
}

/** Pause overlay: open palm held 1 s (SPEC §3.4). */
export function PauseOverlay() {
  const paused = useApp((st) => st.paused);
  if (!paused) return null;
  return <PauseBody />;
}

function PauseBody() {
  const setPaused = useApp((st) => st.setPaused);
  const navigate = useApp((st) => st.navigate);
  const home = useApp((st) => st.home);
  const resume = () => setPaused(false);
  // Thumbs-up opened this; a second thumbs-up closes it. The hold machine
  // needs the pose released before it can fire again, so holding one up does
  // not toggle the menu open and shut.
  useBindings([B.point(), B.dwell(), B.tap(), B.confirm('Resume', resume)], { modal: true });
  return (
    <div className={s.scrim} role="dialog" aria-modal aria-label="Paused">
      <div className={s.dialog}>
        <span style={{ color: 'var(--accent)', fontSize: 'var(--fs-caption)', fontWeight: 700, letterSpacing: '0.08em' }}>✋ PAUSED</span>
        <h2>Take a break, or jump somewhere else</h2>
        <GestureButton id="pause:resume" label="Resume" icon="▶" variant="primary" layer={1} onSelect={resume} />
        <GestureButton id="pause:library" label="Organ library" icon="▦" layer={1} onSelect={() => { home(); navigate({ name: 'library' }); }} />
        <GestureButton id="pause:home" label="Main menu" icon="⌂" layer={1} onSelect={home} />
        <GestureButton id="pause:settings" label="Settings" icon="⚙" layer={1} onSelect={() => { home(); navigate({ name: 'settings' }); }} />
        <p className={s.dialogNote}>👋 Swipe right to resume</p>
      </div>
    </div>
  );
}

/** Non-blocking banners: service reconnecting, pen/hand lost > 500 ms (SPEC §3.4). */
export function Banners({ trackingScreen }: { trackingScreen: boolean }) {
  const service = useServiceState();
  const mode = useApp((st) => st.settings.mode);
  const src = usePointerSource();
  const [lost, setLost] = useState(false);
  const lostSince = useRef<number | null>(null);
  const cameraOk = service.connection === 'open' && service.status?.camera === 'ok';

  useEffect(() => {
    if (src !== null || !cameraOk || !trackingScreen) {
      if (lostSince.current !== null && lost) {
        log({ event: 'tracking_lost', which: mode === 'hand_only' ? 'hand' : 'pen', durationMs: Math.round(performance.now() - lostSince.current) });
      }
      lostSince.current = null;
      setLost(false);
      return;
    }
    lostSince.current = performance.now();
    const id = setTimeout(() => setLost(true), 500);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [src, cameraOk, trackingScreen]);

  return (
    <div className={s.banners} role="status">
      {service.connection === 'reconnecting' && <div className={s.banner}>Reconnecting to camera service…</div>}
      {lost && (
        <div className={s.banner}>
          {mode === 'hand_only'
            ? 'Hand not visible: raise your pointing hand into the camera view'
            : 'Pen not visible: move it back into the camera view'}
        </div>
      )}
    </div>
  );
}

const PR = 16;
const PC = 2 * Math.PI * PR;

/**
 * Live progress while the thumbs-up forms (SPEC §4: show progress on gesture start).
 *
 * The gesture behind this used to be a one-second open-palm hold; it is now a
 * thumbs-up, which is held for less than half as long. The ring matters more
 * than it did, not less: a shorter hold gives less time to notice that
 * something is happening at all.
 */
export function HoldProgress() {
  const bindings = useActiveBindings();
  const active = bindings.some((b) => b.gesture === 'thumbs_up');
  const label = bindings.find((b) => b.gesture === 'thumbs_up')?.label ?? 'Menu';
  const [progress, setProgress] = useState<number | null>(null);
  useEffect(
    () =>
      onInput((e) => {
        if (e.kind !== 'gesture' || e.name !== 'thumbs_up') return;
        if (e.phase === 'start' || e.phase === 'progress') setProgress(e.progress ?? 0);
        else setProgress(null);
      }),
    [],
  );
  if (!active || progress === null) return null;
  return (
    <div className={s.palm} role="status">
      <svg width="40" height="40" viewBox="0 0 40 40" aria-hidden>
        <circle cx="20" cy="20" r={PR} fill="none" stroke="rgb(255 255 255 / 0.15)" strokeWidth="4" />
        <circle
          cx="20" cy="20" r={PR} fill="none" stroke="var(--accent)" strokeWidth="4" strokeLinecap="round"
          strokeDasharray={`${PC * progress} ${PC}`} transform="rotate(-90 20 20)"
        />
        <text x="20" y="25" textAnchor="middle" fontSize="15">👍</text>
      </svg>
      Hold still: {label}
    </div>
  );
}
