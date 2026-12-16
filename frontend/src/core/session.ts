/**
 * Study-session camera control.
 *
 * The app runs in two stages (see `docs/requirements/01-crud-accounts.md`):
 *
 * * **Desk stage** - sign in, sign up, teacher console. Keyboard and mouse are
 *   the input; the camera is closed.
 * * **Study stage** - everything a student does with the anatomy. Pen and
 *   gestures are the input; the camera is open.
 *
 * These two calls are the switch. The camera device is physically released
 * between sessions, so its LED is off while nobody is studying - a privacy
 * property we can point at, not just claim.
 */
import { api } from './api';

let active = false;

export async function startStudySession(): Promise<void> {
  if (active) return;
  active = true;
  try {
    await api('/session/start', { method: 'POST' });
  } catch {
    // Boot shows the camera status anyway; a failure here is not fatal.
    active = false;
  }
}

export async function stopStudySession(): Promise<void> {
  if (!active) return;
  active = false;
  try {
    await api('/session/stop', { method: 'POST' });
  } catch {
    /* signing out while the service is down is still a sign-out */
  }
}

export function isStudySessionActive(): boolean {
  return active;
}
