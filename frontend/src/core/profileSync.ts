/**
 * Keeps the signed-in user's backend profile in step with the app store.
 *
 * This is the "content" half of item 1: settings, calibration state and study
 * progress belong to the *person*, not the machine, so two students sharing a
 * laptop each get their own dwell time, their own last organ and their own
 * tutorial state.
 *
 * Writes are debounced (settings change on every dwell of a segmented control)
 * and only sent while someone is signed in.
 */
import { useAuth, type Profile } from './auth';
import { api } from './api';
import { useApp } from './store';

const DEBOUNCE_MS = 800;

let timer: ReturnType<typeof setTimeout> | null = null;
let pending: Record<string, unknown> = {};
let started = false;
let suppressed = false;

function flush(): void {
  timer = null;
  const patch = pending;
  pending = {};
  const { status, user } = useAuth.getState();
  if (status !== 'signedIn' || !user || Object.keys(patch).length === 0) return;
  void api<{ profile: Profile }>(`/users/${user.id}/profile`, { method: 'PUT', body: patch })
    .then((res) => useAuth.getState().setProfile(res.profile))
    .catch(() => {
      /* offline: localStorage still has it, and the next change retries */
    });
}

function queue(patch: Record<string, unknown>): void {
  pending = { ...pending, ...patch };
  if (timer === null) timer = setTimeout(flush, DEBOUNCE_MS);
}

/** Start mirroring store changes into the profile. Safe to call more than once. */
export function startProfileSync(): void {
  if (started) return;
  started = true;

  useApp.subscribe((state, prev) => {
    // Applying a profile is not a change *to* the profile. Without this guard,
    // signing in would immediately write the freshly-read values back - and a
    // half-applied store (e.g. tutorialDone still false) would overwrite the
    // real progress on the server.
    if (suppressed) return;
    if (useAuth.getState().status !== 'signedIn') return;
    if (state.settings !== prev.settings) {
      queue({ settings: state.settings });
    }
    if (
      state.lastOrgan !== prev.lastOrgan ||
      state.tutorialDone !== prev.tutorialDone
    ) {
      const progress = useAuth.getState().profile?.progress ?? {};
      queue({ progress: { ...progress, lastOrgan: state.lastOrgan, tutorialDone: state.tutorialDone } });
    }
  });
}

/**
 * Run `apply` without mirroring the resulting store changes back to the server.
 * Used when a signed-in user's stored profile is applied to the app store.
 */
export function withoutSync(apply: () => void): void {
  suppressed = true;
  try {
    apply();
  } finally {
    suppressed = false;
  }
}

/** Push a pending write immediately (before signing out). */
export function flushProfileSync(): void {
  if (timer !== null) {
    clearTimeout(timer);
    flush();
  }
}

/** Record that the user opened a part, for assignment progress. */
export function recordPartViewed(organ: string, part: string): void {
  const { status, profile } = useAuth.getState();
  if (status !== 'signedIn' || !profile) return;
  const key = `${organ}/${part}`;
  const viewed = profile.progress?.partsViewed ?? [];
  if (viewed.includes(key)) return;
  queue({ progress: { ...profile.progress, partsViewed: [...viewed, key] } });
}
