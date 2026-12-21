import { useEffect, useState } from 'react';
import { loadOrgans, type Organ } from '../../core/content';
import { vision } from '../../input';
import type { Anchor } from '../../input/protocol';
import { useViewer } from './viewerStore';
import s from './Viewer.module.css';

/**
 * What the AR view is holding the organ on, and what to do if it is holding it
 * on nothing (item 3).
 *
 * The organ card is the only anchor. An AR view that shows no organ and no
 * reason is the most confusing state in the app, so this always says either
 * what it has found or what to hold up.
 */
export function ArHint() {
  const [anchor, setAnchor] = useState<Anchor | null>(null);
  const [organs, setOrgans] = useState<Organ[]>([]);
  const pinned = useViewer((v) => v.arPinned);
  const scale = useViewer((v) => v.arScale);

  useEffect(() => vision.onAnchor(setAnchor), []);
  useEffect(() => void loadOrgans().then(setOrgans), []);

  const name = anchor?.organ ? (organs.find((o) => o.id === anchor.organ)?.name ?? anchor.organ) : null;
  const size = scale === 1 ? 'life size' : `${scale.toFixed(1)}× life size`;

  if (pinned) {
    return (
      <div className={s.arHint}>
        📌 Pinned in place — you can put the card down. {size}. Press ⇋ Flip if it looks mirrored.
      </div>
    );
  }
  return (
    <div className={s.arHint}>
      ◳ AR ·{' '}
      {anchor
        ? `On your ${name ?? 'card'} — turn the card and the organ turns. ${size}.`
        : 'Hold an organ card up to the camera — on your phone, or printed from training/cards/.'}
    </div>
  );
}
