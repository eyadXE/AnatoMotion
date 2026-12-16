/** User settings (S7). Only constrained values: every option is a fixed choice (Error prevention). */

export interface Settings {
  dominantHand: 'left' | 'right';
  mode: 'pen_hand' | 'hand_only';
  dwell: 'fast' | 'normal' | 'slow';
  smoothing: 'low' | 'medium' | 'high';
  penDetector: 'auto' | 'color' | 'yolo';
  cameraPreview: boolean;
  sound: boolean;
  textSize: 'normal' | 'large';
  highContrast: boolean;
  /** Phase IV item 2: the environment-driven adaptations (dim room, unsteady
   *  tracking, stepped away, long session). Activity rules are never optional. */
  adaptive: boolean;
}

export const DEFAULT_SETTINGS: Settings = {
  dominantHand: 'right',
  mode: 'pen_hand',
  dwell: 'normal',
  smoothing: 'medium',
  penDetector: 'auto',
  cameraPreview: true,
  sound: false,
  textSize: 'normal',
  highContrast: false,
  adaptive: true,
};

export const DWELL_MS: Record<Settings['dwell'], number> = { fast: 600, normal: 800, slow: 1200 };

export interface SettingOption<V> {
  value: V;
  label: string;
}

export interface SettingDef<K extends keyof Settings = keyof Settings> {
  key: K;
  label: string;
  hint: string;
  section: 'interaction' | 'display';
  options: SettingOption<Settings[K]>[];
}

const onOff: SettingOption<boolean>[] = [
  { value: true, label: 'On' },
  { value: false, label: 'Off' },
];

export const SETTING_DEFS: SettingDef[] = [
  { key: 'dominantHand', label: 'Pen hand', hint: 'Which hand holds the pen', section: 'interaction',
    options: [{ value: 'left', label: 'Left' }, { value: 'right', label: 'Right' }] },
  { key: 'mode', label: 'Interaction mode', hint: 'Technique compared in the study', section: 'interaction',
    options: [{ value: 'pen_hand', label: 'Pen + Hand' }, { value: 'hand_only', label: 'Hand only' }] },
  { key: 'dwell', label: 'Dwell time', hint: 'How long to hold still to select', section: 'interaction',
    options: [{ value: 'fast', label: 'Fast 0.6 s' }, { value: 'normal', label: 'Normal 0.8 s' }, { value: 'slow', label: 'Slow 1.2 s' }] },
  { key: 'smoothing', label: 'Pointer smoothing', hint: 'Less jitter vs. faster response', section: 'interaction',
    options: [{ value: 'low', label: 'Low' }, { value: 'medium', label: 'Medium' }, { value: 'high', label: 'High' }] },
  { key: 'penDetector', label: 'Pen detector', hint: 'AI needs the trained pen model', section: 'interaction',
    options: [{ value: 'auto', label: 'Auto' }, { value: 'color', label: 'Colour' }, { value: 'yolo', label: 'AI (YOLO)' }] },
  { key: 'cameraPreview', label: 'Camera preview', hint: 'Show what the camera sees', section: 'display', options: onOff },
  { key: 'sound', label: 'Sound cues', hint: 'Soft click on select (off in libraries)', section: 'display', options: onOff },
  { key: 'textSize', label: 'Text size', hint: 'For reading at a distance', section: 'display',
    options: [{ value: 'normal', label: 'Normal' }, { value: 'large', label: 'Large' }] },
  { key: 'highContrast', label: 'High contrast', hint: 'Stronger borders and text', section: 'display',
    options: [{ value: false, label: 'Off' }, { value: true, label: 'On' }] },
  { key: 'adaptive', label: 'Adaptive behaviour', hint: 'Let the app react to the room and your tracking', section: 'interaction',
    options: onOff },
] as SettingDef[];

export function optionLabel<K extends keyof Settings>(key: K, value: Settings[K]): string {
  const def = SETTING_DEFS.find((d) => d.key === key);
  return def?.options.find((o) => o.value === value)?.label ?? String(value);
}

/** Validates stored settings: unknown keys or values fall back to defaults. */
export function sanitizeSettings(raw: unknown): Settings {
  const out: Settings = { ...DEFAULT_SETTINGS };
  if (typeof raw !== 'object' || raw === null) return out;
  for (const def of SETTING_DEFS) {
    const v = (raw as Record<string, unknown>)[def.key];
    if (def.options.some((o) => o.value === v)) (out as unknown as Record<string, unknown>)[def.key] = v;
  }
  return out;
}
