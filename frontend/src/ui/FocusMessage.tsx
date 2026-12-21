import { useEffect, useRef } from 'react';
import { useEffects } from '../core/context';
import { useApp } from '../core/store';
import s from './FocusMessage.module.css';

/**
 * A kind word for staying focused (item 7).
 *
 * One message and one emoji, near the top, after thirty seconds of focus. When
 * it comes and goes is decided by the `deep-focus` rule in `core/context.ts`;
 * this only draws it. It never takes the pointer, and nothing is scored or sent
 * to the teacher.
 */
const MESSAGES = [
  ['🌟', 'Great focus — keep going!'],
  ['😊', 'You are doing really well!'],
  ['💪', 'Look at you go!'],
  ['🎉', 'Lovely concentration!'],
] as const;

export function FocusMessage() {
  const on = useEffects().celebrate;
  const paused = useApp((st) => st.paused);
  // A different one each time, and the same one for as long as it is up.
  const turn = useRef(0);
  useEffect(() => {
    if (!on) return;
    return () => {
      turn.current += 1;
    };
  }, [on]);

  if (!on || paused) return null;
  const [emoji, text] = MESSAGES[turn.current % MESSAGES.length]!;
  return (
    <div className={s.message} role="status" data-testid="focus-message">
      <span className={s.emoji} aria-hidden>
        {emoji}
      </span>
      {text}
    </div>
  );
}
