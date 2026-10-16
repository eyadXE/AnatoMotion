import { useEffect } from 'react';
import { setScreen } from '../input';
import { log } from './logger';

let lastLogged: string | null = null;

/** Marks the active screen: backend context + one `screen_enter` log event per screen change. */
export function useScreen(name: string): void {
  useEffect(() => {
    setScreen(name);
    // StrictMode runs effects twice in development; log each screen change once
    if (lastLogged !== name) log({ event: 'screen_enter' });
    lastLogged = name;
    return () => {
      if (lastLogged === name) lastLogged = null;
    };
  }, [name]);
}
