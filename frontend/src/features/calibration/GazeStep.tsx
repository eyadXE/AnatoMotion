import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../../core/auth';
import { api } from '../../core/api';
import { useContext } from '../../core/context';
import { useApp } from '../../core/store';
import { vision } from '../../input';
import { GestureButton } from '../../ui/GestureButton';
import s from './Calibration.module.css';

/**
 * Where the dots sit, as fractions of the **whole screen**.
 *
 * Nine of them, in a 3x3 grid, inset far enough from the edges that nobody has
 * to strain. The mapping is a linear fit from eye features to screen position,
 * so it is only as good as the spread of the points it was fitted on: five
 * points in the middle of the screen can only describe the middle of the
 * screen.
 *
 * **These must be positioned against the viewport, not against a box on the
 * page.** The first version drew them inside a 900x440 panel in the middle of
 * the page while telling the fit they were at 10% and 90% of the screen. The
 * mapping that came out was squeezed into the middle third and shifted, the
 * gaze estimate never reached an edge, and "looking away" could not be
 * detected at all - which is exactly how it behaved however many times anyone
 * recalibrated. The overlay below is `position: fixed; inset: 0` for that
 * reason, and the service now rejects any target outside 0..1 as a second line
 * of defence.
 */
const DOTS: { x: number; y: number }[] = [
  { x: 0.5, y: 0.5 },
  { x: 0.08, y: 0.08 },
  { x: 0.5, y: 0.08 },
  { x: 0.92, y: 0.08 },
  { x: 0.92, y: 0.5 },
  { x: 0.92, y: 0.92 },
  { x: 0.5, y: 0.92 },
  { x: 0.08, y: 0.92 },
  { x: 0.08, y: 0.5 },
];

/** Time on each dot: a moment to find it, then the samples. */
const SETTLE_MS = 700;
const SAMPLE_MS = 700;
const SAMPLES_PER_DOT = 5;

/** The service answers a fit at once; no answer by now means it is not there. */
const FIT_TIMEOUT_MS = 4000;

type Phase = 'waiting' | 'running' | 'fitting' | 'failed';

/** The service's reason, in words that say what to do about it. */
function explain(detail: string | undefined): string {
  if (detail?.startsWith('only')) {
    return 'The camera lost your face for too many of the dots. Sit a little closer, with light on your face, and try again.';
  }
  if (detail?.startsWith('too inaccurate')) {
    return `That did not come out accurate enough to use — ${detail.replace('too inaccurate ', '')}. Keep your head still and move only your eyes, then try again.`;
  }
  return 'The calibration could not be worked out. Try again, facing the camera.';
}

export function GazeStep({ onDone, onSkip }: { onDone: () => void; onSkip: () => void }) {
  const [index, setIndex] = useState(-1);
  const [phase, setPhase] = useState<Phase>('waiting');
  const [failed, setFailed] = useState<string | null>(null);
  const faceVisible = useContext((c) => c.faceVisible);
  const showToast = useApp((st) => st.showToast);
  const latestDone = useRef(onDone);
  latestDone.current = onDone;
  const running = phase === 'running';

  /**
   * The cursor is hidden while the dots are up, and this is not cosmetic: a dot
   * moving on screen is the one thing guaranteed to pull somebody's eyes. Every
   * frame where the person looked at the cursor instead of the target is a
   * sample fitted to the wrong place.
   *
   * Hiding it would not be enough on its own - an invisible cursor can still
   * dwell on a button - so while the dots run there are no buttons on the page,
   * and the service stops looking for the pen and the hands altogether.
   */
  useEffect(() => {
    if (!running) return;
    document.documentElement.dataset.gazeCalibration = 'on';
    return () => {
      delete document.documentElement.dataset.gazeCalibration;
    };
  }, [running]);

  // Do not start until the camera can actually see a face. Running the
  // sequence into a camera that cannot see anyone is the commonest way to
  // spend twenty seconds and be told it failed.
  useEffect(() => {
    if (phase === 'waiting' && faceVisible) setPhase('running');
  }, [phase, faceVisible]);

  /**
   * The sequence. It belongs to the `running` phase and to nothing else, so
   * "Try again" only has to go back to `waiting` to get a complete new run, and
   * leaving the phase for any reason stops the one in progress.
   */
  useEffect(() => {
    if (phase !== 'running') return;
    let stopped = false;
    vision.send({ v: 1, type: 'calibrate', action: 'gaze_reset' });

    void (async () => {
      for (let i = 0; i < DOTS.length; i++) {
        setIndex(i);
        const dot = DOTS[i]!;
        await wait(SETTLE_MS);
        for (let n = 0; n < SAMPLES_PER_DOT; n++) {
          if (stopped) return;
          vision.send({ v: 1, type: 'calibrate', action: 'gaze', screen: dot });
          await wait(SAMPLE_MS / SAMPLES_PER_DOT);
        }
        if (stopped) return;
      }
      setPhase('fitting');
    })();
    return () => {
      stopped = true;
    };
  }, [phase]);

  /** Ask for the fit, and take the answer - or the lack of one. */
  useEffect(() => {
    if (phase !== 'fitting') return;
    const fail = (why: string) => {
      setFailed(why);
      setPhase('failed');
    };
    const timer = window.setTimeout(
      () => fail('The camera service did not answer. Check that it is running, then try again.'),
      FIT_TIMEOUT_MS,
    );
    const off = vision.onCalibration((msg) => {
      if (msg.step !== 'gaze') return;
      if (msg.status === 'ok' && msg.weights) {
        const accuracy = typeof msg.error === 'number' ? Math.round(msg.error * 100) : null;
        saveGaze(msg.weights);
        showToast(
          accuracy === null ? 'Gaze calibrated' : `Gaze calibrated — accurate to about ${accuracy}% of the screen`,
        );
        latestDone.current();
      } else if (msg.status === 'fail' && msg.detail !== 'face not visible') {
        fail(explain(msg.detail)); // a late dropped sample is not a verdict on the fit
      }
    });
    vision.send({ v: 1, type: 'calibrate', action: 'gaze_fit' });
    return () => {
      window.clearTimeout(timer);
      off();
    };
  }, [phase, showToast]);

  const retry = () => {
    setFailed(null);
    setIndex(-1);
    setPhase('waiting');
  };

  if (running) {
    // Full viewport, so a dot at 0.08 really is 8% of the screen - and nothing
    // else on the page to look at, or to select by accident.
    return (
      <div className={s.gazeOverlay} data-testid="gaze-dots">
        {DOTS.map((dot, i) => (
          <span
            key={`${dot.x}-${dot.y}`}
            className={`${s.gazeDot} ${i === index ? s.gazeDotOn : ''} ${i < index ? s.gazeDotDone : ''}`}
            style={{ left: `${dot.x * 100}%`, top: `${dot.y * 100}%` }}
          />
        ))}
        <p className={s.gazeCount} role="status">
          {faceVisible ? `${Math.max(index, 0) + 1} / ${DOTS.length}` : 'Come back into view of the camera'}
        </p>
      </div>
    );
  }

  return (
    <section className={s.step}>
      <h1>Follow the dot with your eyes</h1>
      <p className={s.hint}>
        {phase === 'failed'
          ? failed
          : phase === 'fitting'
            ? 'Working it out…'
            : 'Put the pen down and sit so the camera can see your face. Keep your head still and look at each dot until it moves.'}
      </p>

      <div className={`${s.faceChip} ${faceVisible ? s.faceOk : s.faceMissing}`} role="status">
        {faceVisible ? '● Camera can see you' : '○ No face in view — move into the middle of the frame'}
      </div>

      {phase !== 'fitting' && (
        <div className={s.gazeActions}>
          {phase === 'failed' && (
            <GestureButton id="gaze:retry" label="Try again" icon="⟲" variant="primary" onSelect={retry} />
          )}
          <GestureButton id="gaze:skip" label="Skip — use the app without gaze" onSelect={onSkip} />
        </div>
      )}
    </section>
  );
}

/** Saved with the person, not the machine: it is their eyes. */
function saveGaze(gaze: number[][]): void {
  const { user, profile, setProfile } = useAuth.getState();
  if (!user) return;
  // Into the store first: the screen we are about to return to reads it there.
  if (profile) setProfile({ ...profile, calibration: { ...profile.calibration, gaze } });
  void api(`/users/${user.id}/profile`, { method: 'PUT', body: { calibration: { gaze } } }).catch(() =>
    useApp.getState().showToast('Calibrated for now — it could not be saved for next time'),
  );
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
