import { useEffect, useRef, useState } from 'react';
import { APP_NAME, PREVIEW_URL } from '../../app.config';
import { useAuth, type Role } from '../../core/auth';
import { contentUrl } from '../../core/content';
import { log } from '../../core/logger';
import { startStudySession } from '../../core/session';
import { useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { useServiceState } from '../../input';
import { GestureButton } from '../../ui/GestureButton';
import { Screen } from '../../ui/Screen';
import s from './Welcome.module.css';

type Step = 'action' | 'role' | 'scan';
type Action = 'in' | 'up';
type Scan = 'idle' | 'counting' | 'working' | 'failed';

//: Long enough for someone to settle into the oval and blink at least once -
//: the liveness check needs to see the eyes close and open.
const COUNT_FROM = 4;

/**
 * S1 Welcome: the whole of signing in and signing up, with nothing typed.
 *
 * There is no keyboard anywhere in this app, so there is no username and no
 * password - **your face is the account**. Three steps, each one a pointing
 * target:
 *
 * 1. *Sign in* or *Sign up*;
 * 2. *Student* or *Teacher* - on sign-up it sets your role, on sign-in it
 *    narrows the search to that group;
 * 3. look at the camera.
 *
 * New accounts are issued a name ("Student 07") because nobody can type one.
 * If the camera does not recognise you, you try again: there is no password to
 * fall back to, which is the price of a keyboard-free system and is stated
 * plainly on screen.
 */
export function WelcomeScreen() {
  useScreen('welcome');
  const [step, setStep] = useState<Step>('action');
  const [action, setAction] = useState<Action>('in');
  const [role, setRole] = useState<Role>('student');
  const [scan, setScan] = useState<Scan>('idle');
  const [count, setCount] = useState(COUNT_FROM);
  const [attempts, setAttempts] = useState(0);

  const faceSignup = useAuth((st) => st.faceSignup);
  const faceLogin = useAuth((st) => st.faceLogin);
  const error = useAuth((st) => st.error);
  const clearError = useAuth((st) => st.clearError);
  const showToast = useApp((st) => st.showToast);
  const service = useServiceState();
  const cameraReady = service.status?.camera === 'ok';
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // The face is the sign-in, so the camera has to be running before anyone is.
  useEffect(() => {
    void startStudySession();
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);

  function goBack() {
    clearError();
    setScan('idle');
    if (step === 'scan') setStep('role');
    else if (step === 'role') setStep('action');
  }

  function choose(next: Action) {
    clearError();
    setAction(next);
    setStep('role');
  }

  function pickRole(picked: Role) {
    clearError();
    setRole(picked);
    setStep('scan');
    setScan('counting');
    setCount(COUNT_FROM);
    countdown(COUNT_FROM, picked);
  }

  /** Count down out loud, then take the reading. */
  function countdown(left: number, who: Role) {
    if (left <= 0) {
      void capture(who);
      return;
    }
    setCount(left);
    timer.current = setTimeout(() => countdown(left - 1, who), 900);
  }

  async function capture(who: Role) {
    setScan('working');
    const started = performance.now();
    const ok = action === 'up' ? await faceSignup(who) : await faceLogin(who);
    log({
      event: 'select',
      targetId: `welcome:${action === 'up' ? 'signup' : 'signin'}:${who}`,
      method: 'dwell',
      dwellMs: Math.round(performance.now() - started),
    });
    if (ok) {
      const user = useAuth.getState().user;
      showToast(action === 'up' ? `Welcome, ${user?.name}` : `Welcome back, ${user?.name}`);
      // App.tsx takes it from here: a teacher to their console, a student to
      // the camera check and then their modules.
      return;
    }
    setAttempts((n) => n + 1);
    setScan('failed');
  }

  const roleLabel = action === 'up' ? 'I am a' : 'Sign in as';

  useBindings(
    step === 'action'
      ? [B.point(), B.dwell(), B.tap()]
      : [B.point(), B.dwell(), B.tap(), B.back(goBack), B.stroke('sweep_right', 'Back', goBack)],
  );

  return (
    <Screen crumbs={['Welcome']} back={false}>
      <div className={s.wrap}>
        {step === 'action' && (
          <>
            <div className={s.logo} aria-hidden>
              <img src={contentUrl('thumbs/heart.png')} alt="" />
            </div>
            <h1 className={s.title}>{APP_NAME}</h1>
            <p className={s.sub}>
              Learn anatomy with your hands. No keyboard, no password — the camera knows you by your face.
            </p>
            <div className={s.menu}>
              <GestureButton
                id="welcome:signin"
                icon="◉"
                variant="primary"
                className={s.tall}
                label={
                  <span>
                    Sign in<small>Look at the camera and it finds your account</small>
                  </span>
                }
                ariaLabel="Sign in with your face"
                onSelect={() => choose('in')}
              />
              <GestureButton
                id="welcome:signup"
                icon="＋"
                className={s.tall}
                label={
                  <span>
                    Sign up<small>First time here — we take one look and make you an account</small>
                  </span>
                }
                ariaLabel="Sign up with your face"
                onSelect={() => choose('up')}
              />
            </div>
          </>
        )}

        {step === 'role' && (
          <>
            <h1 className={s.title}>{roleLabel}…</h1>
            <p className={s.sub}>
              {action === 'up'
                ? 'This decides what you can do. A teacher sets the modules; a student studies them.'
                : 'This narrows the search to your group, so the camera has fewer faces to tell apart.'}
            </p>
            <div className={s.menu}>
              <GestureButton
                id="welcome:role:student"
                icon="🎓"
                variant="primary"
                className={s.tall}
                label={
                  <span>
                    Student<small>Study the modules your teacher sets, and take the quizzes</small>
                  </span>
                }
                onSelect={() => pickRole('student')}
              />
              <GestureButton
                id="welcome:role:teacher"
                icon="☰"
                className={s.tall}
                label={
                  <span>
                    Teacher<small>Give out modules, and see how the class is getting on</small>
                  </span>
                }
                onSelect={() => pickRole('teacher')}
              />
            </div>
            <GestureButton id="welcome:back" label="Back" icon="◀" onSelect={goBack} />
          </>
        )}

        {step === 'scan' && (
          <>
            <h1 className={s.title}>
              {scan === 'working' ? 'Looking…' : scan === 'failed' ? 'Let’s try that again' : 'Look at the camera'}
            </h1>
            <p className={s.sub}>
              Put your face inside the oval, with some light on you — and <b>blink</b>, so we know you
              are really there and not a photograph.
            </p>

            <div className={s.stage}>
              {cameraReady ? (
                <img className={s.video} src={PREVIEW_URL} alt="" />
              ) : (
                <span className={s.waiting}>Opening the camera…</span>
              )}
              <span className={`${s.oval} ${scan === 'counting' ? s.ovalOn : ''}`} aria-hidden />
              {scan === 'counting' && <span className={s.count}>{count}</span>}
              {scan === 'working' && (
                <span className={s.result}>
                  <span>Hold still…</span>
                </span>
              )}
            </div>

            {error && (
              <p className={s.error} role="alert">
                <span aria-hidden>!</span>
                {error}
              </p>
            )}
            {attempts >= 2 && scan === 'failed' && (
              <p className={s.note}>
                Still not working? Turn a light towards you, take off a hat or sunglasses, and sit a little
                closer — about an arm’s length from the screen.
              </p>
            )}

            {scan === 'failed' && (
              <div className={s.row}>
                <GestureButton
                  id="welcome:retry"
                  label="Try again"
                  icon="↻"
                  variant="primary"
                  onSelect={() => {
                    clearError();
                    setScan('counting');
                    setCount(COUNT_FROM);
                    countdown(COUNT_FROM, role);
                  }}
                />
                <GestureButton id="welcome:back2" label="Back" icon="◀" onSelect={goBack} />
              </div>
            )}
          </>
        )}
      </div>
    </Screen>
  );
}
