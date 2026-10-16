import { useEffect } from 'react';
import { routeComponent } from './core/registry';
import { DWELL_MS } from './core/settings';
import { currentRoute, useApp } from './core/store';
import './features';
import { interaction, startInput, vision } from './input';
import { DwellCursor } from './ui/DwellCursor';
import { Banners, ConfirmDialog, PalmProgress, PauseOverlay, Toast } from './ui/Overlays';
import './core/logger';

// calibration explains tracking itself, so the generic banner would only repeat it
const NO_TRACKING_BANNER = new Set(['boot', 'calibration', 'goodbye']);

export function App() {
  useEffect(startInput, []);
  const route = useApp(currentRoute);
  const settings = useApp((s) => s.settings);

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
    return vision.onService((st) => {
      if (st.connection === 'open') vision.send(msg);
    });
  }, [settings]);

  const Screen = routeComponent(route.name);
  return (
    <>
      {Screen ? <Screen key={`${route.name}:${route.params?.organ ?? ''}`} /> : <p>Unknown screen {route.name}</p>}
      <Banners trackingScreen={!NO_TRACKING_BANNER.has(route.name)} />
      <PalmProgress />
      <PauseOverlay />
      <ConfirmDialog />
      <Toast />
      <DwellCursor />
    </>
  );
}
