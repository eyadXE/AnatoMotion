import { useEffect, useRef } from 'react';
import { APP_NAME, DEV_INPUT } from '../../app.config';
import { useAuth } from '../../core/auth';
import { useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { useServiceState } from '../../input';
import { useBindings } from '../../input/bindings';
import s from './Boot.module.css';

type StepState = 'ok' | 'wait' | 'bad';

/**
 * S0: waits for the vision service, camera and models. No input needed.
 * First run -> calibration; later runs -> start menu (calibration is reused).
 */
export function BootScreen() {
  useScreen('boot');
  useBindings([]);
  const service = useServiceState();
  const calibrated = useApp((st) => st.calibrated);
  const replace = useApp((st) => st.replace);
  const role = useAuth((st) => st.user?.role);
  const st = service.status;
  const connected = service.connection === 'open';
  const ready = connected && st?.camera === 'ok' && st.models.hands === 'ok';
  const done = useRef(false);

  useEffect(() => {
    const go = () => {
      if (done.current) return;
      done.current = true;
      // A teacher goes to their own screen; a student to the start menu.
      replace({ name: calibrated ? (role === 'teacher' ? 'teacher' : 'home') : 'calibration' });
    };
    if (ready) {
      const id = setTimeout(go, 700);
      return () => clearTimeout(id);
    }
    // Dev mouse mode can run the UI without a camera (never in normal runs).
    if (DEV_INPUT) {
      const id = setTimeout(go, 2500);
      return () => clearTimeout(id);
    }
  }, [ready, calibrated, replace, role]);

  const steps: { label: string; state: StepState; detail: string }[] = [
    { label: 'Camera service', state: connected ? 'ok' : 'wait', detail: connected ? 'Connected' : 'Starting…' },
    {
      label: 'Camera',
      state: !connected ? 'wait' : st?.camera === 'ok' ? 'ok' : 'bad',
      detail: !connected ? '' : st?.camera === 'ok' ? 'Ready' : 'No camera found. Plug in a webcam and the app will retry automatically.',
    },
    {
      label: 'Hand model',
      state: !connected ? 'wait' : st?.models.hands === 'ok' ? 'ok' : 'bad',
      detail: !connected ? '' : st?.models.hands === 'ok' ? 'Loaded' : 'Missing: run scripts/setup_ubuntu.sh to download it.',
    },
    {
      label: 'Pen detector',
      state: !connected ? 'wait' : st?.models.pen === 'missing' ? 'bad' : 'ok',
      detail: !connected ? '' : st?.models.pen === 'yolo' ? 'AI (YOLO)' : st?.models.pen === 'color' ? 'Colour mode (AI model not trained yet)' : 'Missing',
    },
  ];

  return (
    <main className={s.wrap}>
      <h1 className={s.title}>{APP_NAME}</h1>
      <p className={s.sub}>Getting the camera ready…</p>
      <ul className={s.steps}>
        {steps.map((step) => (
          <li key={step.label} className={s[step.state]}>
            <span className={s.mark} aria-hidden>{step.state === 'ok' ? '✓' : step.state === 'bad' ? '!' : ''}</span>
            <b>{step.label}</b>
            <span>{step.detail}</span>
          </li>
        ))}
      </ul>
    </main>
  );
}
