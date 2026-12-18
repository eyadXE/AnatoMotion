import { useEffect, useRef, useState } from 'react';
import { useContext } from '../../core/context';
import { log } from '../../core/logger';
import s from './Viewer.module.css';

/**
 * A small reward for staying with it (item 7).
 *
 * The expression badge reports what the camera reads, which is honest but
 * one-sided: it has something to say when a student looks confused or tired,
 * and nothing at all when they are doing well. Watching somebody and only ever
 * remarking on the bad days is a strange way to behave.
 *
 * So: stay engaged, or smile, for `STREAK_S` without a break and a few balloons
 * go up. Then it stays quiet again for `COOLDOWN_S`, because a reward that
 * arrives constantly is wallpaper, and one that interrupts is worse than none.
 *
 * It is **decoration only**. Nothing is scored, nothing is sent to the teacher,
 * and the balloons do not take the pointer: they are `pointer-events: none` and
 * they drift off the top on their own.
 */
const STREAK_S = 45;
const COOLDOWN_S = 180;
const GOOD = new Set(['engaged', 'happy']);

interface Balloon {
  id: number;
  left: number;
  delay: number;
  hue: number;
  emoji: string;
}

const EMOJI = ['🎈', '🎈', '🎈', '⭐', '✨'];

export function FocusReward() {
  const expression = useContext((c) => c.expression);
  const visible = useContext((c) => c.faceVisible);
  const [balloons, setBalloons] = useState<Balloon[]>([]);
  const since = useRef<number | null>(null);
  const lastAt = useRef(-Infinity);

  useEffect(() => {
    const good = visible && GOOD.has(expression);
    if (!good) {
      since.current = null;
      return;
    }
    const now = performance.now() / 1000;
    if (since.current === null) {
      since.current = now;
      return;
    }
    if (now - since.current < STREAK_S || now - lastAt.current < COOLDOWN_S) return;

    lastAt.current = now;
    since.current = now;
    const batch = Array.from({ length: 7 }, (_, i) => ({
      id: now * 1000 + i,
      left: 6 + Math.random() * 88,
      delay: Math.random() * 1.2,
      hue: Math.floor(Math.random() * 360),
      emoji: EMOJI[Math.floor(Math.random() * EMOJI.length)]!,
    }));
    setBalloons(batch);
    log({ event: 'adaptation', rule: 'focus-reward', because: 'Focused for a while' });
    const id = window.setTimeout(() => setBalloons([]), 7000);
    return () => window.clearTimeout(id);
  }, [expression, visible]);

  if (balloons.length === 0) return null;
  return (
    <div className={s.reward} aria-hidden>
      {balloons.map((b) => (
        <span
          key={b.id}
          className={s.balloon}
          style={{
            left: `${b.left}%`,
            animationDelay: `${b.delay}s`,
            filter: `hue-rotate(${b.hue}deg)`,
          }}
        >
          {b.emoji}
        </span>
      ))}
      <span className={s.rewardWord} role="status">
        Nicely focused
      </span>
    </div>
  );
}
