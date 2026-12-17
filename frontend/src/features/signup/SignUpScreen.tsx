import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useAuth, type Role } from '../../core/auth';
import { withoutSync } from '../../core/profileSync';
import { useApp } from '../../core/store';
import { DeskScreen } from '../../ui/DeskScreen';
import { FaceEnrol } from '../../ui/FaceEnrol';
import s from '../../ui/desk.module.css';

/**
 * Sign up (desk stage).
 *
 * Claiming the teacher role needs the access code from `config/default.yaml`
 * (`accounts.teacher_code`). Without that gate any student could grant
 * themselves the class roster - and since there is no admin role, nobody would
 * be able to take it back.
 */
export function SignUpScreen() {
  const [name, setName] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [role, setRole] = useState<Role>('student');
  const [teacherCode, setTeacherCode] = useState('');
  const [mismatch, setMismatch] = useState(false);
  /**
   * Sign-up is two steps: the details, then an optional face.
   *
   * The account exists after step one, so the face step runs signed in - which
   * is what lets it open the camera and store the reading against the new
   * account. Skipping it leaves a perfectly ordinary password account.
   */
  const [created, setCreated] = useState(false);

  const signup = useAuth((st) => st.signup);
  const busy = useAuth((st) => st.busy);
  const error = useAuth((st) => st.error);
  const clearError = useAuth((st) => st.clearError);
  const back = useApp((st) => st.back);
  const resetTo = useApp((st) => st.resetTo);
  const hydrateFromProfile = useApp((st) => st.hydrateFromProfile);
  const first = useRef<HTMLInputElement>(null);

  useEffect(() => {
    first.current?.focus();
  }, []);

  const ready = name.trim().length >= 2 && username.trim().length >= 3 && password.length >= 4 && !busy;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!ready) return;
    if (password !== confirm) {
      setMismatch(true);
      return;
    }
    setMismatch(false);
    const ok = await signup({ username, name, password, role, teacherCode: teacherCode || undefined });
    if (ok) setCreated(true);
  }

  /**
   * Leave the face step for the app proper: a teacher to their console, a
   * student to the camera check. App.tsx stays out of the way while sign-up is
   * on screen, so this screen decides when it is finished.
   */
  const leave = () => {
    const role = useAuth.getState().user?.role;
    const profile = useAuth.getState().profile;
    if (profile) withoutSync(() => hydrateFromProfile(profile));
    setCreated(false);
    resetTo(role === 'teacher' ? { name: 'console' } : { name: 'boot' });
  };

  function change<T>(set: (v: T) => void) {
    return (value: T) => {
      set(value);
      setMismatch(false);
      if (error) clearError();
    };
  }

  if (created) {
    return (
      <DeskScreen>
        <FaceEnrol onDone={leave} onSkip={leave} skipLabel="Skip — I'll use my password" />
      </DeskScreen>
    );
  }

  return (
    <DeskScreen>
      <h1 className={s.title}>Create an account</h1>
      <p className={s.sub}>One account per person, so progress and calibration stay yours.</p>

      <form onSubmit={submit} className={s.field} style={{ gap: 'var(--space-3)' }}>
        <div className={s.field}>
          <label className={s.label} htmlFor="su-name">
            Full name
          </label>
          <input
            id="su-name"
            ref={first}
            className={s.input}
            value={name}
            autoComplete="name"
            disabled={busy}
            onChange={(e) => change(setName)(e.target.value)}
          />
        </div>

        <div className={s.row}>
          <div className={s.field}>
            <label className={s.label} htmlFor="su-username">
              Username
            </label>
            <input
              id="su-username"
              className={s.input}
              value={username}
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              disabled={busy}
              onChange={(e) => change(setUsername)(e.target.value)}
            />
          </div>
        </div>

        <div className={s.row}>
          <div className={s.field}>
            <label className={s.label} htmlFor="su-password">
              Password
            </label>
            <input
              id="su-password"
              className={s.input}
              type="password"
              value={password}
              autoComplete="new-password"
              disabled={busy}
              onChange={(e) => change(setPassword)(e.target.value)}
            />
          </div>
          <div className={s.field}>
            <label className={s.label} htmlFor="su-confirm">
              Repeat password
            </label>
            <input
              id="su-confirm"
              className={s.input}
              type="password"
              value={confirm}
              autoComplete="new-password"
              disabled={busy}
              onChange={(e) => change(setConfirm)(e.target.value)}
            />
          </div>
        </div>

        <div className={s.field}>
          <span className={s.label}>I am a</span>
          <div className={s.roles} role="radiogroup" aria-label="Account type">
            <button
              type="button"
              role="radio"
              aria-checked={role === 'student'}
              className={`${s.role} ${role === 'student' ? s.roleOn : ''}`}
              onClick={() => change<Role>(setRole)('student')}
            >
              <b>Student</b>
              <span>Study organs, read assignments, take quizzes</span>
            </button>
            <button
              type="button"
              role="radio"
              aria-checked={role === 'teacher'}
              className={`${s.role} ${role === 'teacher' ? s.roleOn : ''}`}
              onClick={() => change<Role>(setRole)('teacher')}
            >
              <b>Teacher</b>
              <span>Also: manage students, set assignments and quizzes</span>
            </button>
          </div>
        </div>

        {role === 'teacher' && (
          <div className={s.field}>
            <label className={s.label} htmlFor="su-code">
              Teacher access code
            </label>
            <input
              id="su-code"
              className={s.input}
              value={teacherCode}
              spellCheck={false}
              disabled={busy}
              placeholder="Ask your department for this code"
              onChange={(e) => change(setTeacherCode)(e.target.value)}
            />
          </div>
        )}

        {mismatch && (
          <p className={s.error} role="alert">
            <span aria-hidden>!</span>
            The two passwords are not the same.
          </p>
        )}
        {error && (
          <p className={s.error} role="alert">
            <span aria-hidden>!</span>
            {error}
          </p>
        )}

        <div className={s.actions}>
          <button className={`${s.button} ${s.primary}`} type="submit" disabled={!ready}>
            {busy ? 'Creating…' : 'Create account'}
          </button>
          <button className={s.link} type="button" onClick={back} disabled={busy}>
            I already have an account
          </button>
        </div>
      </form>
    </DeskScreen>
  );
}
