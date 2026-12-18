import { useEffect, useState } from 'react';
import { useAuth } from '../../core/auth';
import type { FocusMonitor } from '../../core/focusMonitor';
import s from './Quiz.module.css';

/**
 * What the invigilation is doing, while it is doing it (R5).
 *
 * The first version of this feature was invisible, and that made it look
 * broken in two different ways at once:
 *
 * * a student who had never calibrated their gaze had **no gaze estimate at
 *   all**, so only "your face left the camera" could ever fire - and nothing
 *   on screen said so;
 * * when it did fire, nothing showed that it had been watching all along.
 *
 * So the strip is always there during a quiz. It says what is being measured,
 * which half of it is working, and what it currently sees. A monitor that
 * cannot be seen cannot be trusted or argued with.
 */
export function AttentionStrip({ monitor }: { monitor: FocusMonitor }) {
  const calibratedGaze = useAuth((st) => Boolean(st.profile?.calibration?.gaze));
  const [, tick] = useState(0);

  // The monitor is a plain object, not a store: poll it a few times a second.
  useEffect(() => {
    const id = window.setInterval(() => tick((n) => n + 1), 300);
    return () => window.clearInterval(id);
  }, []);

  const away = monitor.reason !== null;
  const seconds = monitor.awayFor();
  return (
    <div className={`${s.attention} ${away ? s.attentionAway : ''}`} role="status">
      <span aria-hidden>👁</span>
      <span>
        {away
          ? monitor.reason === 'no_face'
            ? `Can't see your face — ${seconds.toFixed(0)}s`
            : `Looking away — ${seconds.toFixed(0)}s`
          : 'Watching your attention'}
      </span>
      <small>
        {calibratedGaze
          ? 'gaze + face'
          : 'face only — calibrate gaze in Settings for the full check'}
      </small>
    </div>
  );
}
