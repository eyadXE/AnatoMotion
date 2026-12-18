/**
 * The object route to a module (Phase IV item 2).
 *
 * A student holds an organ card up to the camera; our own CNN recognises which
 * one it is and the app opens **that module** - not the list. That is the
 * difference being measured: the gesture route takes two steps (reveal the
 * list, point at one), the object route takes one.
 *
 * The card is only watched on the screens that could act on it, which this
 * hook switches on and off as they mount. Everywhere else the service is not
 * asked to run the network at all.
 */
import { useEffect } from 'react';
import { setWatchCards, vision } from '../input';
import type { CardMsg } from '../input/protocol';

export function useCardRoute(onCard: (msg: CardMsg) => void, enabled = true): void {
  useEffect(() => {
    if (!enabled) return;
    setWatchCards(true);
    const off = vision.onCard(onCard);
    return () => {
      off();
      setWatchCards(false);
    };
    // `onCard` is re-created on every render by callers; re-subscribing is
    // cheap and keeps the handler's closure fresh, which matters because it
    // reads the student's module list.
  }, [enabled, onCard]);
}
