import { useEffect, useRef } from 'react';
import { useAuth } from './core/auth';
import { useContext, useEffects } from './core/context';
import { sessionHeatmap } from './core/heatmap';
import { startProfileSync, withoutSync } from './core/profileSync';
import { routeComponent } from './core/registry';
import { DWELL_MS } from './core/settings';
import { startStudySession, stopStudySession } from './core/session';
import { currentRoute, isDeskRoute, useApp } from './core/store';
import './features';
import { interaction, startInput, stopInput, vision } from './input';
import { log } from './core/logger';
import { AdaptiveBanner } from './ui/AdaptiveBanner';
import { DwellCursor } from './ui/DwellCursor';
import { Banners, ConfirmDialog, PalmProgress, PauseOverlay, Toast } from './ui/Overlays';
import './core/logger';

// calibration explains tracking itself, so the generic banner would only repeat it
const NO_TRACKING_BANNER = new Set(['boot', 'calibration', 'goodbye']);

/** Keys the browser and OS keep, even in the study stage. */
const ALLOWED_KEYS = new Set(['F5', 'F11', 'F12', 'Escape', 'Tab']);

export function App() {
  const route = useApp(currentRoute);
  const settings = useApp((s) => s.settings);
  const resetTo = useApp((s) => s.resetTo);
  const hydrateFromProfile = useApp((s) => s.hydrateFromProfile);
  const showToast = useApp((s) => s.showToast);
  const authStatus = useAuth((s) => s.status);
  const user = useAuth((s) => s.user);
  const setPaused = useApp((s) => s.setPaused);
  const effects = useEffects();
  const desk = isDeskRoute(route.name);

  // Resume a stored session once, and start mirroring settings into the profile.
  useEffect(() => {
    startProfileSync();
    void useAuth.getState().resume();
  }, []);

  /**
   * Signing in or out changes the *stage*, not just the screen:
   * a teacher lands in the console, a student goes straight to the camera check,
   * and signing out returns to the keyboard stage.
   */
  const handledUser = useRef<string | null>(null);
  useEffect(() => {
    if (authStatus === 'signedOut') {
      handledUser.current = null;
      useContext.getState().setLectureMode(false);
      if (route.name !== 'signin' && route.name !== 'signup') resetTo({ name: 'signin' });
      return;
    }
    // Sign-up keeps the user on its own screen for the optional face step; it
    // leaves by going back to signed-out-looking routing once that is done.
    if (authStatus === 'signedIn' && route.name === 'signup') return;
    if (authStatus === 'signedIn' && user && handledUser.current !== user.id) {
      handledUser.current = user.id;
      const profile = useAuth.getState().profile;
      if (profile) withoutSync(() => hydrateFromProfile(profile));
      resetTo(user.role === 'teacher' ? { name: 'console' } : { name: 'boot' });
    }
  }, [authStatus, user, route.name, resetTo, hydrateFromProfile]);

  /**
   * The stage switch itself: the camera opens when the study stage begins and is
   * released when it ends, and the input adapters follow. Leaving them connected
   * in the desk stage would let the dev mouse simulator turn typing into gestures.
   */
  useEffect(() => {
    document.documentElement.dataset.stage = desk ? 'desk' : 'study';
    if (desk) {
      stopInput();
      void stopStudySession();
    } else {
      void startStudySession();
      startInput();
      sessionHeatmap.reset(); // attention is measured per study session
      // Item 8: this person's gaze mapping lives in their profile, so restore
      // it rather than making them follow the dots again.
      const weights = useAuth.getState().profile?.calibration?.gaze;
      if (Array.isArray(weights)) {
        vision.send({ v: 1, type: 'calibrate', action: 'gaze_set', weights: weights as number[][] });
      }
    }
  }, [desk]);

  /**
   * The keyboard is not an input in the study stage (SPEC §1.3). Swallowing keys
   * makes that visible rather than merely true: press one and the app says so.
   */
  const warned = useRef(false);
  useEffect(() => {
    if (desk) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.ctrlKey || ev.metaKey || ev.altKey || ALLOWED_KEYS.has(ev.key)) return;
      ev.preventDefault();
      if (!warned.current) {
        warned.current = true;
        showToast('The keyboard is off here — point with the pen and gesture with your other hand.');
      }
    };
    window.addEventListener('keydown', onKey, { capture: true });
    return () => window.removeEventListener('keydown', onKey, { capture: true });
  }, [desk, showToast]);

  /**
   * Context awareness (item 2), in four wires:
   *   the service's `awareness` message -> the context store
   *   who signed in -> the "who" signal
   *   the Adaptive behaviour setting -> whether optional rules apply
   *   "stepped away" -> the pause overlay
   */
  useEffect(() => {
    const ctx = useContext.getState();
    let last: Record<string, string> = {};
    return vision.onService((service) => {
      const a = service.awareness;
      if (!a) return;
      // Log each signal transition: this is the evidence the service ran.
      for (const signal of ['lighting', 'tracking', 'presence', 'timeOfDay'] as const) {
        const to = String(a[signal]);
        if (last[signal] !== undefined && last[signal] !== to) {
          log({ event: 'context_change', signal, from: last[signal]!, to });
        }
        last = { ...last, [signal]: to };
      }
      ctx.applyAwareness(a);
    });
  }, []);

  /**
   * Items 7 and 8: expression and gaze from the shared face pipeline. The
   * expression goes into the context store, where the rule table reacts to it;
   * the gaze point is accumulated into this session's heatmap.
   */
  useEffect(() => {
    let lastExpression = 'engaged';
    return vision.onFace((msg) => {
      if (msg.expression !== lastExpression) {
        log({ event: 'context_change', signal: 'expression', from: lastExpression, to: msg.expression });
        lastExpression = msg.expression;
      }
      useContext.getState().applyFace(msg);
      sessionHeatmap.observe(msg, useApp.getState().hoveredPart ?? useApp.getState().selectedPart);
    });
  }, []);

  useEffect(() => useContext.getState().setRole(user?.role ?? null), [user]);
  useEffect(() => useContext.getState().setAdaptive(settings.adaptive), [settings.adaptive]);

  // "You stepped away" pauses the session, so nothing is selected by accident
  // and any quiz timer stops. Picking the pen back up resumes it.
  useEffect(() => {
    if (effects.autoPause && !desk) setPaused(true);
  }, [effects.autoPause, desk, setPaused]);

  // settings apply instantly: dwell time, display attributes, and the vision service
  useEffect(() => {
    interaction.dwellMs = DWELL_MS[settings.dwell] * effects.dwellScale;
    const root = document.documentElement;
    root.dataset.text = settings.textSize;
    root.dataset.contrast = settings.highContrast ? 'high' : 'normal';
    const msg = {
      v: 1 as const,
      type: 'settings' as const,
      dominantHand: settings.dominantHand,
      mode: settings.mode,
      smoothing: settings.smoothing,
      penDetector: settings.penDetector,
    };
    vision.send(msg);
    return vision.onOpen(() => vision.send(msg));
  }, [settings, effects.dwellScale]);

  if (authStatus === 'loading') {
    return <main className="bootSplash" aria-busy="true" />;
  }

  const Screen = routeComponent(route.name);
  if (!Screen) return <p>Unknown screen {route.name}</p>;

  // Desk stage: a plain keyboard interface, with none of the study-stage chrome.
  if (desk) return <Screen key={route.name} />;

  return (
    <>
      <Screen key={`${route.name}:${route.params?.organ ?? ''}`} />
      <Banners trackingScreen={!NO_TRACKING_BANNER.has(route.name)} />
      <AdaptiveBanner />
      <PalmProgress />
      <PauseOverlay />
      <ConfirmDialog />
      <Toast />
      <DwellCursor />
    </>
  );
}
