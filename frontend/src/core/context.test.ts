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
