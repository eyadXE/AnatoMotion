import { describe, expect, it } from 'vitest';
import {
  activeRules,
  DEFAULT_CONTEXT,
  effectsFor,
  NO_EFFECTS,
  RULES,
  type ContextState,
} from './context';

const ctx = (patch: Partial<ContextState> = {}): ContextState => ({ ...DEFAULT_CONTEXT, ...patch });
const ids = (c: ContextState) => activeRules(c).map((r) => r.id);

describe('the rule table itself', () => {
  it('gives every rule a sentence to show the user', () => {
    // Invariant 1: no adaptation may happen silently.
    for (const rule of RULES) {
      expect(rule.because.length).toBeGreaterThan(20);
      expect(rule.because).toMatch(/[.!?]$/);
    }
  });

  it('uses unique rule ids', () => {
    expect(new Set(RULES.map((r) => r.id)).size).toBe(RULES.length);
  });

  it('never lets a rule change what a gesture means', () => {
    // Invariant 3: effects may touch timing, layout and what is shown - nothing else.
    const allowed = new Set(Object.keys(NO_EFFECTS));
    for (const rule of RULES) {
      for (const key of Object.keys(rule.effect)) expect(allowed).toContain(key);
    }
  });

  it('does nothing at all in a plain, bright, idle context', () => {
    expect(ids(ctx({ presence: 'present', tracking: 'steady' }))).toEqual([]);
    expect(effectsFor(ctx({ presence: 'present', tracking: 'steady' }))).toEqual(NO_EFFECTS);
  });
});

describe('activity rules (not optional)', () => {
  it('lecture mode enlarges labels, hides the panel and stops recording progress', () => {
    const e = effectsFor(ctx({ activity: 'lecture', presence: 'present', tracking: 'steady' }));
    expect(e.labelScale).toBeGreaterThan(1);
    expect(e.hideInfoPanel).toBe(true);
    expect(e.recordProgress).toBe(false);
  });

  it('a quiz hides the names, so the answer is not on screen', () => {
    const e = effectsFor(ctx({ activity: 'quiz', presence: 'present', tracking: 'steady' }));
    expect(e.hideHoverLabels).toBe(true);
    expect(e.hideInfoPanel).toBe(true);
  });

  it('keeps working when the user switches adaptive behaviour off', () => {
    // Hiding the answers is what a quiz *is*, not a comfort feature.
    const quiz = ctx({ activity: 'quiz', adaptive: false, presence: 'present', tracking: 'steady' });
    expect(effectsFor(quiz).hideHoverLabels).toBe(true);
    expect(ids(quiz)).toContain('quiz');
  });

  it('studying normally shows labels and records progress', () => {
    const e = effectsFor(ctx({ activity: 'studying', presence: 'present', tracking: 'steady' }));
    expect(e.hideHoverLabels).toBe(false);
    expect(e.hideInfoPanel).toBe(false);
    expect(e.recordProgress).toBe(true);
  });
});

describe('environment rules (optional)', () => {
  it('a dim room earns a hint, but only while someone is there', () => {
    expect(ids(ctx({ lighting: 'dim', presence: 'present' }))).toContain('dim-room');
    expect(ids(ctx({ lighting: 'dark', presence: 'present' }))).toContain('dim-room');
    expect(ids(ctx({ lighting: 'dim', presence: 'away' }))).not.toContain('dim-room');
  });

  it('unsteady tracking stretches the dwell time', () => {
    const e = effectsFor(ctx({ tracking: 'unsteady', presence: 'present' }));
    expect(e.dwellScale).toBeGreaterThan(1);
    expect(effectsFor(ctx({ tracking: 'steady', presence: 'present' })).dwellScale).toBe(1);
  });

  it('stepping away pauses the session', () => {
    expect(effectsFor(ctx({ presence: 'away', sessionMinutes: 3 })).autoPause).toBe(true);
  });

  it('does not pause before a session has started', () => {
    // presence starts as "away" at boot; that must not fire the pause overlay.
    expect(effectsFor(ctx({ presence: 'away', sessionMinutes: 0 })).autoPause).toBe(false);
  });

  it('suggests a break after a long session', () => {
    expect(ids(ctx({ sessionMinutes: 30, presence: 'present' }))).toContain('long-session');
    expect(ids(ctx({ sessionMinutes: 10, presence: 'present' }))).not.toContain('long-session');
  });

  it('all of them switch off with Settings → Adaptive behaviour', () => {
    const busy = ctx({
      adaptive: false,
      lighting: 'dark',
      tracking: 'unsteady',
      presence: 'away',
      sessionMinutes: 40,
    });
    expect(ids(busy)).toEqual([]);
    expect(effectsFor(busy)).toEqual(NO_EFFECTS);
  });

  it('leaves the activity rules alone when switched off', () => {
    const busy = ctx({ adaptive: false, activity: 'lecture', lighting: 'dark', tracking: 'unsteady' });
    expect(ids(busy)).toEqual(['lecture']);
  });
});

describe('rules combine', () => {
  it('a dim room during a quiz keeps both the hidden names and the hint', () => {
    const e = effectsFor(ctx({ activity: 'quiz', lighting: 'dim', presence: 'present' }));
    expect(e.hideHoverLabels).toBe(true);
    expect(e.hint).toBe('Turn a light towards you');
  });

  it('a lecture in a dim room with shaky tracking fires three rules at once', () => {
    const c = ctx({ activity: 'lecture', lighting: 'dark', tracking: 'unsteady', presence: 'present' });
    expect(ids(c)).toEqual(['lecture', 'dim-room', 'unsteady-tracking']);
    const e = effectsFor(c);
    expect(e.labelScale).toBeGreaterThan(1);
    expect(e.dwellScale).toBeGreaterThan(1);
    expect(e.hint).not.toBeNull();
  });
});

describe('expression and gaze rules (items 7 and 8)', () => {
  it('offers a hint when a student looks stuck in a quiz', () => {
    const c = ctx({ activity: 'quiz', expression: 'confused', presence: 'present' });
    expect(ids(c)).toContain('looks-stuck');
    expect(effectsFor(c).offerHint).toBe(true);
  });

  it('points at the legend instead when they are not in a quiz', () => {
    const c = ctx({ activity: 'studying', expression: 'confused', presence: 'present' });
    expect(ids(c)).toContain('looks-confused');
    expect(ids(c)).not.toContain('looks-stuck');
    expect(effectsFor(c).hint).toMatch(/gestures/i);
  });

  it('slows the dwell down when selecting looks like hard work', () => {
    const e = effectsFor(ctx({ expression: 'frustrated', presence: 'present' }));
    expect(e.dwellScale).toBeGreaterThan(1);
  });

  it('suggests a break when someone looks tired', () => {
    expect(ids(ctx({ expression: 'tired', presence: 'present' }))).toContain('looks-tired');
  });

  it('does nothing for an engaged face', () => {
    const c = ctx({ expression: 'engaged', presence: 'present', tracking: 'steady' });
    expect(ids(c)).toEqual([]);
  });

  it('keeps the panel open while it is being read', () => {
    const reading = ctx({ activity: 'studying', gazeRegion: 'panel', presence: 'present' });
    expect(effectsFor(reading).pinPanel).toBe(true);
    expect(effectsFor(ctx({ activity: 'studying', gazeRegion: 'model' })).pinPanel).toBe(false);
  });

  it('never lets gaze or expression select anything', () => {
    // Invariant: gaze informs, the pen and the gestures commit. No rule may
    // introduce an effect outside the agreed set.
    const allowed = new Set(Object.keys(NO_EFFECTS));
    for (const rule of RULES) {
      for (const key of Object.keys(rule.effect)) expect(allowed).toContain(key);
    }
    expect(allowed.has('select')).toBe(false);
  });

  it('switches all of them off with Adaptive behaviour', () => {
    const c = ctx({ adaptive: false, expression: 'confused', gazeRegion: 'panel', activity: 'studying' });
    expect(ids(c)).toEqual([]);
  });
});

describe('deep focus (item 7)', () => {
  it('stands back after a minute of concentration', () => {
    const c = ctx({ activity: 'studying', faceVisible: true, expression: 'engaged', focusStreakS: 61 });
    expect(ids(c)).toContain('deep-focus');
    expect(effectsFor(c).calm).toBe(true);
  });

  it('does nothing before the minute is up', () => {
    const c = ctx({ activity: 'studying', faceVisible: true, expression: 'engaged', focusStreakS: 40 });
    expect(ids(c)).not.toContain('deep-focus');
    expect(effectsFor(c).calm).toBe(false);
  });

  it('does not stand back during a quiz', () => {
    // A quiz already hides what it needs to; standing back further would take
    // away the prompts a student needs to answer.
    const c = ctx({ activity: 'quiz', faceVisible: true, expression: 'engaged', focusStreakS: 90 });
    expect(ids(c)).not.toContain('deep-focus');
  });

  it('does not stand back when the camera cannot see anyone', () => {
    const c = ctx({ activity: 'studying', faceVisible: false, expression: 'engaged', focusStreakS: 90 });
    expect(ids(c)).not.toContain('deep-focus');
  });

  it('is switched off with adaptive behaviour', () => {
    const c = ctx({ adaptive: false, activity: 'studying', faceVisible: true, focusStreakS: 90 });
    expect(ids(c)).not.toContain('deep-focus');
  });

  it('announces itself, like every other rule', () => {
    const c = ctx({ activity: 'studying', faceVisible: true, expression: 'engaged', focusStreakS: 61 });
    const rule = RULES.find((r) => r.id === 'deep-focus')!;
    expect(rule.because.length).toBeGreaterThan(10);
    expect(effectsFor(c).calm).toBe(true);
  });
});
