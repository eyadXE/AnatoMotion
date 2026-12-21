import { describe, expect, it } from 'vitest';
import { ALERT_COOLDOWN_S, AWAY_S, BACK_S, FocusMonitor, LOOK_AWAYS_BEFORE_CLOSING } from './focusMonitor';
import type { FaceMsg } from '../input/protocol';

function face(opts: { present?: boolean; x?: number; y?: number; calibrated?: boolean } = {}): FaceMsg {
  const { present = true, x = 0.5, y = 0.5, calibrated = true } = opts;
  return {
    v: 1,
    type: 'face',
    ts: 0,
    present,
    expression: 'engaged',
    confidence: 0.5,
    perclos: 0,
    gaze: calibrated ? { x, y, region: 'model', onScreen: x >= 0 && x <= 1 && y >= 0 && y <= 1 } : null,
    gazeCalibrated: calibrated,
  };
}

/** Feed `seconds` of one state at 10 Hz, returning every alert it asked for. */
function feed(
  monitor: FocusMonitor,
  msg: FaceMsg,
  seconds: number,
  start: number,
): { alerts: string[]; at: number } {
  const alerts: string[] = [];
  let t = start;
  const end = start + seconds;
  while (t < end) {
    const reason = monitor.observe(msg, t);
    if (reason) alerts.push(reason);
    t += 0.1;
  }
  return { alerts, at: t };
}

describe('watching attention during a quiz', () => {
  it('reports a student who never looks away as fully focused', () => {
    const m = new FocusMonitor();
    feed(m, face(), 20, 0);
    const r = m.report();
    expect(r.onScreenPct).toBe(100);
    expect(r.facePresentPct).toBe(100);
    expect(r.lookAways).toBe(0);
    expect(r.alerts).toBe(0);
  });

  it('does not count a glance away', () => {
    // Eyes move constantly; anything under the threshold is not a look-away.
    const m = new FocusMonitor();
    let t = 0;
    ({ at: t } = feed(m, face(), 5, t));
    ({ at: t } = feed(m, face({ x: 1.6 }), AWAY_S - 1, t));
    ({ at: t } = feed(m, face(), 5, t));
    expect(m.report().lookAways).toBe(0);
    expect(m.report().alerts).toBe(0);
  });

  it('counts a sustained look away and asks for one alert', () => {
    const m = new FocusMonitor();
    let t = 0;
    ({ at: t } = feed(m, face(), 5, t));
    const away = feed(m, face({ x: 1.6 }), AWAY_S + 1, t);
    t = away.at;
    expect(away.alerts).toEqual(['off_screen']);
    expect(m.report().lookAways).toBe(1);
    expect(m.report().alerts).toBe(1);
  });

  it('does not nag while the student is still looking away', () => {
    const m = new FocusMonitor();
    const away = feed(m, face({ x: 1.6 }), AWAY_S + ALERT_COOLDOWN_S - 1, 0);
    expect(away.alerts).toEqual(['off_screen']);
  });

  it('speaks again once the cooldown has passed', () => {
    const m = new FocusMonitor();
    const away = feed(m, face({ x: 1.6 }), AWAY_S + ALERT_COOLDOWN_S + 1, 0);
    expect(away.alerts.length).toBe(2);
  });

  it('counts two separate episodes', () => {
    const m = new FocusMonitor();
    let t = 0;
    ({ at: t } = feed(m, face({ x: 1.6 }), AWAY_S + 1, t));
    ({ at: t } = feed(m, face(), 5, t));
    ({ at: t } = feed(m, face({ x: 1.6 }), AWAY_S + 1, t));
    expect(m.report().lookAways).toBe(2);
  });

  it('tells a missing face apart from a wandering gaze', () => {
    // They fail differently: a phone in the lap removes the face, a
    // neighbour's screen does not.
    const m = new FocusMonitor();
    expect(feed(m, face({ present: false }), AWAY_S + 1, 0).alerts).toEqual(['no_face']);
  });

  it('judges only by the face when the gaze was never calibrated', () => {
    const m = new FocusMonitor();
    feed(m, face({ calibrated: false }), AWAY_S + 5, 0);
    const r = m.report();
    expect(r.alerts).toBe(0);
    expect(r.calibrated).toBe(false);
    expect(r.onScreenPct).toBe(0); // no gaze time at all, so no share to report
  });

  it('keeps the longest absence, including one still running at the end', () => {
    const m = new FocusMonitor();
    let t = 0;
    ({ at: t } = feed(m, face({ x: 1.6 }), 4, t));
    ({ at: t } = feed(m, face(), 3, t));
    feed(m, face({ x: 1.6 }), 7, t);
    expect(m.report().longestAwayS).toBeGreaterThanOrEqual(6.5);
  });

  it('reports the share of time the face was visible', () => {
    const m = new FocusMonitor();
    let t = 0;
    ({ at: t } = feed(m, face(), 15, t));
    feed(m, face({ present: false }), 5, t);
    const r = m.report();
    expect(r.facePresentPct).toBeGreaterThan(70);
    expect(r.facePresentPct).toBeLessThan(80);
  });

  it('survives a gap when the tab was hidden', () => {
    // A ten-minute gap must not be charged to the quiz as ten minutes away.
    const m = new FocusMonitor();
    m.observe(face(), 0);
    m.observe(face(), 600);
    expect(m.report().facePresentPct).toBe(100);
    expect(m.report().lookAways).toBe(0);
  });

  it('starts clean after a reset', () => {
    const m = new FocusMonitor();
    feed(m, face({ x: 1.6 }), AWAY_S + 1, 0);
    m.reset();
    expect(m.report()).toEqual({
      onScreenPct: 0,
      facePresentPct: 0,
      lookAways: 0,
      longestAwayS: 0,
      alerts: 0,
      calibrated: false,
      endedEarly: false,
    });
  });
});

describe('closing the paper', () => {
  it('warns the first time and does not close', () => {
    const m = new FocusMonitor();
    const away = feed(m, face({ x: 1.6 }), AWAY_S + 1, 0);
    expect(away.alerts.length).toBe(1);
    expect(m.endedEarly).toBe(false);
    expect(m.report().endedEarly).toBe(false);
  });

  it('closes the paper the second time attention leaves', () => {
    const m = new FocusMonitor();
    let t = 0;
    ({ at: t } = feed(m, face({ x: 1.6 }), AWAY_S + 1, t)); // look-away one: warned
    ({ at: t } = feed(m, face(), 4, t)); // back to the screen
    const second = feed(m, face({ x: 1.6 }), AWAY_S + 0.5, t);
    expect(second.alerts).toEqual(['off_screen']); // spoken at once, whatever the cooldown
    expect(m.lookAways).toBe(LOOK_AWAYS_BEFORE_CLOSING);
    expect(m.report().endedEarly).toBe(true);
  });

  it('does not close on one long look-away, however often it reminds', () => {
    // Closing on the second reminder ended the paper of somebody who had
    // looked away once and never had the chance to act on the warning.
    const m = new FocusMonitor();
    const away = feed(m, face({ x: 1.6 }), 60, 0);
    expect(away.alerts.length).toBeGreaterThan(3);
    expect(m.report().lookAways).toBe(1);
    expect(m.endedEarly).toBe(false);
  });

  it('one stray on-screen reading does not make one look-away into two', () => {
    const m = new FocusMonitor();
    let t = 0;
    ({ at: t } = feed(m, face({ x: 1.05 }), AWAY_S + 1, t));
    ({ at: t } = feed(m, face({ x: 0.99 }), BACK_S / 2, t)); // flicker at the edge
    ({ at: t } = feed(m, face({ x: 1.05 }), AWAY_S + 1, t));
    expect(m.report().lookAways).toBe(1);
    expect(m.endedEarly).toBe(false);
  });

  it('counts leaving the camera and looking off the screen alike', () => {
    const m = new FocusMonitor();
    let t = 0;
    ({ at: t } = feed(m, face({ present: false }), AWAY_S + 1, t));
    ({ at: t } = feed(m, face(), 3, t));
    feed(m, face({ x: 1.6 }), AWAY_S + 1, t);
    expect(m.endedEarly).toBe(true);
  });

  it('a student who never looks away is never closed', () => {
    const m = new FocusMonitor();
    feed(m, face(), 120, 0);
    expect(m.endedEarly).toBe(false);
    expect(m.report().alerts).toBe(0);
  });

  it('a reset clears the closing flag', () => {
    const m = new FocusMonitor();
    let t = 0;
    ({ at: t } = feed(m, face({ x: 1.6 }), AWAY_S + 1, t));
    ({ at: t } = feed(m, face(), 3, t));
    feed(m, face({ x: 1.6 }), AWAY_S + 1, t);
    expect(m.endedEarly).toBe(true);
    m.reset();
    expect(m.endedEarly).toBe(false);
  });
});
