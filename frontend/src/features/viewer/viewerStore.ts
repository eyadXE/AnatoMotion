/** S4 view state: orbit camera targets, clamps (SPEC §3.3), tool toggles. */
import { create } from 'zustand';

export const ZOOM_MIN = 0.6;
export const ZOOM_MAX = 4.0;
export const PITCH_LIMIT = 80; // degrees: the model can't be flipped upside-down
export const RESET_MS = 400;

interface ViewerState {
  yaw: number; // degrees
  pitch: number;
  zoom: number;
  autoRotate: boolean;
  inside: boolean;
  panelOpen: boolean;
  /** Item 5: air-drawn strokes in the viewer, off by default so pinch and fist
   *  (zoom and rotate) can never be mistaken for drawing. */
  airCommands: boolean;
  /** Item 3: show the organ anchored in the real world, over the camera image. */
  arView: boolean;
  /** Reflect the AR placement left-right; see `anchorMatrix`. */
  arFlip: boolean;
  /**
   * Follow the organ card. Off by default.
   *
   * Following a card held in the hand is lively but never still: every small
   * movement of the hand moves the organ, and a blurred frame loses it. So the
   * AR view opens with the organ standing in the middle of the room, turned and
   * zoomed with the same gestures as the ordinary view, and the card is there
   * for anyone who wants to hold the organ.
   */
  arCard: boolean;
  /** Size multiplier on top of life size, so an organ can be made bigger to show a room. */
  arScale: number;
  limitFlash: number; // timestamp of the last time a zoom clamp was hit
  reset: { at: number; yaw: number; pitch: number } | null;
  defaults: { yaw: number; pitch: number };

  init: (yaw: number, pitch: number) => void;
  rotateBy: (dYaw: number, dPitch: number) => void;
  zoomBy: (factor: number) => void;
  resetView: () => void;
  set: (
    patch: Partial<
      Pick<
        ViewerState,
        | 'autoRotate' | 'inside' | 'panelOpen' | 'airCommands' | 'arView' | 'arFlip'
        | 'arCard' | 'arScale' | 'yaw' | 'pitch' | 'reset'
      >
    >,
  ) => void;
}

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

export const useViewer = create<ViewerState>((set, get) => ({
  yaw: 0,
  pitch: 0,
  zoom: 1,
  autoRotate: false,
  inside: false,
  panelOpen: true,
  airCommands: false,
  arView: false,
  arFlip: false,
  arCard: false,
  arScale: 1,
  limitFlash: 0,
  reset: null,
  defaults: { yaw: 0, pitch: 0 },

  init: (yaw, pitch) =>
    set({
      yaw,
      pitch,
      zoom: 1,
      autoRotate: false,
      inside: false,
      airCommands: false,
      arView: false,
      arCard: false,
      arScale: 1,
      reset: null,
      defaults: { yaw, pitch },
    }),
  rotateBy: (dYaw, dPitch) => {
    const s = get();
    set({ yaw: s.yaw + dYaw, pitch: clamp(s.pitch + dPitch, -PITCH_LIMIT, PITCH_LIMIT), reset: null });
  },
  zoomBy: (factor) => {
    const s = get();
    const raw = s.zoom * factor;
    const zoom = clamp(raw, ZOOM_MIN, ZOOM_MAX);
    set({ zoom, limitFlash: raw !== zoom ? performance.now() : s.limitFlash });
  },
  resetView: () => {
    const s = get();
    set({ zoom: 1, autoRotate: false, reset: { at: performance.now(), yaw: s.yaw, pitch: s.pitch } });
  },
  set: (patch) => set(patch),
}));
