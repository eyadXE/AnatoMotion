import { useEffect, useRef } from 'react';
import { useAuth } from './core/auth';
import { startProfileSync } from './core/profileSync';
import { routeComponent } from './core/registry';
import { DWELL_MS } from './core/settings';
import { startStudySession, stopStudySession } from './core/session';
import { currentRoute, isDeskRoute, useApp } from './core/store';
import './features';
import { interaction, startInput, stopInput, vision } from './input';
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
      if (route.name !== 'signin' && route.name !== 'signup') resetTo({ name: 'signin' });
      return;
    }
    if (authStatus === 'signedIn' && user && handledUser.current !== user.id) {
      handledUser.current = user.id;
      const profile = useAuth.getState().profile;
      if (profile) hydrateFromProfile(profile);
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

  // settings apply instantly: dwell time, display attributes, and the vision service
  useEffect(() => {
    interaction.dwellMs = DWELL_MS[settings.dwell];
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
  }, [settings]);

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
      <PalmProgress />
      <PauseOverlay />
      <ConfirmDialog />
      <Toast />
      <DwellCursor />
    </>
  );
}
