import { useEffect, useState, type CSSProperties } from 'react';
import { useContext, useEffects } from '../core/context';
import { useApp } from '../core/store';
import s from './FocusGlow.module.css';

/**
 * Ten seconds of focus, and the screen comes alive with colour (item 7).
 *
 * Bands of colour drift around the edges, bright shapes float up the sides, and
 * a few kind words come and go. It lasts for as long as the student stays
 * focused and grows a little the longer they do, and it fades away when they
 * look confused or leave.
 *
 * It stays out of the way of the work: the middle of the screen, where the
 * organ is, is left clear; nothing takes the pointer; and nothing is scored or
 * sent to the teacher. For anyone who has asked their computer for less motion
 * it is the colours alone, holding still.
 */
const WORDS = [
  'You are doing great',
  'Lovely focus',
  'Your brain is on fire — the good kind',
  'Keep going, this is how it sticks',
  'Look at you go',
];
const WORDS_EVERY_MS = 7000;
/** More shapes after this many seconds: staying with it is worth something. */
const GROWS_AT_S = [30, 60];
const SHAPES = ['🌟', '💛', '🎈', '🌸', '😊', '💜', '✨', '🦋', '🌈', '💚', '⭐', '🧡'];

interface Shape {
  text: string;
  style: CSSProperties;
}

/** Up either side, never through the middle. */
function makeShapes(count: number): Shape[] {
  return Array.from({ length: count }, (_, i) => {
    const across = 1 + ((i * 37) % 15);
    const seconds = 7 + ((i * 5) % 6);
    return {
      text: SHAPES[i % SHAPES.length]!,
      style: {
        [i % 2 ? 'right' : 'left']: `${across}%`,
        fontSize: `${30 + ((i * 13) % 28)}px`,
        animationDuration: `${seconds}s`,
        // Negative, so the first ones are already on their way up.
        animationDelay: `${-((i * 1.7) % seconds)}s`,
      },
    };
  });
}

export function FocusGlow() {
  const on = useEffects().celebrate;
  const paused = useApp((st) => st.paused);
  const level = useContext((c) => GROWS_AT_S.filter((t) => c.focusStreakS >= t).length);
  const [word, setWord] = useState(0);

  useEffect(() => {
    if (!on) return;
    const id = window.setInterval(() => setWord((w) => (w + 1) % WORDS.length), WORDS_EVERY_MS);
    return () => window.clearInterval(id);
  }, [on]);

  if (!on || paused) return null;
  return (
    <div className={s.glow} data-testid="focus-glow" data-level={level}>
      <div className={s.frame} aria-hidden>
        <div className={s.colours} />
      </div>
      <div aria-hidden>
        {makeShapes(12 + level * 6).map((shape, i) => (
          <span key={i} className={s.shape} style={shape.style}>
            {shape.text}
          </span>
        ))}
      </div>
      <p key={word} className={s.words} role="status">
        {WORDS[word]}
      </p>
    </div>
  );
}
