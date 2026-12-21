import { useEffect, useRef, useState } from 'react';
import { useActiveRules } from '../core/context';
import { log } from '../core/logger';
import s from './shell.module.css';

/**
 * Announces every adaptation, as soon as it starts applying.
 *
 * This is invariant 1 of the context design: an interface that quietly changes
 * its own behaviour is worse than one that does not adapt at all, because the
 * user cannot build a model of it (Norman: feedback, and a visible system
 * state). So each rule carries a sentence, and that sentence appears here.
 *
 * The banner shows for six seconds, then fades; the change itself stays in
 * force until the context that caused it goes away.
 */
const SHOW_MS = 6000;

export function AdaptiveBanner() {
  const rules = useActiveRules();
  const [message, setMessage] = useState<string | null>(null);
  const announced = useRef(new Set<string>());
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const ids = new Set(rules.map((r) => r.id));
    // Forget rules that stopped applying, so they announce again next time.
    for (const id of [...announced.current]) if (!ids.has(id)) announced.current.delete(id);

    const fresh = rules.find((r) => !announced.current.has(r.id));
    if (!fresh) return;
    announced.current.add(fresh.id);
    log({ event: 'adaptation', rule: fresh.id, because: fresh.because });
    if (fresh.speaksForItself) return; // it is its own announcement
    setMessage(fresh.because);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setMessage(null), SHOW_MS);
  }, [rules]);

  useEffect(() => () => void (timer.current && clearTimeout(timer.current)), []);

  if (!message) return null;
  return (
    <div className={s.adaptive} role="status" aria-live="polite">
      <span className={s.adaptiveIcon} aria-hidden>
        ◈
      </span>
      {message}
    </div>
  );
}
