import type { ReactNode } from 'react';
import { APP_NAME } from '../app.config';
import { contentUrl } from '../core/content';
import s from './desk.module.css';

/**
 * Layout for the desk stage (sign in, sign up, teacher console).
 *
 * Deliberately a plain keyboard interface: the camera is closed here, so there
 * is no pointer to dwell with. The badge states that out loud, because "the
 * camera only runs while you study" is a claim the user should be able to see.
 */
export function DeskScreen({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  return (
    <div className={s.wrap}>
      <div className={s.brand}>
        <img src={contentUrl('thumbs/heart.png')} alt="" />
        {APP_NAME}
      </div>
      <div className={s.stageBadge}>
        <span className={s.stageDot} aria-hidden />
        Camera off — it starts when you begin studying
      </div>
      <div className={`${s.card} ${wide ? s.wide : ''}`}>{children}</div>
    </div>
  );
}

/** Coloured initials, used wherever a person is listed. */
export function Avatar({ name, color }: { name: string; color: string }) {
  const initials = name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? '')
    .join('');
  return (
    <span className={s.avatar} style={{ background: `var(--sys-${color}, var(--accent))` }} aria-hidden>
      {initials}
    </span>
  );
}
