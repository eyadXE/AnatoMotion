import { useEffect, useState } from 'react';
import { CAMERA_URL } from '../../app.config';
import s from './Viewer.module.css';

/**
 * The live camera image behind the 3D canvas (Phase IV item 3).
 *
 * The backend owns the webcam (OpenCV has it open for hand and pen tracking),
 * so the browser cannot open it too - a V4L2 device will not usually serve two
 * processes. Instead the service streams a **clean** MJPEG on `/camera`:
 * larger than the debug `/preview`, with nothing drawn on it, and running only
 * while the AR view is on.
 *
 * The stream lags the WebSocket poses slightly, so the organ can appear to
 * float a little ahead of the card. Keeping the stream small and the quality
 * modest is what holds that down; it is a limitation we state rather than hide.
 */
export function ArBackground({ active }: { active: boolean }) {
  const [failed, setFailed] = useState(false);
  // A new URL each time AR is switched on, so the browser starts a fresh stream
  // instead of reusing a dead cached one.
  const [src, setSrc] = useState('');

  useEffect(() => {
    setFailed(false);
    setSrc(active ? `${CAMERA_URL}?t=${Date.now()}` : '');
  }, [active]);

  if (!active) return null;
  return (
    <div className={s.arBackdrop} aria-hidden>
      {!failed && src && <img className={s.arVideo} src={src} alt="" onError={() => setFailed(true)} />}
      {failed && <p className={s.arError}>Camera stream unavailable — is the vision service running?</p>}
    </div>
  );
}
