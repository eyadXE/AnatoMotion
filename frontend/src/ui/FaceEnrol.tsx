import { useEffect, useRef, useState } from 'react';
import { PREVIEW_URL } from '../app.config';
import { api } from '../core/api';
import { useAuth, type PublicUser } from '../core/auth';
import { startStudySession, stopStudySession } from '../core/session';
import s from './desk.module.css';

type State = 'opening' | 'ready' | 'capturing' | 'done' | 'failed';

/**
 * Enrol a face for fast sign-in (Phase IV item 6).
 *
 * Used in two places: straight after sign-up, and from Settings. Both show a
 * live preview first, because asking someone to "look at the camera" without
 * showing them what it sees is a poor way to take a biometric reading - they
 * cannot tell whether they are framed, lit, or even in shot.
 *
 * The camera is opened only for this, and released as soon as it is done or
 * skipped. That is the same promise the rest of the desk stage makes.
 */
export function FaceEnrol({
  onDone,
  onSkip,
  skipLabel = 'Skip for now',
}: {
  onDone: () => void;
  onSkip: () => void;
  skipLabel?: string;
}) {
  const user = useAuth((st) => st.user);
  const setUser = useAuth((st) => st.setUser);
  const [state, setState] = useState<State>('opening');
  const [error, setError] = useState<string | null>(null);
  const [src, setSrc] = useState('');
  const closed = useRef(false);

  // Open the camera for the preview, and make sure it closes on every exit path.
  useEffect(() => {
    closed.current = false;
    void startStudySession().then(() => {
      if (closed.current) return;
      setSrc(`${PREVIEW_URL}?t=${Date.now()}`);
      setState('ready');
    });
    return () => {
      closed.current = true;
      void stopStudySession();
    };
  }, []);

  async function capture() {
    if (!user) return;
    setState('capturing');
    setError(null);
    try {
      const res = await api<{ user: PublicUser; frames: number }>(`/users/${user.id}/face`, { method: 'POST' });
      setUser(res.user);
      setState('done');
      setTimeout(onDone, 900); // let them see that it worked
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not read your face.');
      setState('failed');
    }
  }

  return (
    <div className={s.field} style={{ gap: 'var(--space-3)' }}>
      <h1 className={s.title}>Set up face sign-in</h1>
      <p className={s.sub}>
        Optional. Next time you can look at the camera instead of typing your password.
      </p>

      <div className={s.faceStage}>
        {src && state !== 'opening' ? (
          <img className={s.faceVideo} src={src} alt="" />
        ) : (
          <span className={s.faceWaiting}>Opening the camera…</span>
        )}
        <span className={s.faceOval} aria-hidden />
        {state === 'done' && <span className={s.faceDone}>✓ Saved</span>}
      </div>

      <p className={s.sub} style={{ fontSize: 'var(--fs-caption)' }}>
        {state === 'capturing'
          ? 'Hold still — taking a few readings…'
          : 'Sit facing the camera, with your face inside the oval and some light on you.'}
      </p>

      {error && (
        <p className={s.error} role="alert">
          <span aria-hidden>!</span>
          {error}
        </p>
      )}

      <div className={s.actions}>
        <button
          className={`${s.button} ${s.primary}`}
          type="button"
          disabled={state === 'opening' || state === 'capturing' || state === 'done'}
          onClick={() => void capture()}
        >
          {state === 'capturing' ? 'Capturing…' : state === 'failed' ? 'Try again' : '◉ Capture my face'}
        </button>
        <button className={s.link} type="button" onClick={onSkip} disabled={state === 'capturing'}>
          {skipLabel}
        </button>
      </div>

      <p className={s.notice}>
        <b>What is kept.</b> A set of about 128 numbers describing your face — <b>not a photograph</b>,
        and they cannot be turned back into one. A small picture is saved as your profile avatar. Both
        stay on this machine, and <b>Settings → Delete face data</b> removes them. Your password keeps
        working either way.
      </p>
    </div>
  );
}
