import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getToken, setToken } from './api';
import { useAuth } from './auth';

const USER = {
  id: 'u_1',
  username: 'nour',
  name: 'Nour Adel',
  role: 'student' as const,
  avatarColor: 'cardio',
  avatarPhoto: null,
  createdAt: 1,
  lastSeenAt: 2,
  createdBy: null,
  faceEnrolled: false,
  locked: false,
};

const PROFILE = {
  settings: null,
  calibration: { box: null, gaze: null },
  progress: { lastOrgan: null, tutorialDone: false, partsViewed: [], sessions: 0 },
  notebook: {},
};

function reply(body: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body } as Response;
}

describe('auth store', () => {
  beforeEach(() => {
    localStorage.clear();
    setToken(null);
    useAuth.setState({ status: 'loading', user: null, profile: null, error: null, busy: false });
  });
  afterEach(() => vi.restoreAllMocks());

  it('signs in, keeps the token and exposes the role', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply({ ok: true, token: 'tok123', user: USER, profile: PROFILE })),
    );
    const ok = await useAuth.getState().login('nour', 'study123');
    expect(ok).toBe(true);
    expect(useAuth.getState().status).toBe('signedIn');
    expect(useAuth.getState().user?.role).toBe('student');
    expect(getToken()).toBe('tok123');
    expect(localStorage.getItem('anatomotion.token')).toContain('tok123');
  });

  it('shows the backend message when the password is wrong', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => reply({ ok: false, error: { code: 'auth', message: 'Username or password is not right.' } }, 401)),
    );
    const ok = await useAuth.getState().login('nour', 'nope');
    expect(ok).toBe(false);
    expect(useAuth.getState().status).not.toBe('signedIn');
    expect(useAuth.getState().error).toBe('Username or password is not right.');
    expect(getToken()).toBeNull();
  });

  it('explains itself when the vision service is not running', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('fetch failed');
      }),
    );
    await useAuth.getState().login('nour', 'study123');
    expect(useAuth.getState().error).toMatch(/vision service/i);
  });

  it('resumes a stored session on reload', async () => {
    localStorage.setItem('anatomotion.token', JSON.stringify('tok123'));
    vi.stubGlobal('fetch', vi.fn(async () => reply({ ok: true, user: USER, profile: PROFILE })));
    await useAuth.getState().resume();
    expect(useAuth.getState().status).toBe('signedIn');
    expect(useAuth.getState().user?.username).toBe('nour');
  });

  it('falls back to signed out, without an error, when the stored token expired', async () => {
    localStorage.setItem('anatomotion.token', JSON.stringify('stale'));
    vi.stubGlobal('fetch', vi.fn(async () => reply({ ok: false, error: { code: 'auth', message: 'gone' } }, 401)));
    await useAuth.getState().resume();
    expect(useAuth.getState().status).toBe('signedOut');
    expect(useAuth.getState().error).toBeNull();
    expect(getToken()).toBeNull();
  });

  it('goes straight to signed out when there is no token at all', async () => {
    vi.stubGlobal('fetch', vi.fn());
    await useAuth.getState().resume();
    expect(useAuth.getState().status).toBe('signedOut');
    expect(fetch).not.toHaveBeenCalled();
  });

  it('signs out locally even if the service cannot be reached', async () => {
    useAuth.setState({ status: 'signedIn', user: USER, profile: PROFILE });
    setToken('tok123');
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('fetch failed');
      }),
    );
    await useAuth.getState().logout();
    expect(useAuth.getState().status).toBe('signedOut');
    expect(useAuth.getState().user).toBeNull();
    expect(getToken()).toBeNull();
  });

  it('sends the bearer token on authenticated calls', async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) =>
      reply({ ok: true, user: USER, profile: PROFILE }),
    );
    vi.stubGlobal('fetch', fetchMock);
    localStorage.setItem('anatomotion.token', JSON.stringify('tok123'));
    await useAuth.getState().resume();
    const headers = fetchMock.mock.calls[0]?.[1]?.headers as Record<string, string>;
    expect(headers.Authorization).toBe('Bearer tok123');
  });
});
