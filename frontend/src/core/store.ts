/** L5 app store: route stack, settings, overlays, toasts, viewer selection. */
import { create } from 'zustand';
import { DEFAULT_SETTINGS, sanitizeSettings, type Settings } from './settings';
import { load, save } from './storage';

export type RouteName =
  | 'boot'
  | 'calibration'
  | 'home'
  | 'library'
  | 'viewer'
  | 'tutorial'
  | 'settings'
  | 'about'
  | 'goodbye';

export interface Route {
  name: RouteName;
  params?: { organ?: string };
}

export interface ConfirmRequest {
  title: string;
  body?: string;
  confirmLabel: string;
  onConfirm: () => void;
}

export interface Persisted {
  calibrated: boolean;
  tutorialDone: boolean;
  lastOrgan: string | null;
}

interface AppState extends Persisted {
  stack: Route[];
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
  home: () => void;
  setSetting: <K extends keyof Settings>(key: K, value: Settings[K]) => void;
  resetSettings: () => void;
  setPaused: (paused: boolean) => void;
  askConfirm: (req: ConfirmRequest) => void;
  closeConfirm: () => void;
  showToast: (message: string) => void;
  setPersisted: (patch: Partial<Persisted>) => void;
  setParticipant: (id: string | null) => void;
  selectPart: (id: string | null) => void;
  hoverPart: (id: string | null) => void;
}

const persisted = load<Persisted>('state', { calibrated: false, tutorialDone: false, lastOrgan: null });
let toastId = 0;

export const useApp = create<AppState>((set, get) => ({
  ...persisted,
  stack: [{ name: 'boot' }],
  settings: sanitizeSettings(load('settings', DEFAULT_SETTINGS)),
  paused: false,
  confirm: null,
  toast: null,
  participantId: null,
  selectedPart: null,
  hoveredPart: null,

  navigate: (route) =>
    set((s) => ({ stack: [...s.stack, route], paused: false, selectedPart: null, hoveredPart: null })),
  replace: (route) =>
    set((s) => ({ stack: [...s.stack.slice(0, -1), route], paused: false, selectedPart: null, hoveredPart: null })),
  back: () =>
    set((s) => {
      // never go back past the start menu into boot/calibration
      const stack = s.stack.length > 1 ? s.stack.slice(0, -1) : s.stack;
      const top = stack[stack.length - 1];
      if (!top || top.name === 'boot' || top.name === 'calibration') return { stack: [{ name: 'home' }] };
      return { stack, paused: false, selectedPart: null, hoveredPart: null };
    }),
  home: () => set({ stack: [{ name: 'home' }], paused: false, selectedPart: null, hoveredPart: null }),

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
  selectPart: (selectedPart) => set({ selectedPart }),
  hoverPart: (hoveredPart) => set({ hoveredPart }),
}));

export const currentRoute = (s: AppState): Route => s.stack[s.stack.length - 1] ?? { name: 'home' };
