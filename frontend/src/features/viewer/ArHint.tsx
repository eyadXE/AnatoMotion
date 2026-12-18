import { useEffect, useState } from 'react';
import { vision } from '../../input';
import type { Anchor } from '../../input/protocol';
import s from './Viewer.module.css';

/**
 * What the AR view is currently holding the organ on, and what to do if it is
 * holding it on nothing (item 3).
 *
 * The organ card is the only anchor now. It used to try a marker, then the
 * card, then the open palm - and three ways to fail is not three ways to
 * succeed: the palm pose wobbled badly, and having the organ silently change
 * which of the three it was following made a bad pose impossible to diagnose.
 *
 * An AR view that shows no organ and no reason is the most confusing state in
 * the app, so the hint always says either what it is holding on to or what to
 * hold up.
 */
const WHAT: Record<Anchor['source'], string> = {
  card: 'On your organ card — turn the card and the organ turns. ⇋ Flip if it looks mirrored.',
  marker: 'On the marker.',
  palm: 'On your palm.',
};

export function ArHint() {
  const [anchor, setAnchor] = useState<Anchor | null>(null);
  useEffect(() => vision.onAnchor(setAnchor), []);

  return (
    <div className={s.arHint}>
      ◳ AR view ·{' '}
      {anchor
        ? WHAT[anchor.source]
        : 'Hold an organ card up to the camera — on your phone, or printed from training/cards/.'}
    </div>
  );
}
