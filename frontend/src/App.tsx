import { useEffect, useRef } from 'react';
import { useAuth } from './core/auth';
import { contextSnapshot, effectsFor, useContext, useEffects } from './core/context';
import { startProfileSync, withoutSync } from './core/profileSync';
import { routeComponent } from './core/registry';
import { DWELL_MS } from './core/settings';
import { startStudySession } from './core/session';
import { currentRoute, isDeskRoute, useApp } from './core/store';
import './features';
import { interaction, startInput, stopInput, vision } from './input';
import { log } from './core/logger';
import { AdaptiveBanner } from './ui/AdaptiveBanner';
import { DwellCursor } from './ui/DwellCursor';
import { Banners, ConfirmDialog, HoldProgress, PauseOverlay, Toast } from './ui/Overlays';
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
      if (route.name !== 'welcome') resetTo({ name: 'welcome' });
      return;
    }
    if (authStatus === 'signedIn' && user && handledUser.current !== user.id) {
      handledUser.current = user.id;
      const profile = useAuth.getState().profile;
      if (profile) withoutSync(() => hydrateFromProfile(profile));
      resetTo(user.role === 'teacher' ? { name: 'boot' } : { name: 'boot' });
    }
  }, [authStatus, user, route.name, resetTo, hydrateFromProfile]);

  /**
   * The camera runs from the moment the app opens, because the face *is* the
   * sign-in. The only screen still driven by a keyboard is the teacher console,
   * which the next phase rebuilds; until then the input adapters are
   * disconnected there, or the dev mouse simulator would turn typing into
   * gestures.
   */
  useEffect(() => {
    document.documentElement.dataset.stage = desk ? 'desk' : 'study';
    if (desk) {
      stopInput();
    } else {
      void startStudySession();
      startInput();
    }
  }, [desk]);

  /**
   * Item 8: this person's gaze mapping lives in their profile, so give it to
   * the service whenever it could be missing there: when they sign in, when
   * they recalibrate, and every time the connection opens.
   *
   * It used to be sent once, when the app started - which is *before* anybody
   * has signed in, so there was never anything to send. Every returning student
   * was told their gaze was calibrated while the service had no mapping at all.
   * Signing out sends null: one person's eyes must not be read with another's.
   */
  const gazeWeights = useAuth((s) => s.profile?.calibration?.gaze);
  useEffect(() => {
    const weights = Array.isArray(gazeWeights) ? (gazeWeights as number[][]) : null;
    const msg = { v: 1 as const, type: 'calibrate' as const, action: 'gaze_set' as const, weights };
    vision.send(msg);
    return vision.onOpen(() => vision.send(msg));
  }, [gazeWeights]);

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
   * expression goes into the context store, where the rule table reacts to it.
   * The gaze heatmap is the quiz's own business: see `QuizScreen`.
   */
  useEffect(() => {
    let lastExpression = 'engaged';
    return vision.onFace((msg) => {
      if (msg.expression !== lastExpression) {
        log({ event: 'context_change', signal: 'expression', from: lastExpression, to: msg.expression });
        lastExpression = msg.expression;
      }
      useContext.getState().applyFace(msg);
    });
  }, []);

  /**
   * Item 7: a minute of concentration puts the interface in calm mode.
   *
   * Marked on the document rather than threaded through every component,
   * because what changes is the *chrome* - the bar at the top, the gesture
   * legend, the hints - and those are laid out by the shell.
   */
  useEffect(() => {
    const apply = () => {
      const calm = effectsFor(contextSnapshot(useContext.getState())).calm;
      if (calm) document.documentElement.dataset.calm = 'on';
      else delete document.documentElement.dataset.calm;
    };
    apply();
    return useContext.subscribe(apply);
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
      <HoldProgress />
      <PauseOverlay />
      <ConfirmDialog />
      <Toast />
      <DwellCursor />
    </>
  );
}
