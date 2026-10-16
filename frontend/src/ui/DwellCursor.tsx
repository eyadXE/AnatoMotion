import styles from './DwellCursor.module.css';

interface Props {
  x: number;
  y: number;
}

/**
 * The on-screen pointer: 40 px ring + 8 px centre dot (Figma `DwellCursor`).
 * M0 renders the idle state; over-target / dwelling / disabled arrive with
 * InteractionManager in M3.
 */
export function DwellCursor({ x, y }: Props) {
  return (
    <svg
      className={styles.cursor}
      style={{ transform: `translate(${x}px, ${y}px)` }}
      viewBox="0 0 40 40"
      aria-hidden
    >
      <circle className={styles.ring} cx="20" cy="20" r="18" />
      <circle className={styles.dot} cx="20" cy="20" r="4" />
    </svg>
  );
}
