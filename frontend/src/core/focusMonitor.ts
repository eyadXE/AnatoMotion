/**
 * Item 8, during a quiz: is the student still looking at the exam (R5).
 *
 * The gaze estimate is deliberately **not** clamped to the screen any more, so
 * "looking at the edge of the model" and "looking at the wall" are different
 * readings. This turns that stream into four figures a teacher can act on, and
 * decides when to speak.
 *
 * ## What counts as away
 *
 * Either the camera cannot see a face at all, or it can and the gaze estimate
 * falls outside the screen. Both are reported, because they fail differently:
 * someone reading from a phone in their lap disappears from the camera,
 * someone reading a neighbour's screen does not.
 *
 * ## Why a glance is not a look-away
 *
 * Eyes move constantly. Anything under `AWAY_S` is not counted and never
 * triggers an alert - at a shorter threshold the alert would fire on a blink or
 * a glance at the legend bar, and an invigilator that cries wolf gets ignored.
 *
 * ## What is kept
 *
 * Four numbers and two counts. Never a trace of where the eyes went: the
 * heatmap grid is coarse on purpose and this is coarser still.
 */
import type { FaceMsg } from '../input/protocol';

/**
 * Which look-away closes the paper.
 *
 * The first time attention leaves the exam the app says so out loud and nothing
 * else happens; the second time it hands the paper in. Two chances is enough to
 * tell a glance from a pattern, and a warning that never has a consequence is
 * not a warning.
 *
 * It counts **look-aways, not alerts**. The reminder repeats while somebody is
 * still away, and closing on the second *reminder* would end the paper of a
 * student who looked away once and had no chance to act on the warning.
 */
export const LOOK_AWAYS_BEFORE_CLOSING = 2;

/** Attention must be gone this long before it counts at all. */
export const AWAY_S = 2.5;
/** And this long again before the alert repeats, so it cannot nag. */
export const ALERT_COOLDOWN_S = 8;
/**
 * Attention must be back this long for a look-away to be over. A webcam gaze
 * estimate flickers at the edge of the screen, and without this a single good
 * sample in the middle of one look-away would make it two - and close the quiz.
 */
export const BACK_S = 1;
/** Samples further apart than this are a gap (tab hidden, service restarted). */
const MAX_STEP_S = 0.5;

export interface FocusReport {
  /** Of the time a gaze estimate was available, how much of it was on screen. */
  onScreenPct: number;
  /** Of the whole quiz, how much of it the camera could see a face. */
  facePresentPct: number;
  lookAways: number;
  longestAwayS: number;
  alerts: number;
  /** False means the gaze half is guesswork: the student never calibrated. */
  calibrated: boolean;
  /** The invigilation closed the paper rather than the student finishing it. */
  endedEarly: boolean;
}

export type FocusReason = 'off_screen' | 'no_face';

export class FocusMonitor {
  private totalS = 0;
  private faceS = 0;
  private gazeS = 0;
  private onScreenS = 0;
  private awaySince: number | null = null;
  private backSince: number | null = null;
  private counted = false;
  private lastAlertAt = -Infinity;
  private lastAt: number | null = null;

  lookAways = 0;
  longestAwayS = 0;
  alerts = 0;
  calibrated = false;
  /** True once the invigilation has decided the paper should end. */
  endedEarly = false;
  /** Why attention is away right now, or null if it is not. */
  reason: FocusReason | null = null;

  reset(): void {
    this.totalS = this.faceS = this.gazeS = this.onScreenS = 0;
    this.awaySince = null;
    this.backSince = null;
    this.counted = false;
    this.lastAlertAt = -Infinity;
    this.lastAt = null;
    this.lookAways = this.alerts = 0;
    this.longestAwayS = 0;
    this.calibrated = false;
    this.endedEarly = false;
    this.reason = null;
  }

  /** How long attention has been away right now, in seconds. */
  awayFor(now = performance.now() / 1000): number {
    return this.awaySince === null ? 0 : Math.max(0, (this.backSince ?? now) - this.awaySince);
  }

  /**
   * Feed one face message.
   *
   * Returns the reason an alert should be spoken, or null. The caller speaks:
   * the monitor stays free of side effects so it can be tested without a
   * speech synthesiser.
   */
  observe(msg: FaceMsg, now = performance.now() / 1000): FocusReason | null {
    const dt = this.lastAt === null ? 0 : Math.min(MAX_STEP_S, now - this.lastAt);
    this.lastAt = now;
    if (msg.gazeCalibrated) this.calibrated = true;

    this.totalS += dt;
    if (msg.present) this.faceS += dt;
    if (msg.gaze) {
      this.gazeS += dt;
      if (msg.gaze.onScreen) this.onScreenS += dt;
    }

    // A gaze estimate we do not have cannot say anybody looked away, so with no
    // calibration the face being in view is the whole test.
    const away: FocusReason | null = !msg.present
      ? 'no_face'
      : msg.gaze && !msg.gaze.onScreen
        ? 'off_screen'
        : null;

    if (away === null) {
      this.reason = null;
      if (this.awaySince === null) return null;
      this.backSince ??= now;
      // A glance is over at once; a look-away is over when they are really back.
      if (this.counted && now - this.backSince < BACK_S) return null;
      if (this.counted) this.longestAwayS = Math.max(this.longestAwayS, this.backSince - this.awaySince);
      this.awaySince = null;
      this.backSince = null;
      this.counted = false;
      return null;
    }

    this.reason = away;
    this.backSince = null;
    if (this.awaySince === null) {
      this.awaySince = now;
      return null;
    }
    const gone = now - this.awaySince;
    if (gone < AWAY_S) return null;

    // A new look-away always speaks; the same one only repeats itself after a
    // pause, so it reminds without nagging.
    const isNew = !this.counted;
    if (isNew) {
      this.counted = true;
      this.lookAways += 1;
      if (this.lookAways >= LOOK_AWAYS_BEFORE_CLOSING) this.endedEarly = true;
    }
    this.longestAwayS = Math.max(this.longestAwayS, gone);
    if (!isNew && now - this.lastAlertAt < ALERT_COOLDOWN_S) return null;
    this.lastAlertAt = now;
    this.alerts += 1;
    return away;
  }

  report(): FocusReport {
    const pct = (part: number, whole: number) => (whole > 0 ? Math.round((part / whole) * 1000) / 10 : 0);
    // An episode still running when the quiz ends still happened.
    const longest = Math.max(this.longestAwayS, this.counted ? this.awayFor() : 0);
    return {
      onScreenPct: pct(this.onScreenS, this.gazeS),
      facePresentPct: pct(this.faceS, this.totalS),
      lookAways: this.lookAways,
      longestAwayS: Math.round(longest * 10) / 10,
      alerts: this.alerts,
      calibrated: this.calibrated,
      endedEarly: this.endedEarly,
    };
  }
}

/** What the student hears, and reads on the banner. */
export const ALERT_TEXT: Record<FocusReason, string> = {
  off_screen: 'Please look back at your quiz.',
  no_face: 'Please face the camera to carry on with your quiz.',
};
