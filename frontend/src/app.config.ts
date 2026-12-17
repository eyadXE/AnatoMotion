/** Single place to rename the app and point it at the vision service. */
export const APP_NAME = 'AnatoMotion';

/**
 * Where the vision service lives.
 *
 * Overridable so the end-to-end suite can run against its own service on
 * another port: without that it reuses whichever one is already running, which
 * means tests write to real account data.
 */
export const VISION_HOST = import.meta.env.VITE_VISION_HOST ?? '127.0.0.1:8765';
export const WS_URL = `ws://${VISION_HOST}/ws`;
export const HEALTH_URL = `http://${VISION_HOST}/health`;
export const PREVIEW_URL = `http://${VISION_HOST}/preview`;
/** Clean camera MJPEG used as the AR background (Phase IV item 3). */
export const CAMERA_URL = `http://${VISION_HOST}/camera`;

/** Dev-only input fallbacks (mouse simulator). Never shown in the UI or tutorial. */
export const DEV_INPUT = import.meta.env.VITE_DEV_INPUT === '1';

/** Reconnect backoff for the vision WebSocket, in ms. */
export const WS_BACKOFF = { initialMs: 500, maxMs: 8000 } as const;

/** About screen (S8). */
export const TEAM: { name: string; id: string; role?: string }[] = [
  { name: 'Eyad Magdy Kamal', id: '245479', role: 'Team leader' },
  { name: 'Mohamed Salah', id: '247151' },
  { name: 'Fahd Ehab', id: '245121' },
  { name: 'Zeyad Saeed', id: '248399' },
  { name: 'Amr Khaled', id: '248201' },
  { name: 'Badr Mohamed', id: '249223' },
];

export const COURSE = 'Human-Computer Interaction, Fall 2026';
