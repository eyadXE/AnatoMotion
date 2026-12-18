import { useEffect, useState } from 'react';
import { vision } from '../../input';
import type { Anchor } from '../../input/protocol';
import s from './Viewer.module.css';

/**
 * What the AR view is currently holding the organ on, and what to do if it is
 * holding it on nothing (item 3).
 *
 * Three things can anchor it, and they are not equally good, so the hint names
 * the one in use rather than listing all three forever. An AR view that shows
 * no organ and no reason is the most confusing state in the app.
 */
const WHAT: Record<Anchor['source'], string> = {
  card: 'Anchored to your organ card — turn it and the organ turns.',
  marker: 'Anchored to the marker — turn it and the organ turns.',
  palm: 'Anchored to your palm. Hold an organ card up for a steadier, life-size placement.',
};

export function ArHint() {
  const [anchor, setAnchor] = useState<Anchor | null>(null);
  useEffect(() => vision.onAnchor(setAnchor), []);

  return (
    <div className={s.arHint}>
      ◳ AR view ·{' '}
      {anchor
        ? WHAT[anchor.source]
        : 'Hold an organ card up to the camera (training/cards/), or the marker, or show an open palm.'}
    </div>
  );
}
