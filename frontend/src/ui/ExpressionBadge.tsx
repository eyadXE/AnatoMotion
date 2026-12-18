import { useContext } from '../core/context';
import type { Expression } from '../input/protocol';
import s from './ExpressionBadge.module.css';

/**
 * Item 7, as the student sees it: what the camera currently reads from their
 * face, while they are studying.
 *
 * Two deliberate choices:
 *
 * 1. **It is always visible while the face pipeline is running.** A camera that
 *    watches a face and says nothing about what it sees is the thing people
 *    object to; one that shows its reading back can be argued with. When no
 *    face is in view it says so, rather than quietly showing a stale state.
 * 2. **It says where the reading comes from.** "From facial movement" is the
 *    honest description - MediaPipe measures 52 muscle movements, and calling
 *    the result an emotion would be a claim the method cannot support
 *    (Barrett et al., 2019).
 */
const FACE: Record<Expression, { icon: string; word: string }> = {
  engaged: { icon: '🙂', word: 'Focused' },
  happy: { icon: '😊', word: 'Happy' },
  sad: { icon: '🙁', word: 'Down' },
  confused: { icon: '🤔', word: 'Confused' },
  frustrated: { icon: '😣', word: 'Frustrated' },
  tired: { icon: '😴', word: 'Tired' },
};

/** States worth drawing attention to; the rest sit quietly. */
const NOTABLE = new Set<Expression>(['confused', 'frustrated', 'tired', 'sad']);

export function ExpressionBadge({ className = '' }: { className?: string }) {
  const expression = useContext((c) => c.expression);
  const confidence = useContext((c) => c.expressionConfidence);
  const visible = useContext((c) => c.faceVisible);

  if (!visible) {
    return (
      <div className={`${s.badge} ${s.away} ${className}`} role="status">
        <span className={s.icon} aria-hidden>
          👤
        </span>
        <span className={s.text}>
          <b>No face in view</b>
          <small>Expression monitoring is paused</small>
        </span>
      </div>
    );
  }

  const { icon, word } = FACE[expression];
  const pct = Math.round(confidence * 100);
  return (
    <div
      className={`${s.badge} ${NOTABLE.has(expression) ? s.notable : ''} ${className}`}
      role="status"
      aria-label={`Expression: ${word}, confidence ${pct} per cent, from facial movement`}
    >
      <span className={s.icon} aria-hidden>
        {icon}
      </span>
      <span className={s.text}>
        <b>{word}</b>
        <small>{pct}% · from facial movement</small>
      </span>
      <span className={s.meter} aria-hidden>
        <i style={{ width: `${pct}%` }} />
      </span>
    </div>
  );
}
