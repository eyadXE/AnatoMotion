import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { setToken } from './api';
import { useAuth } from './auth';
import { startProfileSync, withoutSync } from './profileSync';
import { DEFAULT_SETTINGS } from './settings';
import { useApp } from './store';

const USER = {
  id: 'u_1', username: 'nour', name: 'Nour Adel', role: 'student' as const,
  avatarColor: 'cardio', avatarPhoto: null, createdAt: 1, lastSeenAt: 2,
  createdBy: null, faceEnrolled: false, locked: false,
};

const PROFILE = {
  settings: { ...DEFAULT_SETTINGS, dwell: 'slow' as const },
  calibration: { box: [0.2, 0.2, 0.8, 0.8], gaze: null },
  progress: { lastOrgan: 'heart', tutorialDone: true, partsViewed: [], sessions: 1 },
  notebook: {},
};

function okResponse() {
  return { ok: true, status: 200, json: async () => ({ ok: true, profile: PROFILE }) } as Response;
}

function puts(mock: ReturnType<typeof vi.fn>) {
  return mock.mock.calls.filter((c) => (c[1] as RequestInit | undefined)?.method === 'PUT');
}

describe('profile sync', () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.useFakeTimers();
    localStorage.clear();
    setToken('tok');
    fetchMock = vi.fn(async () => okResponse());
    vi.stubGlobal('fetch', fetchMock);
    useAuth.setState({ status: 'signedIn', user: USER, profile: PROFILE, error: null, busy: false });
    startProfileSync();
    // Resetting the store is test setup, not a user change.
    withoutSync(() =>
      useApp.setState({ settings: { ...DEFAULT_SETTINGS }, calibrated: false, tutorialDone: false, lastOrgan: null }),
    );
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('writes a changed setting back to the account', () => {
    useApp.getState().setSetting('dwell', 'slow');
    vi.advanceTimersByTime(1500);
    const [url, init] = puts(fetchMock)[0]!;
    expect(String(url)).toContain('/users/u_1/profile');
    expect(JSON.parse(String((init as RequestInit).body))).toHaveProperty('settings.dwell', 'slow');
  });

  it('writes study progress back', () => {
    useApp.getState().setPersisted({ lastOrgan: 'brain', tutorialDone: true });
    vi.advanceTimersByTime(1500);
    expect(JSON.parse(String((puts(fetchMock)[0]![1] as RequestInit).body))).toHaveProperty(
      'progress.lastOrgan',
      'brain',
    );
  });

  it('batches a burst of changes into one write', () => {
    useApp.getState().setSetting('dwell', 'slow');
    useApp.getState().setSetting('textSize', 'large');
    useApp.getState().setSetting('highContrast', true);
    vi.advanceTimersByTime(1500);
    expect(puts(fetchMock)).toHaveLength(1);
  });

  it('does NOT write back the profile it has just applied', () => {
    // Regression: hydrating on sign-in used to look like a user change, and a
    // half-applied store could overwrite the real progress on the server.
    withoutSync(() => useApp.getState().hydrateFromProfile(PROFILE));
    vi.advanceTimersByTime(1500);
    expect(puts(fetchMock)).toHaveLength(0);
  });

  it('resumes writing after a hydration', () => {
    withoutSync(() => useApp.getState().hydrateFromProfile(PROFILE));
    useApp.getState().setSetting('textSize', 'large');
    vi.advanceTimersByTime(1500);
    expect(puts(fetchMock)).toHaveLength(1);
  });

  it('writes nothing while signed out', () => {
    useAuth.setState({ status: 'signedOut', user: null, profile: null });
    useApp.getState().setSetting('dwell', 'fast');
    vi.advanceTimersByTime(1500);
    expect(puts(fetchMock)).toHaveLength(0);
  });
});
