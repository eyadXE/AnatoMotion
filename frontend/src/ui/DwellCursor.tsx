import { useCursor } from '../input';
import styles from './DwellCursor.module.css';

const R = 20;
const C = 2 * Math.PI * R;

/**
 * Figma `DwellCursor`: 40 px ring + 8 px dot. States: idle (white), over target
 * (teal), dwelling (teal ring filling clockwise), disabled (grey with a strike).
 * Dwell progress is shown only here, never inside buttons (SPEC §3.2).
 */
export function DwellCursor() {
  const c = useCursor();
  if (!c.visible) return null;
  return (
    <svg
      className={`${styles.cursor} ${styles[c.mode]}`}
      style={{ transform: `translate(${c.x}px, ${c.y}px)` }}
      viewBox="0 0 56 56"
      aria-hidden
    >
      {c.mode === 'dwelling' && <circle className={styles.track} cx="28" cy="28" r={R} />}
      <circle className={styles.ring} cx="28" cy="28" r={R} />
      {c.mode === 'dwelling' && (
        <circle className={styles.fill} cx="28" cy="28" r={R} strokeDasharray={`${C * c.progress} ${C}`} />
      )}
      <circle className={styles.dot} cx="28" cy="28" r="4" />
      {c.mode === 'disabled' && <line className={styles.strike} x1="14" y1="42" x2="42" y2="14" />}
    </svg>
  );
}
