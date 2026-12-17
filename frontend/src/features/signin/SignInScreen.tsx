import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useAuth } from '../../core/auth';
import { useApp } from '../../core/store';
import { DeskScreen } from '../../ui/DeskScreen';
import s from '../../ui/desk.module.css';

/**
 * Sign in (desk stage).
 *
 * Typed with the real keyboard on purpose: identifying yourself is setup, not
 * study, and the camera has not even been calibrated for this person yet. The
 * moment you are in, the keyboard stops being an input and the camera opens.
 */
export function SignInScreen() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const login = useAuth((st) => st.login);
  const loginWithFace = useAuth((st) => st.loginWithFace);
  const [scanning, setScanning] = useState(false);
  const busy = useAuth((st) => st.busy);
  const error = useAuth((st) => st.error);
  const clearError = useAuth((st) => st.clearError);
  const navigate = useApp((st) => st.navigate);
  const first = useRef<HTMLInputElement>(null);

  useEffect(() => {
    first.current?.focus();
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!username.trim() || !password) return;
    await login(username, password);
    // On success App.tsx swaps the stage; on failure the error line shows why.
  }

  return (
    <DeskScreen>
      <h1 className={s.title}>Sign in</h1>
      <p className={s.sub}>Your settings, calibration and assignments follow your account.</p>

      <form className={s.field} onSubmit={submit} style={{ gap: 'var(--space-3)' }}>
        <div className={s.field}>
          <label className={s.label} htmlFor="signin-username">
            Username
          </label>
          <input
            id="signin-username"
            ref={first}
            className={s.input}
            value={username}
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            disabled={busy}
            onChange={(e) => {
              setUsername(e.target.value);
              if (error) clearError();
            }}
          />
        </div>

        <div className={s.field}>
          <label className={s.label} htmlFor="signin-password">
            Password
          </label>
          <input
            id="signin-password"
            className={s.input}
            type="password"
            value={password}
            autoComplete="current-password"
            disabled={busy}
            onChange={(e) => {
              setPassword(e.target.value);
              if (error) clearError();
            }}
          />
        </div>

        {error && (
          <p className={s.error} role="alert">
            <span aria-hidden>!</span>
            {error}
          </p>
        )}

        <div className={s.actions}>
          <button className={`${s.button} ${s.primary}`} type="submit" disabled={busy || !username.trim() || !password}>
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
          <button
            className={s.button}
            type="button"
            disabled={busy}
            title="The camera opens for a moment, then closes again"
            onClick={async () => {
              setScanning(true);
              await loginWithFace();
              setScanning(false);
            }}
          >
            {scanning ? '◉ Look at the camera…' : '◉ Sign in with your face'}
          </button>
          <button className={s.link} type="button" onClick={() => navigate({ name: 'signup' })} disabled={busy}>
            Create an account
          </button>
        </div>
      </form>

      <p className={s.notice}>
        <b>Face sign-in</b> is optional and opt-in: enrol it in Settings once you are in. Only a set of
        numbers is stored — they cannot be turned back into a photograph — and everything stays on this
        machine. Your password always works.
      </p>

      <p className={s.notice}>
        <b>Demo accounts.</b> Teacher <code>hani</code> / <code>teach123</code>. Students <code>nour</code>,{' '}
        <code>omar</code>, <code>salma</code>, <code>karim</code>, <code>laila</code> — all <code>study123</code>.
      </p>
    </DeskScreen>
  );
}
