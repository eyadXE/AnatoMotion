import { useEffect, useState } from 'react';
import { loadOrgans, type Organ } from '../../core/content';
import { vision } from '../../input';
import type { Anchor } from '../../input/protocol';
import { useViewer } from './viewerStore';
import s from './Viewer.module.css';

/**
 * What can be done with the organ in the AR view (item 3).
 *
 * Standing still it is worked with the ordinary gestures, and this says which.
 * Following the card, a view with no organ and no reason would be the most
 * confusing state in the app, so it says what was found or what to hold up.
 */
export function ArHint() {
  const follow = useViewer((v) => v.arCard);
  return (
    <div className={s.arHint}>
      {follow ? <CardHint /> : '✊ Make a fist and move it to turn the organ · 🤏 pinch and push or pull to zoom'}
    </div>
  );
}

function CardHint() {
  const [anchor, setAnchor] = useState<Anchor | null>(null);
  const [organs, setOrgans] = useState<Organ[]>([]);
  const scale = useViewer((v) => v.arScale);

  useEffect(() => vision.onAnchor(setAnchor), []);
  useEffect(() => void loadOrgans().then(setOrgans), []);

  const name = anchor?.organ ? (organs.find((o) => o.id === anchor.organ)?.name ?? anchor.organ) : null;
  const size = scale === 1 ? 'life size' : `${scale.toFixed(1)}× life size`;
  return anchor
    ? `▣ On your ${name ?? 'card'} — turn the card and the organ turns. ${size}.`
    : '▣ Hold an organ card up to the camera — on your phone, or printed from training/cards/.';
}
