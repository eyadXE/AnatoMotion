import { useEffect, useRef, type RefObject } from 'react';
import { interaction, type TargetOptions } from './InteractionManager';

/**
 * Registers an element as a select target (SPEC §6.3). The element's live
 * bounding rect is used for hit-testing, so layout changes need no updates.
 */
export function useGestureTarget<T extends HTMLElement>(ref: RefObject<T | null>, opts: TargetOptions): void {
  const latest = useRef(opts);
  latest.current = opts;

  // Callbacks go through `latest` so they always see fresh props; presence is preserved
  // (a target without onSelect is hover-only and never dwell-selects).
  const proxied = (o: TargetOptions): TargetOptions => ({
    ...o,
    onSelect: o.onSelect ? (m, sub) => latest.current.onSelect?.(m, sub) : undefined,
    onHover: o.onHover ? (h, sub) => latest.current.onHover?.(h, sub) : undefined,
    pick: o.pick ? (x, y) => latest.current.pick?.(x, y) ?? null : undefined,
  });

  useEffect(
    () =>
      interaction.register(proxied(latest.current), () => {
        const el = ref.current;
        if (!el || !el.isConnected) return null;
        const r = el.getBoundingClientRect();
        return r.width === 0 && r.height === 0 ? null : r;
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [opts.id, ref],
  );

  useEffect(() => {
    interaction.update(opts.id, proxied(opts));
  });
}
