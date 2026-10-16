import styles from './TrackingChip.module.css';

export type TrackState = 'ok' | 'low' | 'lost';

const STATE_TEXT: Record<TrackState, string> = { ok: 'Tracked', low: 'Unsteady', lost: 'Not visible' };

interface Props {
  label: string;
  state: TrackState;
  /** Overrides the state text, e.g. "Fingertip" when the finger stands in for the pen. */
  detail?: string;
}

/** PEN / HAND tracking status (Figma `TrackingChip`). Color is always paired with text. */
export function TrackingChip({ label, state, detail }: Props) {
  const text = detail ?? STATE_TEXT[state];
  return (
    <span className={`${styles.chip} ${styles[state]}`} role="status" aria-label={`${label}: ${text}`}>
      <span className={styles.dot} aria-hidden />
      {label}
      <span className={styles.state}>{text}</span>
    </span>
  );
}
