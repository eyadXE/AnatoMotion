/**
 * Who is signed in (Phase IV item 1).
 *
 * Two roles, and the whole app reads this store to decide what to show:
 *
 * * `student` - studies the modules a teacher gives them, and sits the quiz
 *   that ends each one.
 * * `teacher` - the same, plus giving modules out and reading the class view.
 *
 * The token is kept in `localStorage` so a page reload does not sign you out;
 * {@link useAuth.resume} exchanges it for the user and profile on start-up.
 * Backend sessions live in memory, so restarting the vision service invalidates
 * the token and `resume()` quietly falls back to the sign-in screen.
 */
import { create } from 'zustand';
import { api, ApiError, setToken } from './api';
import { load, save } from './storage';

export type Role = 'student' | 'teacher';

export interface PublicUser {
  id: string;
  username: string;
  name: string;
  role: Role;
  avatarColor: string;
  avatarPhoto: string | null;
  createdAt: number;
  lastSeenAt: number | null;
  createdBy: string | null;
  faceEnrolled: boolean;
  locked: boolean;
}

export interface Profile {
  settings: Record<string, unknown> | null;
  /** `done`: they have been through the wizard, so signing in skips it. */
  calibration: { box: number[] | null; gaze: unknown; done?: boolean };
  progress: { lastOrgan: string | null; tutorialDone: boolean; partsViewed: string[]; sessions: number };
  notebook: Record<string, string[]>;
}

interface AuthState {
  /** `loading` until resume() has run once, so the app doesn't flash the sign-in screen. */
  status: 'loading' | 'signedOut' | 'signedIn';
  user: PublicUser | null;
  profile: Profile | null;
  error: string | null;
  busy: boolean;

  resume: () => Promise<void>;
  login: (username: string, password: string) => Promise<boolean>;
  /** Phase IV: the product flow. Role first, then the face. */
  faceSignup: (role: Role) => Promise<boolean>;
  faceLogin: (role: Role) => Promise<boolean>;
  loginWithFace: () => Promise<boolean>;
  signup: (input: { username: string; name: string; password: string; role: Role; teacherCode?: string }) => Promise<boolean>;
  logout: () => Promise<void>;
  clearError: () => void;
  setProfile: (profile: Profile) => void;
  setUser: (user: PublicUser) => void;
}

const TOKEN_KEY = 'token';

function message(err: unknown): string {
  return err instanceof ApiError ? err.message : 'Something went wrong. Please try again.';
}

export const useAuth = create<AuthState>((set) => ({
  status: 'loading',
  user: null,
  profile: null,
  error: null,
  busy: false,

  resume: async () => {
    const stored = load<string | null>(TOKEN_KEY, null);
    if (!stored) {
      set({ status: 'signedOut' });
      return;
    }
    setToken(stored);
    try {
      const res = await api<{ user: PublicUser; profile: Profile }>('/auth/me');
      set({ status: 'signedIn', user: res.user, profile: res.profile, error: null });
    } catch {
      // Expired token or a restarted service: start clean, no error shown.
      setToken(null);
      save(TOKEN_KEY, null);
      set({ status: 'signedOut', user: null, profile: null });
    }
  },

  login: async (username, password) => {
    set({ busy: true, error: null });
    try {
      const res = await api<{ token: string; user: PublicUser; profile: Profile }>('/auth/login', {
        body: { username: username.trim(), password },
      });
      setToken(res.token);
      save(TOKEN_KEY, res.token);
      set({ status: 'signedIn', user: res.user, profile: res.profile, busy: false, error: null });
      return true;
    } catch (err) {
      set({ busy: false, error: message(err) });
      return false;
    }
  },

  /**
   * Create an account from a face and a role, with nothing typed.
   *
   * The system issues the name ("Student 07"), because there is no keyboard to
   * enter one with. The face is the whole credential.
   */
  faceSignup: async (role) => {
    set({ busy: true, error: null });
    try {
      const res = await api<{ token: string; user: PublicUser; profile: Profile }>('/auth/face-signup', {
        body: { role },
      });
      setToken(res.token);
      save(TOKEN_KEY, res.token);
      set({ status: 'signedIn', user: res.user, profile: res.profile, busy: false, error: null });
      return true;
    } catch (err) {
      set({ busy: false, error: message(err) });
      return false;
    }
  },

  /** Sign in by face, searching only the chosen role. */
  faceLogin: async (role) => {
    set({ busy: true, error: null });
    try {
      const res = await api<{ token: string; user: PublicUser; profile: Profile }>('/auth/login-face', {
        body: { role },
      });
      setToken(res.token);
      save(TOKEN_KEY, res.token);
      set({ status: 'signedIn', user: res.user, profile: res.profile, busy: false, error: null });
      return true;
    } catch (err) {
      set({ busy: false, error: message(err) });
      return false;
    }
  },

  /**
   * Sign in by looking at the camera (Phase IV item 6).
   *
   * Never the only way in: the password form is right there, so a dark room, a
   * bad angle or a camera that will not open cannot lock anyone out.
   */
  loginWithFace: async () => {
    set({ busy: true, error: null });
    try {
      const res = await api<{ token: string; user: PublicUser; profile: Profile }>('/auth/login-face', {
        method: 'POST',
      });
      setToken(res.token);
      save(TOKEN_KEY, res.token);
      set({ status: 'signedIn', user: res.user, profile: res.profile, busy: false, error: null });
      return true;
    } catch (err) {
      set({ busy: false, error: message(err) });
      return false;
    }
  },

  signup: async (input) => {
    set({ busy: true, error: null });
    try {
      const res = await api<{ token: string; user: PublicUser; profile: Profile }>('/auth/signup', {
        body: {
          username: input.username.trim(),
          name: input.name.trim(),
          password: input.password,
          role: input.role,
          teacherCode: input.teacherCode,
        },
      });
      setToken(res.token);
      save(TOKEN_KEY, res.token);
      set({ status: 'signedIn', user: res.user, profile: res.profile, busy: false, error: null });
      return true;
    } catch (err) {
      set({ busy: false, error: message(err) });
      return false;
    }
  },

  logout: async () => {
    try {
      await api('/auth/logout', { method: 'POST' });
    } catch {
      /* already gone: sign out locally anyway */
    }
    setToken(null);
    save(TOKEN_KEY, null);
    set({ status: 'signedOut', user: null, profile: null, error: null });
  },

  clearError: () => set({ error: null }),
  setProfile: (profile) => set({ profile }),
  setUser: (user) => set({ user }),
}));

/** True when a teacher is signed in (used to gate the console and its routes). */
export const isTeacher = (s: AuthState): boolean => s.user?.role === 'teacher';
