import { useAuth } from '../core/auth';
import s from './shell.module.css';

/**
 * Who is signed in, in the top bar next to the tracking chips.
 *
 * Always visible during a study session, so on a shared laptop nobody records
 * their work against someone else's account. Items 6-8 extend this chip: face
 * identification confirms it, and the expression and gaze signals hang off the
 * same user.
 */
export function UserChip() {
  const user = useAuth((st) => st.user);
  if (!user) return null;
  const initials = user.name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? '')
    .join('');
  return (
    <div className={s.userChip} title={`${user.name} (${user.role})`}>
      <span className={s.userDot} style={{ background: `var(--sys-${user.avatarColor}, var(--accent))` }} aria-hidden>
        {initials}
      </span>
      <span className={s.userName}>
        {user.name.split(/\s+/)[0]}
        {user.role === 'teacher' && <b> · teacher</b>}
      </span>
    </div>
  );
}
