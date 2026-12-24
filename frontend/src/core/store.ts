/** L5 app store: route stack, settings, overlays, toasts, viewer selection. */
import { create } from 'zustand';
import { DEFAULT_SETTINGS, sanitizeSettings, type Settings } from './settings';
import { load, save } from './storage';

export type RouteName =
  // Phase IV: the face is the account, so there is nothing to type anywhere.
  | 'welcome'
  // the teacher's side, all pointed at
  | 'teacher'
  | 'modules'
  | 'class'
  | 'boot'
  | 'calibration'
  | 'home'
  | 'library'
  | 'viewer'
  | 'quiz'
  | 'tutorial'
  | 'settings'
  | 'about'
  | 'goodbye';

/**
 * Nothing is operated with a keyboard any more.
 *
 * Kept as an empty set, and as a named idea, because the app still asks "is
 * this a keyboard screen?" in one place - and the honest answer everywhere is
 * now no.
 */
export const DESK_ROUTES: ReadonlySet<RouteName> = new Set<RouteName>();

export const isDeskRoute = (name: RouteName): boolean => DESK_ROUTES.has(name);

export interface Route {
  name: RouteName;
  params?: { organ?: string; module?: string; step?: 'gaze' };
}

export interface ConfirmRequest {
  title: string;
  body?: string;
  confirmLabel: string;
  onConfirm: () => void;
}

/** The slice of a backend profile the app store cares about. */
export interface ProfileShape {
  settings?: Record<string, unknown> | null;
  calibration?: { box?: number[] | null; done?: boolean };
  progress?: { lastOrgan?: string | null; tutorialDone?: boolean };
}

export interface Persisted {
  calibrated: boolean;
  tutorialDone: boolean;
  lastOrgan: string | null;
}

interface AppState extends Persisted {
  stack: Route[];
  /** Screens left by going back, newest last, so a sweep right can return to them. */
  ahead: Route[];
  settings: Settings;
  paused: boolean;
  confirm: ConfirmRequest | null;
  toast: { id: number; message: string } | null;
  participantId: string | null;
  // viewer
  selectedPart: string | null;
  hoveredPart: string | null;

  navigate: (route: Route) => void;
  replace: (route: Route) => void;
  back: () => void;
  /** Return to the screen that Back just left. */
  forward: () => void;
  home: () => void;
  setSetting: <K extends keyof Settings>(key: K, value: Settings[K]) => void;
  resetSettings: () => void;
  setPaused: (paused: boolean) => void;
  askConfirm: (req: ConfirmRequest) => void;
  closeConfirm: () => void;
  showToast: (message: string) => void;
  setPersisted: (patch: Partial<Persisted>) => void;
  setParticipant: (id: string | null) => void;
  resetTo: (route: Route) => void;
  hydrateFromProfile: (profile: ProfileShape) => void;
  selectPart: (id: string | null) => void;
  hoverPart: (id: string | null) => void;
}

const persisted = load<Persisted>('state', { calibrated: false, tutorialDone: false, lastOrgan: null });
let toastId = 0;

export const useApp = create<AppState>((set, get) => ({
  ...persisted,
  stack: [{ name: 'welcome' }],
  ahead: [],
  settings: sanitizeSettings(load('settings', DEFAULT_SETTINGS)),
  paused: false,
  confirm: null,
  toast: null,
  participantId: null,
  selectedPart: null,
  hoveredPart: null,

  navigate: (route) =>
    set((s) => ({ stack: [...s.stack, route], ahead: [], paused: false, selectedPart: null, hoveredPart: null })),
  replace: (route) =>
    set((s) => ({ stack: [...s.stack.slice(0, -1), route], ahead: [], paused: false, selectedPart: null, hoveredPart: null })),
  back: () =>
    set((s) => {
      // never go back past the start menu into boot, calibration or the desk stage
      const leaving = s.stack[s.stack.length - 1];
      const stack = s.stack.length > 1 ? s.stack.slice(0, -1) : s.stack;
      const top = stack[stack.length - 1];
      // Remember where we were, unless Back went nowhere (already at the start).
      const ahead = leaving && s.stack.length > 1 && leaving.name !== 'home' ? [...s.ahead, leaving] : s.ahead;
      if (!top || top.name === 'boot' || top.name === 'calibration' || top.name === 'welcome') {
        return { stack: [{ name: 'home' }], ahead };
      }
      return { stack, ahead, paused: false, selectedPart: null, hoveredPart: null };
    }),
  forward: () =>
    set((s) => {
      const next = s.ahead[s.ahead.length - 1];
      if (!next) return {};
      return { stack: [...s.stack, next], ahead: s.ahead.slice(0, -1), paused: false, selectedPart: null, hoveredPart: null };
    }),
  home: () => set({ stack: [{ name: 'home' }], ahead: [], paused: false, selectedPart: null, hoveredPart: null }),

  setSetting: (key, value) => {
    const settings = { ...get().settings, [key]: value };
    save('settings', settings);
    set({ settings });
  },
  resetSettings: () => {
    save('settings', DEFAULT_SETTINGS);
    set({ settings: { ...DEFAULT_SETTINGS } });
  },
  setPaused: (paused) => set({ paused }),
  askConfirm: (confirm) => set({ confirm }),
  closeConfirm: () => set({ confirm: null }),
  showToast: (message) => set({ toast: { id: ++toastId, message } }),
  setPersisted: (patch) => {
    const s = get();
    const next: Persisted = {
      calibrated: patch.calibrated ?? s.calibrated,
      tutorialDone: patch.tutorialDone ?? s.tutorialDone,
      lastOrgan: patch.lastOrgan !== undefined ? patch.lastOrgan : s.lastOrgan,
    };
    save('state', next);
    set(next);
  },
  setParticipant: (participantId) => set({ participantId }),
  /** Replace the whole route stack (used when a stage changes: sign in / sign out). */
  resetTo: (route) => set({ stack: [route], ahead: [], paused: false, confirm: null, selectedPart: null, hoveredPart: null }),
  /** Apply a signed-in user's stored profile: their settings and their progress. */
  hydrateFromProfile: (profile) => {
    const next: Partial<AppState> = {
      calibrated: profile.calibration?.done === true || profile.calibration?.box != null,
      tutorialDone: !!profile.progress?.tutorialDone,
      lastOrgan: profile.progress?.lastOrgan ?? null,
    };
    if (profile.settings) next.settings = sanitizeSettings(profile.settings);
    save('state', {
      calibrated: next.calibrated as boolean,
      tutorialDone: next.tutorialDone as boolean,
      lastOrgan: (next.lastOrgan as string | null) ?? null,
    });
    if (next.settings) save('settings', next.settings);
    set(next as AppState);
  },
  selectPart: (selectedPart) => set({ selectedPart }),
  hoverPart: (hoveredPart) => set({ hoveredPart }),
}));

export const currentRoute = (s: AppState): Route => s.stack[s.stack.length - 1] ?? { name: 'home' };
