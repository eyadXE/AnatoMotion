import { useEffect } from 'react';
import { APP_NAME } from '../../app.config';
import { useScreen } from '../../core/useScreen';
import { useBindings } from '../../input/bindings';

/** After Exit is confirmed. A browser tab can't always close itself, so we say so. */
export function GoodbyeScreen() {
  useScreen('goodbye');
  useBindings([]);
  useEffect(() => {
    window.close();
  }, []);
  return (
    <main style={{ height: '100vh', display: 'grid', placeContent: 'center', textAlign: 'center', gap: 16 }}>
      <h1 style={{ fontSize: 'var(--fs-display)' }}>See you next time</h1>
      <p style={{ color: 'var(--text-muted)', fontSize: 'var(--fs-body-lg)' }}>
        {APP_NAME} has stopped. You can close this window (and press Ctrl+C in the terminal).
      </p>
    </main>
  );
}
