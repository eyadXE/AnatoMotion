import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { PREVIEW_URL } from '../../app.config';
import { api } from '../../core/api';
import { useAuth } from '../../core/auth';
import { currentRoute, useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { usePointerSource, useServiceState, vision } from '../../input';
import { B, useBindings } from '../../input/bindings';
import { useGestureTarget } from '../../input/useGestureTarget';
import { GestureButton } from '../../ui/GestureButton';
import { ProgressSteps } from '../../ui/ProgressSteps';
import { Screen } from '../../ui/Screen';
import { GazeStep } from './GazeStep';
import s from './Calibration.module.css';

const STEPS = ['Show your pen', 'Raise your other hand', 'Reach the corners', 'Follow the dot'];
const PEN_STABLE_MS = 1000;
const CORNER_DWELL_MS = 1000;
const REPLY_TIMEOUT_MS = 1500;

/**
 * S1 Calibration: 3-step wizard with progressive disclosure (Hick's law), a
 * lighting check throughout, and "Skip, use defaults" always available.
 */
export function CalibrationScreen() {
  useScreen('calibration');
  /** Opened from the quiz for the gaze step alone: do that, then go back to it. */
  const gazeOnly = useApp((st) => currentRoute(st).params?.step === 'gaze');
  const [step, setStep] = useState(gazeOnly ? 3 : 0);
  const settings = useApp((st) => st.settings);
  const setSetting = useApp((st) => st.setSetting);
  const setPersisted = useApp((st) => st.setPersisted);
  const tutorialDone = useApp((st) => st.tutorialDone);
  const replace = useApp((st) => st.replace);
  const showToast = useApp((st) => st.showToast);
  const service = useServiceState();

  const role = useAuth((st) => st.user?.role);
  const back = useApp((st) => st.back);
  const finish = () => {
    setPersisted({ calibrated: true });
    // Remember it with the person too. Only this machine knew before, and
    // signing in replaced that with the profile's answer - so the wizard came
    // back at every single sign-in.
    const { user, profile, setProfile } = useAuth.getState();
    if (user) {
      if (profile) setProfile({ ...profile, calibration: { ...profile.calibration, done: true } });
      void api(`/users/${user.id}/profile`, { method: 'PUT', body: { calibration: { done: true } } }).catch(
        () => undefined, // offline: this machine still remembers
      );
    }
    if (gazeOnly) {
      back();
      return;
    }
    const next = role === 'teacher' ? 'teacher' : 'home';
    replace({ name: tutorialDone ? next : 'tutorial' });
  };
  const skip = () => {
    vision.send({ v: 1, type: 'calibrate', action: 'reset' });
    showToast('Using the default calibration');
    finish();
  };

  // Hand-only mode has no pen to show
  useEffect(() => {
    if (step === 0 && settings.mode === 'hand_only') setStep(1);
  }, [step, settings.mode]);

  useBindings(
    step === 1
      ? [B.point(), B.dwell(), B.confirm('Confirm', () => service.ndh?.present && setStep(2))]
      : [B.point(), B.dwell()],
  );

  const dark = service.status?.lighting === 'dark';
  return (
    <Screen crumbs={['Setup', 'Calibration']} back={false} sweeps={false}>
      <div className={s.wrap}>
        <ProgressSteps steps={STEPS} current={step} />
        {step === 0 && <PenStep onDone={() => setStep(1)} />}
        {step === 1 && (
          <HandStep
            dominant={settings.dominantHand}
            onSwitch={() => setSetting('dominantHand', settings.dominantHand === 'right' ? 'left' : 'right')}
            onConfirm={() => setStep(2)}
          />
        )}
        {step === 2 && <CornerStep onDone={() => setStep(3)} />}
        {/* Phase IV item 8: without this the gaze estimate is too far out to use. */}
        {step === 3 && <GazeStep onDone={finish} onSkip={finish} />}
        <div style={{ display: 'grid', justifyItems: 'center', gap: 8 }}>
          {dark ? (
            <span className={s.dark}>☀ It's a bit dark: turn on a light facing you</span>
          ) : (
            <span className={s.light}>☀ Lighting OK</span>
          )}
          {/* The gaze step has its own Skip, and takes it away while the dots
              run: one left here could be dwelled on by a hidden cursor. */}
          {step < 3 && (
            <GestureButton id="cal:skip" label="Skip, use defaults" className={s.skip} onSelect={skip} />
          )}
        </div>
      </div>
    </Screen>
  );
}

function Preview({ ok }: { ok: boolean }) {
  return (
    <div className={s.previewBox}>
      <img className={`${s.preview} ${ok ? s.previewOk : ''}`} src={PREVIEW_URL} alt="" />
    </div>
  );
}

function PenStep({ onDone }: { onDone: () => void }) {
  const service = useServiceState();
  const src = usePointerSource();
  const ok = service.tracking?.pen === 'ok' && src === 'pen';
  const [progress, setProgress] = useState(0);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;
  useEffect(() => {
    if (!ok) {
      setProgress(0);
      return;
    }
    const start = performance.now();
    let raf = 0;
    const tick = () => {
      const p = Math.min(1, (performance.now() - start) / PEN_STABLE_MS);
      setProgress(p);
      if (p >= 1) doneRef.current();
      else raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [ok]);
  return (
    <>
      <div className={s.title}>
        <h1>Show your pen</h1>
        <p>Hold the pen with the coloured tip in your pen hand, in front of the camera.</p>
      </div>
      <div className={s.main}>
        <Preview ok={ok} />
        <div className={s.side}>
          <div className={`${s.card} ${ok ? s.cardOk : ''}`}>
            {ok ? 'Pen found: hold it still…' : 'Looking for the coloured pen tip…'}
            <div className={s.meter}>
              <div style={{ width: `${progress * 100}%` }} />
            </div>
            <span className={s.small}>Moves on automatically after 1 s of steady tracking.</span>
          </div>
        </div>
      </div>
    </>
  );
}

function HandStep({ dominant, onSwitch, onConfirm }: { dominant: 'left' | 'right'; onSwitch: () => void; onConfirm: () => void }) {
  const service = useServiceState();
  const present = !!service.ndh?.present;
  const other = dominant === 'right' ? 'left' : 'right';
  return (
    <>
      <div className={s.title}>
        <h1>Raise your other hand</h1>
        <p>Hold your free hand open in front of the camera, palm facing the screen.</p>
      </div>
      <div className={s.main}>
        <Preview ok={present} />
        <div className={s.side}>
          <div className={`${s.card} ${present ? s.cardOk : ''}`}>
            <span className={s.small}>{present ? `✓ ${other.toUpperCase()} HAND DETECTED` : 'Waiting for your other hand…'}</span>
            We think you hold the pen in your <b>{dominant.toUpperCase()}</b> hand.
          </div>
          <div className={s.card}>
            👍 Hold thumbs-up to confirm
            <span className={s.small}>0.4 s with your {other} hand</span>
          </div>
          <GestureButton id="cal:switch" label="Switch hands" icon="⇄" onSelect={onSwitch} />
          <GestureButton id="cal:confirm" label="That's right, continue" variant="primary" thumbsUp disabled={!present} onSelect={onConfirm} />
        </div>
      </div>
    </>
  );
}

function CornerStep({ onDone }: { onDone: () => void }) {
  const [done, setDone] = useState<('tl' | 'br')[]>([]);
  const showToast = useApp((st) => st.showToast);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;

  useEffect(() => {
    vision.send({ v: 1, type: 'calibrate', action: 'start' });
  }, []);

  const hit = (corner: 'tl' | 'br', el: HTMLElement | null) => {
    if (!el || done.includes(corner)) return;
    const r = el.getBoundingClientRect();
    const screen = { x: (r.left + r.width / 2) / window.innerWidth, y: (r.top + r.height / 2) / window.innerHeight };
    const next = [...done, corner];
    let settled = false;
    const advance = (ok: boolean) => {
      if (settled) return;
      settled = true;
      off();
      if (!ok) showToast("Couldn't save the corner; using defaults for it");
      setDone(next);
      if (next.length === 2) setTimeout(() => doneRef.current(), 400);
    };
    const off = vision.onCalibration((m) => {
      if (m.step === 'corners' && m.corner === corner) advance(m.status === 'ok');
    });
    setTimeout(() => advance(false), REPLY_TIMEOUT_MS);
    if (!vision.send({ v: 1, type: 'calibrate', action: 'corner', corner, screen })) advance(false);
  };

  return (
    <>
      <div className={s.title}>
        <h1>Reach the corners</h1>
        <p>{done.length === 0 ? 'Point the pen at the top-left target and hold still.' : 'Now the bottom-right target.'}</p>
      </div>
      <div className={s.main} />
      <div className={s.cornerStage}>
        <Corner id="tl" style={{ left: '6%', top: '20%' }} done={done.includes('tl')} active={done.length === 0} onHit={hit} />
        <Corner id="br" style={{ right: '6%', bottom: '16%' }} done={done.includes('br')} active={done.length === 1} onHit={hit} />
      </div>
    </>
  );
}

function Corner({ id, style, done, active, onHit }: {
  id: 'tl' | 'br'; style: CSSProperties; done: boolean; active: boolean;
  onHit: (c: 'tl' | 'br', el: HTMLElement | null) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useGestureTarget(ref, { id: `cal:corner:${id}`, dwellMs: CORNER_DWELL_MS, disabled: !active, onSelect: () => onHit(id, ref.current) });
  return (
    <div ref={ref} className={`${s.corner} ${done ? s.cornerDone : ''}`} style={{ ...style, opacity: active || done ? 1 : 0.35 }}>
      {done ? '✓' : id === 'tl' ? '1' : '2'}
    </div>
  );
}
