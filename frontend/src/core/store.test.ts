import { beforeEach, describe, expect, it } from 'vitest';
import { DEFAULT_SETTINGS } from './settings';
import { currentRoute, isDeskRoute, useApp, type Route } from './store';

function reset(stack: Route[]) {
  localStorage.clear();
  useApp.setState({ stack, settings: { ...DEFAULT_SETTINGS }, calibrated: false, tutorialDone: false, lastOrgan: null });
}

describe('stages', () => {
  it('leaves only the teacher console on the keyboard', () => {
    // Everything else is pointed at; the console is rebuilt next phase.
    expect(isDeskRoute('console')).toBe(true);
    for (const name of
      ['welcome', 'boot', 'calibration', 'home', 'library', 'viewer', 'quiz', 'tutorial', 'settings', 'about'] as const) {
      expect(isDeskRoute(name)).toBe(false);
    }
  });

  it('starts at the welcome screen, where the face is the sign-in', () => {
    localStorage.clear();
    expect(useApp.getInitialState().stack).toEqual([{ name: 'welcome' }]);
  });
});

describe('navigation guards', () => {
  beforeEach(() => reset([{ name: 'home' }]));

  it('never walks back out of the app into the welcome screen', () => {
    useApp.setState({ stack: [{ name: 'welcome' }, { name: 'home' }] });
    useApp.getState().back();
    expect(currentRoute(useApp.getState()).name).toBe('home');
  });

  it('never walks back into boot or calibration', () => {
    useApp.setState({ stack: [{ name: 'boot' }, { name: 'calibration' }, { name: 'home' }] });
    useApp.getState().back();
    expect(currentRoute(useApp.getState()).name).toBe('home');
  });

  it('goes back normally inside the study stage', () => {
    useApp.setState({ stack: [{ name: 'home' }, { name: 'library' }, { name: 'viewer' }] });
    useApp.getState().back();
    expect(currentRoute(useApp.getState()).name).toBe('library');
  });

  it('resetTo replaces the whole stack, for a stage change', () => {
    useApp.setState({ stack: [{ name: 'home' }, { name: 'library' }], paused: true });
    useApp.getState().resetTo({ name: 'welcome' });
    expect(useApp.getState().stack).toEqual([{ name: 'welcome' }]);
    expect(useApp.getState().paused).toBe(false);
  });
});

describe('profile hydration', () => {
  beforeEach(() => reset([{ name: 'boot' }]));

  it('applies a signed-in user settings, calibration state and progress', () => {
    useApp.getState().hydrateFromProfile({
      settings: { ...DEFAULT_SETTINGS, dwell: 'slow', textSize: 'large' },
      calibration: { box: [0.2, 0.2, 0.8, 0.8] },
      progress: { lastOrgan: 'heart', tutorialDone: true },
    });
    const state = useApp.getState();
    expect(state.settings.dwell).toBe('slow');
    expect(state.settings.textSize).toBe('large');
    expect(state.calibrated).toBe(true);
    expect(state.tutorialDone).toBe(true);
    expect(state.lastOrgan).toBe('heart');
  });

  it('treats a user who has never calibrated as not calibrated', () => {
    useApp.getState().hydrateFromProfile({
      settings: null,
      calibration: { box: null },
      progress: { lastOrgan: null, tutorialDone: false },
    });
    expect(useApp.getState().calibrated).toBe(false);
    expect(useApp.getState().settings).toEqual(DEFAULT_SETTINGS);
  });

  it('drops nonsense stored in a profile instead of trusting it', () => {
    useApp.getState().hydrateFromProfile({
      settings: { dwell: 'instant', mode: 'telepathy' } as unknown as Record<string, unknown>,
      calibration: { box: null },
      progress: {},
    });
    expect(useApp.getState().settings.dwell).toBe(DEFAULT_SETTINGS.dwell);
    expect(useApp.getState().settings.mode).toBe(DEFAULT_SETTINGS.mode);
  });
});
