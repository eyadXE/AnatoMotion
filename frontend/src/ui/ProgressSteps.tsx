import s from './steps.module.css';

/** Wizard progress (Figma S1): done steps green with ✓, current teal, upcoming grey. */
export function ProgressSteps({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className={s.steps} aria-label={`Step ${current + 1} of ${steps.length}`}>
      {steps.map((label, i) => (
        <li key={label} className={i < current ? s.done : i === current ? s.now : s.next}>
          {i > 0 && <span className={s.line} />}
          <span className={s.dot} />
          <span>{i < current ? '✓ ' : ''}{i + 1}. {label}</span>
        </li>
      ))}
    </ol>
  );
}

/** Lesson dots (Figma S6). */
export function ProgressDots({ count, current }: { count: number; current: number }) {
  return (
    <div className={s.dots} aria-label={`Lesson ${current + 1} of ${count}`}>
      {Array.from({ length: count }, (_, i) => (
        <i key={i} className={i < current ? s.dDone : i === current ? s.dNow : ''} />
      ))}
    </div>
  );
}
