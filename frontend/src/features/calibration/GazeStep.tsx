import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../../core/auth';
import { api } from '../../core/api';
import { useApp } from '../../core/store';
import { vision } from '../../input';
import s from './Calibration.module.css';

/** Where the five dots sit, as fractions of the screen. Corners plus the middle. */
const DOTS: { x: number; y: number }[] = [
  { x: 0.5, y: 0.5 },
  { x: 0.1, y: 0.12 },
  { x: 0.9, y: 0.12 },
  { x: 0.9, y: 0.88 },
  { x: 0.1, y: 0.88 },
];

const LOOK_MS = 1200; // how long to rest on each dot
const SAMPLES_PER_DOT = 4;

/**
 * Gaze calibration (Phase IV item 8).
 *
 * Five dots, about twenty seconds, once per person. Without it the gaze
 * estimate is far enough out to be useless, because where a pupil sits in an
 * eye means different things on different faces and at different seating
 * positions. The fitted mapping is saved in the user's profile, so this is a
 * one-time cost.
 *
 * The samples are taken in the vision service - the features come from the face
 * mesh - and only the fitted weights come back here to be stored.
 */
export function GazeStep({ onDone, onSkip }: { onDone: () => void; onSkip: () => void }) {
  const [index, setIndex] = useState(0);
  const [failed, setFailed] = useState<string | null>(null);
  const user = useAuth((st) => st.user);
  const showToast = useApp((st) => st.showToast);
  const cancelled = useRef(false);

  useEffect(() => {
    cancelled.current = false;
    vision.send({ v: 1, type: 'calibrate', action: 'gaze_reset' });

    (async () => {
      for (let i = 0; i < DOTS.length; i++) {
        if (cancelled.current) return;
        setIndex(i);
        const dot = DOTS[i]!;
        // Settle first: people look at a dot a moment after it appears.
        await wait(LOOK_MS / 2);
        for (let n = 0; n < SAMPLES_PER_DOT; n++) {
          if (cancelled.current) return;
          vision.send({ v: 1, type: 'calibrate', action: 'gaze', screen: dot });
          await wait(LOOK_MS / (2 * SAMPLES_PER_DOT));
        }
      }
      if (cancelled.current) return;
      setIndex(DOTS.length);
      vision.send({ v: 1, type: 'calibrate', action: 'gaze_fit' });
    })();

    const off = vision.onCalibration((msg) => {
      if (msg.step !== 'gaze') return;
      if (msg.status === 'fail' && msg.detail !== 'face not visible') {
        setFailed(msg.detail ?? 'could not fit');
        return;
      }
      if (msg.status === 'ok' && msg.weights && user) {
        // Save it with the person, not the machine: it is their eyes.
        void api(`/users/${user.id}/profile`, {
          method: 'PUT',
          body: { calibration: { gaze: msg.weights } },
        }).catch(() => undefined);
        showToast('Gaze calibrated');
        onDone();
      }
    });
    return () => {
      cancelled.current = true;
      off();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const done = index >= DOTS.length;
  return (
    <section className={s.step}>
      <h1>Follow the dot with your eyes</h1>
      <p className={s.hint}>
        {failed
          ? 'That did not work. You can skip this — everything else still works without it.'
          : done
            ? 'Working it out…'
            : `Keep your head still and look straight at the dot. ${index + 1} of ${DOTS.length}.`}
      </p>
      <div className={s.gazeStage}>
        {DOTS.map((dot, i) => (
          <span
            key={`${dot.x}-${dot.y}`}
            className={`${s.gazeDot} ${i === index ? s.gazeDotOn : ''} ${i < index ? s.gazeDotDone : ''}`}
            style={{ left: `${dot.x * 100}%`, top: `${dot.y * 100}%` }}
          />
        ))}
      </div>
      <button className={s.textButton} type="button" onClick={onSkip}>
        Skip this step
      </button>
    </section>
  );
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
