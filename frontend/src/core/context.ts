/**
 * Context awareness (Phase IV item 2).
 *
 * The vision service senses the *situation* and publishes it as a few words
 * (`awareness` message). This file holds the other half: the table that decides
 * what the interface does about it.
 *
 * Keeping the rules here, in one readable table, is deliberate — the table
 * printed in the report and the code that runs are the same thing, so the
 * report cannot describe behaviour the app does not have.
 *
 * ## Context = who + what + when + where
 *
 * | | Signal | Where it comes from |
 * |---|---|---|
 * | **who** | `role` | the signed-in account (item 1) |
 * | **what** | `activity` | the screen you are on: browsing, studying, lecture, quiz |
 * | **when** | `timeOfDay`, `sessionMinutes`, `dueSoon` | the clock and the module's quiz |
 * | **where** | `lighting`, `tracking`, `presence` | the camera |
 *
 * ## Three invariants
 *
 * 1. **Every adaptation announces itself.** Each rule carries a `because`
 *    sentence that the banner shows. Silent adaptation is bad feedback design
 *    and makes the system feel haunted.
 * 2. **Every adaptation is reversible.** Settings → *Adaptive behaviour: Off*
 *    switches off every rule marked `optional`.
 * 3. **No adaptation ever changes what a gesture means.** Rules may change
 *    timing, layout and what is shown. The SPEC §4 vocabulary never moves.
 */
import { useMemo } from 'react';
import { create } from 'zustand';
import { useShallow } from 'zustand/shallow';
import type { AwarenessMsg, Expression, FaceMsg } from '../input/protocol';
import type { Role } from './auth';

/** What the user is doing, which is the strongest context signal we have. */
export type Activity = 'browsing' | 'studying' | 'lecture' | 'quiz';

export interface ContextState {
  role: Role | null;
  activity: Activity;
  /** The teacher pressed "Start lecture": the viewer presents instead of studies. */
  lectureMode: boolean;
  timeOfDay: AwarenessMsg['timeOfDay'];
  hour: number;
  lighting: AwarenessMsg['lighting'];
  tracking: AwarenessMsg['tracking'];
  presence: AwarenessMsg['presence'];
  sessionMinutes: number;
  /** Assigned work is due within a day and not handed in yet. */
  dueSoon: boolean;
  /** Item 7: a measurement of facial movement, not a claim about feelings. */
  expression: Expression;
  /** How strongly the muscles behind that state are moving, 0..1. */
  expressionConfidence: number;
  /** Item 7/8: is a face in view of the camera at all. */
  faceVisible: boolean;
  /** Item 8: which part of the interface the gaze is resting on, or null. */
  gazeRegion: string | null;
  /**
   * Item 7: how long the face has read as engaged or happy without a break.
   *
   * A single frame means nothing; a minute of it means the student has settled
   * into the material, and that is a situation the interface can respond to.
   */
  focusStreakS: number;
  /** Settings → Adaptive behaviour. */
  adaptive: boolean;
}

export const DEFAULT_CONTEXT: ContextState = {
  role: null,
  activity: 'browsing',
  lectureMode: false,
  timeOfDay: 'afternoon',
  hour: 12,
  lighting: 'ok',
  tracking: 'lost',
  presence: 'away',
  sessionMinutes: 0,
  dueSoon: false,
  expression: 'engaged',
  expressionConfidence: 0,
  faceVisible: false,
  gazeRegion: null,
  focusStreakS: 0,
  adaptive: true,
};

/** What a rule can change. Merged across every rule that fires. */
export interface Effects {
  /** Multiplies the dwell time. > 1 means "selecting deliberately takes longer". */
  dwellScale: number;
  /** Part-name labels, scaled up so a lecture room can read them. */
  labelScale: number;
  /** Quiz: the hover name must not give the answer away. */
  hideHoverLabels: boolean;
  /** Lecture and quiz: the reading panel is not what the screen is for. */
  hideInfoPanel: boolean;
  /** False while lecturing: a demo is not the teacher's personal study record. */
  recordProgress: boolean;
  /** The user stepped away: pause and freeze any timer. */
  autoPause: boolean;
  /** A line of advice shown in the banner, or null. */
  hint: string | null;
  /** Item 8: the reading panel stays open while it is being read. */
  pinPanel: boolean;
  /** Item 7: the student has been focused, so the screen says something nice. */
  celebrate: boolean;
  /** Item 7: offer the answer-hint button during a quiz. */
  offerHint: boolean;
}

export const NO_EFFECTS: Effects = {
  dwellScale: 1,
  labelScale: 1,
  hideHoverLabels: false,
  hideInfoPanel: false,
  recordProgress: true,
  autoPause: false,
  hint: null,
  pinPanel: false,
  offerHint: false,
  celebrate: false,
};

export interface Rule {
  id: string;
  /** Shown to the user when the rule fires. Always phrased as cause → effect. */
  because: string;
  /** What it does is already a message on screen, so the banner stays quiet. */
  speaksForItself?: boolean;
  /** Switched off by Settings → Adaptive behaviour: Off. Activity rules are not. */
  optional: boolean;
  when: (c: ContextState) => boolean;
  effect: Partial<Effects>;
}

/**
 * The rule table.
 *
 * Rows 1-2 are *activity* rules: they define what the screen is for, so they
 * are not optional. Rows 3-6 are *environment* rules: comfort and safety
 * behaviour the user can switch off.
 */
export const RULES: Rule[] = [
  {
    id: 'lecture',
    because: 'Lecture mode: large labels for the room, and nothing recorded to your own progress.',
    optional: false,
    when: (c) => c.activity === 'lecture',
    effect: { labelScale: 1.6, hideInfoPanel: true, recordProgress: false },
  },
  {
    id: 'quiz',
    because: 'Quiz: structure names are hidden, so you find them from memory.',
    optional: false,
    when: (c) => c.activity === 'quiz',
    effect: { hideHoverLabels: true, hideInfoPanel: true },
  },
  {
    id: 'dim-room',
    because: 'The room is dim — turn a light towards you so the camera can see the pen.',
    optional: true,
    when: (c) => c.lighting !== 'ok' && c.presence === 'present',
    effect: { hint: 'Turn a light towards you' },
  },
  {
    id: 'unsteady-tracking',
    because: 'Tracking is unsteady, so holding still to select takes a little longer.',
    optional: true,
    when: (c) => c.tracking === 'unsteady',
    effect: { dwellScale: 1.4 },
  },
  {
    id: 'stepped-away',
    because: 'Paused — you stepped away. Come back into view to carry on.',
    optional: true,
    when: (c) => c.presence === 'away' && c.sessionMinutes > 0,
    effect: { autoPause: true },
  },
  // ---- items 7 and 8: the face signals, on the same bus -------------------
  {
    /**
     * Thirty seconds of concentration are answered with one kind message, which
     * stays for thirty seconds and goes. Once for each stretch of focus: a
     * reward that never leaves is one more thing to look at. The message itself
     * is in `ui/FocusMessage.tsx`.
     */
    id: 'deep-focus',
    because: 'You have been focused for 30 seconds. Keep going!',
    speaksForItself: true,
    optional: true,
    when: (c) => c.activity === 'studying' && c.focusStreakS >= FOCUS_S && c.focusStreakS < FOCUS_S + FOCUS_SHOWN_S,
    effect: { celebrate: true },
  },
  {
    id: 'looks-stuck',
    because: 'You have been frowning at this for a while — here is a hint.',
    optional: true,
    when: (c) => c.expression === 'confused' && c.activity === 'quiz',
    effect: { offerHint: true },
  },
  {
    id: 'looks-confused',
    because: 'You look unsure — the gestures for this screen are listed along the bottom.',
    optional: true,
    when: (c) => c.expression === 'confused' && c.activity !== 'quiz',
    effect: { hint: 'Stuck? The gestures for this screen are along the bottom' },
  },
  {
    id: 'looks-frustrated',
    because: 'That looked like hard work — selecting now takes a little longer, so it misfires less.',
    optional: true,
    when: (c) => c.expression === 'frustrated',
    effect: { dwellScale: 1.3, hint: 'Try the tutorial if a gesture is not working' },
  },
  {
    id: 'looks-tired',
    because: 'You look tired — a short break now beats another ten minutes of this.',
    optional: true,
    when: (c) => c.expression === 'tired',
    effect: { hint: 'Time for a break?' },
  },
  {
    id: 'reading-the-panel',
    because: 'You are reading, so the panel stays open.',
    optional: true,
    when: (c) => c.gazeRegion === 'panel' && c.activity === 'studying',
    effect: { pinPanel: true },
  },
  {
    id: 'long-session',
    because: 'You have been at this for a while — a short break helps it stick.',
    optional: true,
    when: (c) => c.sessionMinutes >= 25 && c.presence === 'present',
    effect: { hint: 'Time for a short break?' },
  },
];

/** Rules that currently apply, in table order. */
export function activeRules(c: ContextState): Rule[] {
  return RULES.filter((r) => (c.adaptive || !r.optional) && r.when(c));
}

/** Merge the effects of every active rule. Later rules win on conflicts. */
export function effectsFor(c: ContextState): Effects {
  let out = { ...NO_EFFECTS };
  for (const rule of activeRules(c)) out = { ...out, ...rule.effect };
  return out;
}

// ---- the store ------------------------------------------------------------------

interface ContextStore extends ContextState {
  setActivity: (activity: Activity) => void;
  setLectureMode: (lectureMode: boolean) => void;
  setRole: (role: Role | null) => void;
  setDueSoon: (dueSoon: boolean) => void;
  setAdaptive: (adaptive: boolean) => void;
  applyAwareness: (msg: AwarenessMsg) => void;
  applyFace: (msg: FaceMsg) => void;
}

/**
 * When the last face message arrived, so the streak counts real seconds.
 *
 * A gap longer than this is a stall - a hidden tab, a restarted service - and
 * is not credited to the student as time spent concentrating.
 */
const FACE_GAP_S = 0.5;

/** How long concentration has to hold before the screen says something nice. */
export const FOCUS_S = 30;
/** And how long that stays. */
export const FOCUS_SHOWN_S = 30;
/**
 * A break shorter than this does not end the streak. The camera drops a face
 * for a frame or two all the time - a blink, a hand passing - and starting the
 * count again each time meant it hardly ever arrived.
 */
export const FOCUS_GRACE_S = 2;
/** Where the eyes are has to hold this long before the interface believes it. */
const REGION_HOLD_S = 1;
let focusLostS = 0;
let region: { candidate: string | null; heldS: number } = { candidate: null, heldS: 0 };
let focusLastAt: number | null = null;

export const useContext = create<ContextStore>((set) => ({
  ...DEFAULT_CONTEXT,
  setActivity: (activity) => set({ activity }),
  setLectureMode: (lectureMode) => set({ lectureMode }),
  setRole: (role) => set({ role }),
  setDueSoon: (dueSoon) => set({ dueSoon }),
  setAdaptive: (adaptive) => set({ adaptive }),
  applyFace: (msg) =>
    set((state) => {
      // Engaged or happy, with a face in view, extends the streak; anything
      // else ends it once it has lasted. Measured from the face messages
      // themselves, which arrive about ten times a second.
      const good = msg.present && (msg.expression === 'engaged' || msg.expression === 'happy');
      const now = performance.now() / 1000;
      const last = focusLastAt;
      focusLastAt = now;
      const step = last === null ? 0 : Math.min(FACE_GAP_S, now - last);
      focusLostS = good ? 0 : focusLostS + step;
      // A gaze estimate near the edge of a region hops across it many times a
      // second, and the banner and the panel used to hop with it.
      const seen = msg.gaze?.region ?? null;
      region = seen === region.candidate ? { candidate: seen, heldS: region.heldS + step } : { candidate: seen, heldS: 0 };
      return {
        expression: msg.present ? msg.expression : 'engaged',
        expressionConfidence: msg.present ? msg.confidence : 0,
        faceVisible: msg.present,
        gazeRegion: region.heldS >= REGION_HOLD_S ? region.candidate : state.gazeRegion,
        focusStreakS: good ? state.focusStreakS + step : focusLostS >= FOCUS_GRACE_S ? 0 : state.focusStreakS,
      };
    }),
  applyAwareness: (msg) =>
    set({
      timeOfDay: msg.timeOfDay,
      hour: msg.hour,
      lighting: msg.lighting,
      tracking: msg.tracking,
      presence: msg.presence,
      sessionMinutes: msg.sessionMinutes,
    }),
}));

/** Snapshot of the context as plain data (used by the logger and the tests). */
export const contextSnapshot = (s: ContextStore): ContextState => ({
  role: s.role,
  activity: s.activity,
  lectureMode: s.lectureMode,
  timeOfDay: s.timeOfDay,
  hour: s.hour,
  lighting: s.lighting,
  tracking: s.tracking,
  presence: s.presence,
  sessionMinutes: s.sessionMinutes,
  dueSoon: s.dueSoon,
  expression: s.expression,
  expressionConfidence: s.expressionConfidence,
  faceVisible: s.faceVisible,
  gazeRegion: s.gazeRegion,
  focusStreakS: s.focusStreakS,
  adaptive: s.adaptive,
});

/**
 * The current context, as plain data.
 *
 * `useShallow` compares field by field, so a component only re-renders when a
 * signal actually changes - not 30 times a second because the snapshot is a
 * fresh object.
 */
export const useContextState = (): ContextState => useContext(useShallow(contextSnapshot));

/** The merged effects for the current context. */
export function useEffects(): Effects {
  const context = useContextState();
  return useMemo(() => effectsFor(context), [context]);
}

/** The rules that are currently firing, for the banner that announces them. */
export function useActiveRules(): Rule[] {
  const context = useContextState();
  return useMemo(() => activeRules(context), [context]);
}
