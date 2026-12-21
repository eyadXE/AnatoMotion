import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../../core/auth';
import { api } from '../../core/api';
import { useContext } from '../../core/context';
import { useApp } from '../../core/store';
import { vision } from '../../input';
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

type Phase = 'waiting' | 'running' | 'fitting' | 'failed';

export function GazeStep({ onDone, onSkip }: { onDone: () => void; onSkip: () => void }) {
  const [index, setIndex] = useState(-1);
  const [phase, setPhase] = useState<Phase>('waiting');
  const [failed, setFailed] = useState<string | null>(null);
  const [dropped, setDropped] = useState(0);
  const user = useAuth((st) => st.user);
  const faceVisible = useContext((c) => c.faceVisible);
  const showToast = useApp((st) => st.showToast);
  const cancelled = useRef(false);
  const started = useRef(false);

  /**
   * The cursor is hidden for the whole step, and this is not cosmetic: a dot
   * moving on screen is the one thing guaranteed to pull somebody's eyes, and
   * the pen cursor jitters whenever a hand is anywhere near the frame. Every
   * frame where the person looked at the cursor instead of the target is a
   * sample fitted to the wrong place. It is also what made this screen feel
   * glitchy - the dwell ring would start filling on the Skip button while the
   * person was trying to hold still.
   */
  useEffect(() => {
    document.documentElement.dataset.gazeCalibration = 'on';
    return () => {
      delete document.documentElement.dataset.gazeCalibration;
    };
  }, []);

  // Do not start until the camera can actually see a face. Running the
  // sequence into a camera that cannot see anyone is the commonest way to
  // spend twenty seconds and be told it failed.
  useEffect(() => {
    if (!faceVisible || started.current) return;
    started.current = true;
    cancelled.current = false;
    setPhase('running');
    vision.send({ v: 1, type: 'calibrate', action: 'gaze_reset' });

    (async () => {
      for (let i = 0; i < DOTS.length; i++) {
        if (cancelled.current) return;
        setIndex(i);
        const dot = DOTS[i]!;
        await wait(SETTLE_MS);
        for (let n = 0; n < SAMPLES_PER_DOT; n++) {
          if (cancelled.current) return;
          vision.send({ v: 1, type: 'calibrate', action: 'gaze', screen: dot });
          await wait(SAMPLE_MS / SAMPLES_PER_DOT);
        }
      }
      if (cancelled.current) return;
      setIndex(DOTS.length);
      setPhase('fitting');
      vision.send({ v: 1, type: 'calibrate', action: 'gaze_fit' });
    })();
  }, [faceVisible]);

  useEffect(() => {
    const off = vision.onCalibration((msg) => {
      if (msg.step !== 'gaze') return;
      if (msg.status === 'fail') {
        // A dropped sample is normal - a blink, a turn of the head. Only a
        // failure of the fit itself ends the step.
        if (msg.detail === 'face not visible') {
          setDropped((n) => n + 1);
          return;
        }
        if (msg.detail === 'reset' || msg.detail?.startsWith('bad target')) return;
        setPhase('failed');
        setFailed(msg.detail ?? 'could not fit');
        return;
      }
      if (msg.status === 'ok' && msg.weights && user) {
        // Save it with the person, not the machine: it is their eyes.
        void api(`/users/${user.id}/profile`, {
          method: 'PUT',
          body: { calibration: { gaze: msg.weights } },
        }).catch(() => undefined);
        const off = typeof msg.error === 'number' ? Math.round(msg.error * 100) : null;
        showToast(off === null ? 'Gaze calibrated' : `Gaze calibrated — about ${off}% of the screen accurate`);
        onDone();
      }
    });
    return () => {
      cancelled.current = true;
      off();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const retry = () => {
    setFailed(null);
    setDropped(0);
    setIndex(-1);
    started.current = false;
    setPhase('waiting');
  };

  return (
    <section className={s.step}>
      <h1>Follow the dot with your eyes</h1>
      <p className={s.hint}>
        {phase === 'failed'
          ? failed
          : phase === 'fitting'
            ? 'Working it out…'
            : phase === 'waiting'
              ? 'Sit so the camera can see your face, and put the pen down.'
              : `Keep your head still and look straight at the dot. ${index + 1} of ${DOTS.length}.`}
      </p>

      <div className={`${s.faceChip} ${faceVisible ? s.faceOk : s.faceMissing}`} role="status">
        {faceVisible ? '● Camera can see you' : '○ No face in view — move into the middle of the frame'}
      </div>

      {dropped > 6 && phase === 'running' && (
        <p className={s.hint}>
          {dropped} samples were missed because your face left the camera. Keep looking at the screen.
        </p>
      )}

      {phase === 'failed' ? (
        <div className={s.gazeActions}>
          <button className={s.textButton} type="button" onClick={retry}>
            Try again
          </button>
          <button className={s.textButton} type="button" onClick={onSkip}>
            Skip — everything else works without it
          </button>
        </div>
      ) : (
        <button className={s.textButton} type="button" onClick={onSkip}>
          Skip this step
        </button>
      )}

      {/* Full viewport, so a dot at 0.08 really is 8% of the screen. */}
      {phase === 'running' && (
        <div className={s.gazeOverlay} aria-hidden>
          {DOTS.map((dot, i) => (
            <span
              key={`${dot.x}-${dot.y}`}
              className={`${s.gazeDot} ${i === index ? s.gazeDotOn : ''} ${i < index ? s.gazeDotDone : ''}`}
              style={{ left: `${dot.x * 100}%`, top: `${dot.y * 100}%` }}
            />
          ))}
          <p className={s.gazeCount}>
            {index + 1} / {DOTS.length}
          </p>
        </div>
      )}
    </section>
  );
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
